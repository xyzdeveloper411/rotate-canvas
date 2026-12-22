"""Rotate Canvas: rotate the Image Editor view while painting (Blender extension)."""

import math

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, FloatProperty, PointerProperty

from . import core, operators, ui


def _redraw(self, context):
    core.tag_redraw_all()


class RotateCanvasProps(bpy.types.PropertyGroup):
    enabled: BoolProperty(
        name="Rotated Canvas",
        description="Show the image rotated and paint through the rotation",
        default=False,
        update=_redraw,
    )
    angle: FloatProperty(
        name="Angle",
        description="Rotation of the canvas view (counter-clockwise)",
        subtype='ANGLE',
        default=0.0,
        soft_min=-math.pi,
        soft_max=math.pi,
        min=-math.tau,
        max=math.tau,
        update=_redraw,
    )
    show_uv_overlay: BoolProperty(
        name="Show UV Overlay",
        description="Draw the active mesh UV wireframe rotated with the canvas",
        default=True,
        update=_redraw,
    )
    debug: BoolProperty(
        name="Debug info",
        description="Show diagnostics in this panel and write a rotate_canvas_log text block for bug reports",
        default=False,
        update=_redraw,
    )


@persistent
def _on_load(_dummy):
    """The modal controller does not survive loading a file, so switch the state off."""
    try:
        core.bump_session()
        for wm in bpy.data.window_managers:
            wm.rotate_canvas.enabled = False
            wm.rotate_canvas.angle = 0.0
    except Exception:
        pass


classes = (RotateCanvasProps,) + operators.classes + ui.classes


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.rotate_canvas = PointerProperty(type=RotateCanvasProps)
    core.install_draw_handler()
    bpy.types.IMAGE_MT_view.append(ui.view_menu_draw)
    bpy.types.IMAGE_HT_header.append(ui.header_draw)
    ui.register_tools()
    bpy.app.handlers.load_post.append(_on_load)


def unregister():
    core.bump_session()                 # any running modal controller quits
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    ui.unregister_tools()
    bpy.types.IMAGE_HT_header.remove(ui.header_draw)
    bpy.types.IMAGE_MT_view.remove(ui.view_menu_draw)
    core.remove_draw_handler()
    del bpy.types.WindowManager.rotate_canvas
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
