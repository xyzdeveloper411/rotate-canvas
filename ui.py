"""Sidebar panel and View-menu entry."""

import bpy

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
        box.label(text="Ctrl+Left / Right: rotate 15\u00b0")
        box.label(text="Ctrl+Up: reset")
        box.label(text="Hold R + drag: rotate (Shift snaps)")

        small = layout.column()
        small.scale_y = 0.8
        small.label(text=f"Active tool: {core.tool_idname(context) or '-'}")
        small.label(text=f"Brush size sent: {core.size_info()}")
        l1, l2 = core.size_probe(context)
        small.label(text=l1)
        small.label(text=l2)
        small.label(text="Rotate Canvas v0.3.0")
        small.label(text=f"Modal ops: {core.modal_ops_text(context) or 'n/a'}")


def view_menu_draw(self, context):
    self.layout.separator()
    self.layout.operator("image.rotate_canvas_toggle", text="Rotated Canvas")


classes = (IMAGE_PT_rotate_canvas,)
