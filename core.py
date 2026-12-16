"""Shared logic: view transform, drawing the rotated image, painting through it."""

import math

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import geometry

EPS = 1e-6
STEP_PX = 3.0   # screen pixels between interpolated stroke points
FALLBACK_BG = (0.16, 0.16, 0.16, 1.0)
VIEW_MODES = {'VIEW', 'PAINT'}
# Tools we cannot remap yet. In these cases the view is shown unrotated instead,
# so what you see always matches what the tool will do.
UNSUPPORTED_TOOL_WORDS = ("clone", "annotat", "sample", "eyedrop")

SIZE_FACTOR = 0.5

_state = {"handle": None, "session": 0, "stroke_keys": None, "error": "", "size_info": "-"}


# ------------------------------------------------------------------ session
def bump_session():
    _state["session"] += 1
    return _state["session"]


def current_session():
    return _state["session"]


def set_error(message):
    _state["error"] = message[:120]
    tag_redraw_all()


def clear_error():
    _state["error"] = ""


def size_info():
    return _state["size_info"]


def last_error():
    return _state["error"]


def log(message):
    """Append a line to the text block 'rotate_canvas_log' (keeps the last 300 lines)."""
    try:
        tb = bpy.data.texts.get("rotate_canvas_log") or bpy.data.texts.new("rotate_canvas_log")
        lines = tb.as_string().splitlines()[-300:]
        lines.append(message)
        tb.clear()
        tb.write("\n".join(lines) + "\n")
    except Exception:
        pass


def modal_ops_text(context):
    """Names of operators currently running modal in this window (diagnostic)."""
    try:
        win = context.window
        ops = getattr(win, "modal_operators", None)
        if ops is None:
            return None
        return ", ".join(op.bl_idname for op in ops) or "none"
    except Exception as exc:
        return f"err({exc})"


# ------------------------------------------------------------------ state queries
def props(context):
    return context.window_manager.rotate_canvas


def tool_idname(context):
    try:
        tool = context.workspace.tools.from_space_image_mode('PAINT', create=False)
        return tool.idname if tool else ""
    except Exception:
        return ""


def tool_supported(context):
    name = tool_idname(context).lower()
    return not any(word in name for word in UNSUPPORTED_TOOL_WORDS)


def can_view_rotate(context, space):
    """Rotation controls (keys, drag, buttons) may act."""
    p = props(context)
    return bool(p.enabled and space is not None and space.image is not None
                and space.ui_mode in VIEW_MODES)


def is_active(context, space):
    """The rotated view is actually being shown and painted through."""
    if not can_view_rotate(context, space):
        return False
    if abs(geometry.wrap(props(context).angle)) < EPS:
        return False
    if space.ui_mode == 'PAINT' and not tool_supported(context):
        return False
    return True


# ------------------------------------------------------------------ editor lookup
def image_area_under_mouse(window, mx, my):
    for area in window.screen.areas:
        if (area.type == 'IMAGE_EDITOR'
                and area.x <= mx < area.x + area.width
                and area.y <= my < area.y + area.height):
            return area
    return None


def window_region(area):
    for region in area.regions:
        if region.type == 'WINDOW':
            return region
    return None


def over_canvas(area, region, mx, my):
    """mx, my in window coordinates. False over toolbar, sidebar, header, shelf."""
    for r in area.regions:
        if (r.type != 'WINDOW' and r.width > 1 and r.height > 1
                and r.x <= mx < r.x + r.width and r.y <= my < r.y + r.height):
            return False
    return (region.x <= mx < region.x + region.width
            and region.y <= my < region.y + region.height)


def tag_redraw_all():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                area.tag_redraw()


# ------------------------------------------------------------------ transform
def image_center(region):
    """Image center and half-size in region pixels, for the current pan/zoom."""
    v2d = region.view2d
    x0, y0 = v2d.view_to_region(0.0, 0.0, clip=False)
    x1, y1 = v2d.view_to_region(1.0, 1.0, clip=False)
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0, abs(x1 - x0) / 2.0, abs(y1 - y0) / 2.0


def screen_to_native(region, px, py, angle):
    cx, cy, _, _ = image_center(region)
    return geometry.inverse_rotate(cx, cy, angle, px, py)


# ------------------------------------------------------------------ drawing
def _background_color():
    try:
        c = bpy.context.preferences.themes[0].image_editor.space.back
        return (c[0], c[1], c[2], 1.0)
    except Exception:
        return FALLBACK_BG


def draw_callback():
    context = bpy.context
    space = context.space_data
    region = context.region
    if space is None or space.type != 'IMAGE_EDITOR' or region is None:
        return
    if not is_active(context, space):
        return

    angle = props(context).angle
    cx, cy, hw, hh = image_center(region)
    corners = [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]
    pts = [geometry.rotate(cx, cy, angle, x, y) for x, y in corners]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]

    gpu.state.blend_set('ALPHA')

    flat = gpu.shader.from_builtin('UNIFORM_COLOR')
    w, h = region.width, region.height
    bg = batch_for_shader(flat, 'TRI_FAN', {"pos": [(0, 0), (w, 0), (w, h), (0, h)]})
    flat.bind()
    flat.uniform_float("color", _background_color())
    bg.draw(flat)

    texture = gpu.texture.from_image(space.image)
    shader = gpu.shader.from_builtin('IMAGE')
    batch = batch_for_shader(shader, 'TRI_FAN', {"pos": pts, "texCoord": uvs})
    shader.bind()
    shader.uniform_sampler("image", texture)
    batch.draw(shader)

    gpu.state.blend_set('NONE')


def install_draw_handler():
    if _state["handle"] is None:
        _state["handle"] = bpy.types.SpaceImageEditor.draw_handler_add(
            draw_callback, (), 'WINDOW', 'POST_PIXEL')


def remove_draw_handler():
    if _state["handle"] is not None:
        try:
            bpy.types.SpaceImageEditor.draw_handler_remove(_state["handle"], 'WINDOW')
        except Exception:
            pass
        _state["handle"] = None


# ------------------------------------------------------------------ painting
def _stroke_keys():
    if _state["stroke_keys"] is None:
        keys = set(bpy.types.OperatorStrokeElement.bl_rna.properties.keys())
        keys.discard("rna_type")
        _state["stroke_keys"] = keys
    return _state["stroke_keys"]


def _brush_size(context):
    """Return (size, source). The Size field in Blender 5.3 follows paint.unified_paint_settings.size
    (confirmed by the 0.1.9 readout), even when use_unified_size reads False."""
    ts = context.tool_settings
    paint = getattr(ts, "image_paint", None)
    brush = getattr(paint, "brush", None) if paint is not None else None
    try:
        ups = getattr(paint, "unified_paint_settings", None)
        if ups is not None and float(ups.size) > 0:
            return float(ups.size), "unified"
    except Exception:
        pass
    try:
        ups = getattr(ts, "unified_paint_settings", None)
        if ups is not None and ups.use_unified_size:
            return float(ups.size), "unified-ts"
    except Exception:
        pass
    try:
        if brush is not None:
            return float(brush.size), "brush"
    except Exception:
        pass
    return 50.0, "fallback"


def size_probe(context):
    """Live readout of every size value Blender exposes, to compare with the Size field."""
    ts = context.tool_settings
    paint = getattr(ts, "image_paint", None)
    brush = getattr(paint, "brush", None) if paint is not None else None
    ups = getattr(paint, "unified_paint_settings", None) if paint is not None else None

    def grab(obj, attr):
        if obj is None:
            return "-"
        try:
            v = getattr(obj, attr)
            return f"{v:g}" if not isinstance(v, bool) else str(v)
        except Exception:
            return "?"

    line1 = f"brush.size={grab(brush, 'size')}  brush.unproj={grab(brush, 'unprojected_size')}"
    line2 = (f"unified.size={grab(ups, 'size')}  unified.unproj={grab(ups, 'unprojected_size')}"
             f"  use_unified={grab(ups, 'use_unified_size')}")
    return line1, line2


def image_paint_modes():
    """Stroke modes this Blender's paint.image_paint accepts (diagnostic and capability check)."""
    try:
        props_ = bpy.ops.paint.image_paint.get_rna_type().properties
        return [i.identifier for i in props_["mode"].enum_items]
    except Exception:
        return []


def begin_smooth(context):
    """Prepare a Shift-smooth stroke. Returns (mode, token); mode None means unavailable.
    Uses the SMOOTH stroke mode if this Blender has it, otherwise temporarily switches the
    brush type to Soften (blur) for the stroke. end_smooth(token) restores it."""
    modes = image_paint_modes()
    paint = getattr(context.tool_settings, "image_paint", None)
    brush = getattr(paint, "brush", None) if paint is not None else None
    log(f"SMOOTH modes={modes} brush_type={getattr(brush, 'image_brush_type', '?')}")
    if "SMOOTH" in modes:
        return "SMOOTH", None
    if brush is not None and hasattr(brush, "image_brush_type"):
        try:
            old = brush.image_brush_type
            brush.image_brush_type = 'SOFTEN'
            return 'NORMAL', (brush, old)
        except Exception as exc:
            log(f"SMOOTH swap failed: {exc}")
    return None, None


def end_smooth(token):
    if not token:
        return
    try:
        token[0].image_brush_type = token[1]
    except Exception as exc:
        log(f"SMOOTH restore failed: {exc}")


def sample_color(context, area, region, px, py):
    """Eyedropper: sample the colour under the cursor, mapped back through the rotation."""
    angle = props(context).angle
    mx, my = screen_to_native(region, px, py, angle)
    log(f"SAMPLE screen=({px:.0f},{py:.0f}) native=({mx:.0f},{my:.0f})")
    with context.temp_override(window=context.window, area=area, region=region,
                               space_data=area.spaces.active):
        bpy.ops.paint.sample_color('EXEC_DEFAULT', location=(int(round(mx)), int(round(my))))
    area.tag_redraw()


def paint_chunk(context, area, region, pts, pressure, mode, tilt=(0.0, 0.0)):
    """Paint a short run of screen points, mapped back through the rotation."""
    angle = props(context).angle
    size, source = _brush_size(context)
    field = size
    # The stroke's "size" is a screen RADIUS, while the Size field is a DIAMETER.
    # Measured on 5.3.1: sending the field value gave strokes about twice as wide as native ones.
    size = size * SIZE_FACTOR
    _state["size_info"] = f"field {field:.0f}px ({source}) -> sent {size:.1f}"
    keys = _stroke_keys()
    stroke = []
    for i, (px, py) in enumerate(pts):
        mx, my = screen_to_native(region, px, py, angle)
        element = {
            "name": "",
            "is_start": i == 0,
            "location": (0.0, 0.0, 0.0),
            "mouse": (mx, my),
            "mouse_event": (mx, my),
            "pen_flip": False,
            "pressure": pressure,
            "size": size,
            "time": float(i) * 0.01,
            "x_tilt": float(tilt[0]),
            "y_tilt": float(tilt[1]),
        }
        stroke.append({k: v for k, v in element.items() if k in keys})

    kwargs = {"stroke": stroke}
    if mode != 'NORMAL':
        kwargs["mode"] = mode

    with context.temp_override(window=context.window, area=area, region=region,
                               space_data=area.spaces.active):
        bpy.ops.paint.image_paint('EXEC_DEFAULT', **kwargs)
    area.tag_redraw()
