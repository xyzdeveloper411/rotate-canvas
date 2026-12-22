"""Operators: the modal controller that does the painting/rotating, plus simple buttons."""

import math
import traceback

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import core, geometry

ARROW_STEP_DEG = 15.0
SNAP_DEG = 15.0
MOVE_EVENTS = {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}


class IMAGE_OT_rotate_canvas_toggle(bpy.types.Operator):
    """Turn the rotated canvas on or off. While on, strokes are mapped through the rotation"""
    bl_idname = "image.rotate_canvas_toggle"
    bl_label = "Rotated Canvas"

    ensure: BoolProperty(
        name="Ensure Running",
        description="Start the modal controller without toggling off if already active",
        default=False,
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space is not None and space.type == 'IMAGE_EDITOR'

    def invoke(self, context, event):
        p = core.props(context)
        if self.ensure:
            if p.enabled and core.is_modal_running():
                return {'FINISHED'}
        elif p.enabled:
            p.enabled = False
            core.clear_error()
            core.bump_session()          # makes the running modal quit
            return {'FINISHED'}

        p.enabled = True
        core.clear_error()
        self._session = core.bump_session()
        core.set_modal_running(self._session)
        self._reset_interaction()
        self._r_held = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        self._reset_interaction()
        core.clear_modal_session(getattr(self, "_session", None))

    # -- state helpers
    def _reset_interaction(self):
        core.end_smooth(getattr(self, "_smooth_token", None))
        self._smooth_token = None
        self._area = None
        self._painting = False
        self._rotating = False
        self._last = None
        self._last_pressure = None
        self._last_tilt = None
        self._mode = 'NORMAL'

    def _paint_to(self, context, area, region, px, py, event):
        raw_pressure = float(getattr(event, "pressure", 0.0))
        is_tablet = bool(getattr(event, "is_tablet", False))
        if is_tablet:
            pressure = max(0.0, min(1.0, raw_pressure))
        else:
            pressure = max(0.0, min(1.0, raw_pressure)) if raw_pressure > 0.0 else 1.0
        tilt = tuple(float(v) for v in getattr(event, "tilt", (0.0, 0.0)))
        if self._last is None:
            pts = [(px, py)]
            p0 = pressure
            t0 = tilt
        else:
            pts = geometry.interpolate(self._last, (px, py), core.STEP_PX)
            if pts is None:
                return
            p0 = self._last_pressure if self._last_pressure is not None else pressure
            t0 = self._last_tilt if self._last_tilt is not None else tilt
        core.paint_chunk(context, area, region, pts, (p0, pressure), self._mode, (t0, tilt))
        self._last = (px, py)
        self._last_pressure = pressure
        self._last_tilt = tilt

    # -- event handling
    def modal(self, context, event):
        """Never let an error kill the controller: a dead controller leaves the
        view rotated while Blender paints unrotated (paint lands in the wrong place)."""
        try:
            return self._modal(context, event)
        except Exception as exc:
            traceback.print_exc()
            core.log("ERROR " + traceback.format_exc())
            core.set_error(f"{type(exc).__name__}: {exc}")
            try:
                self.report({'ERROR'}, f"Rotate Canvas: {exc}")
            except Exception:
                pass
            self._reset_interaction()
            self._r_held = False
            return {'RUNNING_MODAL'}

    def _modal(self, context, event):
        p = core.props(context)
        if not p.enabled or self._session != core.current_session():
            self._reset_interaction()
            core.clear_modal_session(self._session)
            return {'CANCELLED', 'PASS_THROUGH'}

        window = context.window
        mx, my = event.mouse_x, event.mouse_y

        area = self._area or core.image_area_under_mouse(window, mx, my)
        if area is None:
            return {'PASS_THROUGH'}
        region = core.window_region(area)
        space = area.spaces.active
        if region is None or space is None:
            return {'PASS_THROUGH'}

        px, py = mx - region.x, my - region.y
        inside = core.over_canvas(area, region, mx, my)
        can_rotate = core.can_view_rotate(context, space)

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            core.log(f"PRESS mouse=({mx},{my}) p=({px:.0f},{py:.0f}) inside={inside} "
                     f"active={core.is_active(context, space)} ui_mode={space.ui_mode} "
                     f"tool={core.tool_idname(context)} angle={math.degrees(p.angle):.1f} "
                     f"r_held={self._r_held} painting={self._painting} rotating={self._rotating} "
                     f"region=({region.x},{region.y},{region.width},{region.height})")

        # --- dragging to rotate (hold R or use Rotate Canvas tool, drag with left mouse) ---
        if self._rotating:
            if event.type == 'R' and event.value == 'RELEASE':
                self._r_held = False
                return {'RUNNING_MODAL'}
            if event.type in MOVE_EVENTS:
                cx, cy, _, _ = core.image_center(region)
                new = self._angle0 + (math.atan2(py - cy, px - cx) - self._mouse_angle0)
                if event.shift or event.ctrl:
                    new = geometry.snap(new, SNAP_DEG)
                p.angle = geometry.wrap(new)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._reset_interaction()
                return {'RUNNING_MODAL'}
            if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
                p.angle = self._angle0
                self._reset_interaction()
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        # --- stroke in progress ---
        if self._painting:
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._reset_interaction()
                return {'RUNNING_MODAL'}
            if event.type in MOVE_EVENTS:
                self._paint_to(context, area, region, px, py, event)
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        # --- R key: hold it, then drag to rotate ---
        if event.type == 'R':
            if event.value == 'RELEASE':
                if self._r_held:
                    self._r_held = False
                    return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'}
            if self._r_held:
                return {'RUNNING_MODAL'}
            if (inside and can_rotate
                    and not (event.ctrl or event.alt or event.shift or event.oskey)):
                self._r_held = True
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        # --- S key: eyedropper, mapped through the rotation ---
        if (event.type == 'S' and event.value == 'PRESS' and inside
                and core.is_active(context, space) and space.ui_mode == 'PAINT'
                and not (event.ctrl or event.alt or event.shift or event.oskey)):
            core.sample_color(context, area, region, px, py)
            return {'RUNNING_MODAL'}

        # --- left mouse press over the canvas ---
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and inside:
            if (self._r_held or (space.ui_mode == 'PAINT' and core.is_rotate_tool(context))) and can_rotate:
                cx, cy, _, _ = core.image_center(region)
                self._rotating = True
                self._area = area
                self._angle0 = p.angle
                self._mouse_angle0 = math.atan2(py - cy, px - cx)
                return {'RUNNING_MODAL'}

            if core.is_active(context, space) and space.ui_mode == 'PAINT':
                if event.alt or event.oskey:
                    return {'RUNNING_MODAL'}      # ignore: would paint in the wrong place
                self._painting = True
                self._area = area
                self._last = None
                if event.shift and not event.ctrl:
                    mode, token = core.begin_smooth(context)
                    if mode is None:
                        self._reset_interaction()
                        core.set_error("Shift-smooth is not available in this Blender version")
                        return {'RUNNING_MODAL'}
                    self._mode = mode
                    self._smooth_token = token
                elif event.ctrl and not event.shift:
                    self._mode = 'INVERT'
                else:
                    self._mode = 'NORMAL'
                self._paint_to(context, area, region, px, py, event)
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        # --- Krita-style hotkeys: 4 = rotate left, 6 = rotate right, 5 = reset ---
        if (inside and can_rotate and event.value == 'PRESS'
                and not (event.ctrl or event.alt or event.shift or event.oskey)):
            step = math.radians(ARROW_STEP_DEG)
            if event.type in {'FOUR', 'NUMPAD_4'}:
                p.angle = geometry.wrap(p.angle - step)
                return {'RUNNING_MODAL'}
            if event.type in {'SIX', 'NUMPAD_6'}:
                p.angle = geometry.wrap(p.angle + step)
                return {'RUNNING_MODAL'}
            if event.type in {'FIVE', 'NUMPAD_5'}:
                p.angle = 0.0
                return {'RUNNING_MODAL'}

        # --- Ctrl+Left/Right/Up: step or reset the rotation (legacy shortcut kept) ---
        if (inside and can_rotate and event.ctrl and not event.alt
                and event.value == 'PRESS'):
            step = math.radians(ARROW_STEP_DEG)
            if event.type == 'LEFT_ARROW':
                p.angle = geometry.wrap(p.angle - step)
                return {'RUNNING_MODAL'}
            if event.type == 'RIGHT_ARROW':
                p.angle = geometry.wrap(p.angle + step)
                return {'RUNNING_MODAL'}
            if event.type == 'UP_ARROW':
                p.angle = 0.0
                return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}


class IMAGE_OT_rotate_canvas_by(bpy.types.Operator):
    """Rotate the canvas view by a number of degrees"""
    bl_idname = "image.rotate_canvas_by"
    bl_label = "Rotate Canvas By"
    bl_options = {'INTERNAL'}

    degrees: FloatProperty(name="Degrees", default=15.0)

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return (space is not None and space.type == 'IMAGE_EDITOR'
                and space.image is not None and space.ui_mode in core.VIEW_MODES)

    def execute(self, context):
        p = core.props(context)
        if not core.is_modal_running():
            core.ensure_controller(context)
        p.angle = geometry.wrap(p.angle + math.radians(self.degrees))
        return {'FINISHED'}


class IMAGE_OT_rotate_canvas_reset(bpy.types.Operator):
    """Reset the canvas rotation to 0 degrees"""
    bl_idname = "image.rotate_canvas_reset"
    bl_label = "Reset Rotation"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        core.props(context).angle = 0.0
        return {'FINISHED'}


class IMAGE_OT_rotate_canvas_drag(bpy.types.Operator):
    """Drag to rotate the Image Editor canvas view"""
    bl_idname = "image.rotate_canvas_drag"
    bl_label = "Rotate Canvas"
    bl_options = {'BLOCKING'}

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return (space is not None and space.type == 'IMAGE_EDITOR'
                and space.image is not None and space.ui_mode in core.VIEW_MODES)

    def invoke(self, context, event):
        area = core.image_area_under_mouse(context.window, event.mouse_x, event.mouse_y) or context.area
        region = core.window_region(area) if area is not None else context.region
        if area is None or region is None:
            return {'CANCELLED'}
        p = core.props(context)
        self._area = area
        self._region = region
        self._enabled0 = p.enabled
        self._need_controller = not (p.enabled and core.is_modal_running())
        self._angle0 = p.angle
        p.enabled = True
        cx, cy, _, _ = core.image_center(region)
        px, py = event.mouse_x - region.x, event.mouse_y - region.y
        self._mouse_angle0 = math.atan2(py - cy, px - cx)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        p = core.props(context)
        region = self._region
        if region is None or self._area is None:
            p.angle = self._angle0
            p.enabled = self._enabled0
            return {'CANCELLED'}
        if event.type in MOVE_EVENTS:
            cx, cy, _, _ = core.image_center(region)
            px, py = event.mouse_x - region.x, event.mouse_y - region.y
            new = self._angle0 + (math.atan2(py - cy, px - cx) - self._mouse_angle0)
            if event.shift or event.ctrl:
                new = geometry.snap(new, SNAP_DEG)
            p.angle = geometry.wrap(new)
            self._area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            if self._need_controller:
                if abs(geometry.wrap(p.angle)) >= core.EPS:
                    core.ensure_controller(context, area=self._area, region=self._region)
                else:
                    p.enabled = self._enabled0
            return {'FINISHED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            p.angle = self._angle0
            p.enabled = self._enabled0
            self._area.tag_redraw()
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


classes = (
    IMAGE_OT_rotate_canvas_toggle,
    IMAGE_OT_rotate_canvas_by,
    IMAGE_OT_rotate_canvas_reset,
    IMAGE_OT_rotate_canvas_drag,
)
