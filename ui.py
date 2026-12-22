"""Sidebar panel, header button, left-toolbar tool, and View-menu entry."""

import math

import bpy
from bpy.types import WorkSpaceTool

from . import core


class IMAGE_PT_rotate_canvas(bpy.types.Panel):
    bl_label = "Rotate Canvas"
    bl_idname = "IMAGE_PT_rotate_canvas"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Rotate"

    def draw(self, context):
        layout = self.layout
        p = core.props(context)
        space = context.space_data

        layout.operator("image.rotate_canvas_toggle", text="Rotated Canvas", depress=p.enabled)

        col = layout.column()
        col.enabled = p.enabled
        col.prop(p, "angle", text="Angle")
        col.prop(p, "show_uv_overlay", text="Show UV Overlay")
        row = col.row(align=True)
        for degrees in (-90, -15, 15, 90):
            op = row.operator("image.rotate_canvas_by", text=f"{degrees:+d}\u00b0")
            op.degrees = degrees
        col.operator("image.rotate_canvas_reset", text="Reset", icon='LOOP_BACK')

        if p.enabled and space is not None:
            if space.ui_mode not in core.VIEW_MODES:
                layout.label(text="Use View or Paint mode", icon='INFO')
            elif space.ui_mode == 'PAINT' and not core.tool_supported(context):
                layout.label(text="Tool not supported: view unrotated", icon='INFO')

        if core.last_error():
            err = layout.box()
            err.alert = True
            err.label(text="Last error:", icon='ERROR')
            err.label(text=core.last_error())

        box = layout.box()
        box.label(text="Krita-style shortcuts:")
        box.label(text="4 / 6: rotate -15\u00b0 / +15\u00b0")
        box.label(text="5: reset to 0\u00b0")
        box.label(text="Hold R + drag: rotate (Shift snaps)")
        box.label(text="Ctrl+Left / Right / Up: legacy")

        if p.debug:
            small = layout.column()
            small.scale_y = 0.8
            small.label(text=f"Active tool: {core.tool_idname(context) or '-'}")
            small.label(text=f"Brush size sent: {core.size_info()}")
            l1, l2 = core.size_probe(context)
            small.label(text=l1)
            small.label(text=l2)
            small.label(text=f"Modal ops: {core.modal_ops_text(context) or 'n/a'}")

        row = layout.row()
        row.scale_y = 0.8
        row.label(text="Rotate Canvas v0.4.0")
        row.prop(p, "debug", text="Debug info")


class IMAGE_WT_rotate_canvas(WorkSpaceTool):
    bl_space_type = 'IMAGE_EDITOR'
    bl_context_mode = 'PAINT'
    bl_idname = "rotate_canvas.rotate_view"
    bl_label = "Rotate Canvas"
    bl_description = "Rotate the Image Editor canvas view like in a drawing program"
    bl_icon = "ops.transform.rotate"
    bl_widget = None
    bl_keymap = (
        ("image.rotate_canvas_drag", {"type": 'LEFTMOUSE', "value": 'PRESS'}, None),
    )

    def draw_settings(context, layout, tool):
        p = core.props(context)
        layout.operator("image.rotate_canvas_toggle", text="", icon='DRIVER_ROTATIONAL_DIFFERENCE', depress=p.enabled)
        sub = layout.row(align=True)
        sub.enabled = p.enabled
        sub.prop(p, "angle", text="")
        sub.operator("image.rotate_canvas_reset", text="", icon='LOOP_BACK')
        layout.prop(p, "show_uv_overlay", text="UV")


def header_draw(self, context):
    space = context.space_data
    if space is None or space.type != 'IMAGE_EDITOR':
        return
    p = core.props(context)
    row = self.layout.row(align=True)
    row.enabled = space.image is not None and space.ui_mode in core.VIEW_MODES
    if p.enabled:
        deg = round(math.degrees(p.angle))
        row.operator(
            "image.rotate_canvas_toggle",
            text=f"{deg}\u00b0",
            icon='DRIVER_ROTATIONAL_DIFFERENCE',
            depress=True,
        )
        row.operator("image.rotate_canvas_reset", text="", icon='LOOP_BACK')
    else:
        row.operator(
            "image.rotate_canvas_toggle",
            text="",
            icon='DRIVER_ROTATIONAL_DIFFERENCE',
            depress=False,
        )


def view_menu_draw(self, context):
    self.layout.separator()
    self.layout.operator("image.rotate_canvas_toggle", text="Rotated Canvas")


def register_tools():
    bpy.utils.register_tool(IMAGE_WT_rotate_canvas, separator=True, group=False)


def unregister_tools():
    try:
        bpy.utils.unregister_tool(IMAGE_WT_rotate_canvas)
    except Exception:
        pass


classes = (IMAGE_PT_rotate_canvas,)
