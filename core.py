"""Shared logic: view transform, drawing the rotated image, painting through it."""

import math
import time

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import geometry

EPS = 1e-6
STEP_PX = 3.0   # screen pixels between interpolated stroke points
FALLBACK_BG = (0.16, 0.16, 0.16, 1.0)
VIEW_MODES = {'VIEW', 'PAINT'}
ROTATE_TOOL_ID = "rotate_canvas.rotate_view"
# Tools we cannot remap yet. In these cases the view is shown unrotated instead,
# so what you see always matches what the tool will do.
UNSUPPORTED_TOOL_WORDS = ("clone", "annotat", "sample", "eyedrop")
LINEAR_TEX_FORMATS = {'SRGB8_A8', 'SRGB8_ALPHA8', 'SRGBA8', 'RGBA16F', 'RGBA32F', 'RGB16F', 'RGB32F'}
UV_CACHE_TTL = 0.5  # seconds (for Object/Paint mode edge extraction)

SIZE_FACTOR = 0.5

_state = {
    "handle": None,
    "session": 0,
    "modal_session": None,
    "stroke_keys": None,
    "error": "",
    "size_info": "-",
    "uv_cache": {"key": None, "time": 0.0, "edges": []},
}


# ------------------------------------------------------------------ session
def bump_session():
    _state["session"] += 1
    _state["modal_session"] = None
    _state["uv_cache"] = {"key": None, "time": 0.0, "edges": []}
    return _state["session"]


def current_session():
    return _state["session"]


def set_modal_running(session):
    _state["modal_session"] = session


def clear_modal_session(session):
    if _state["modal_session"] == session:
        _state["modal_session"] = None


def is_modal_running():
    return _state["modal_session"] is not None and _state["modal_session"] == _state["session"]


def ensure_controller(context, area=None, region=None):
    """Ensure the modal controller is running so rotated strokes are always remapped."""
    if is_modal_running():
        return True
    try:
        if area is not None:
            reg = region or window_region(area)
            if reg is not None:
                with context.temp_override(window=context.window, area=area, region=reg,
                                           space_data=area.spaces.active):
                    bpy.ops.image.rotate_canvas_toggle('INVOKE_DEFAULT', ensure=True)
                return is_modal_running()
        bpy.ops.image.rotate_canvas_toggle('INVOKE_DEFAULT', ensure=True)
        return is_modal_running()
    except Exception as exc:
        set_error(f"{type(exc).__name__}: {exc}")
        return False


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
    """Append a line to the text block 'rotate_canvas_log' (keeps the last 300 lines).
    Only when the 'Debug info' checkbox in the Rotate panel is on."""
    try:
        if not bpy.context.window_manager.rotate_canvas.debug:
            return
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


def is_rotate_tool(context):
    return tool_idname(context) == ROTATE_TOOL_ID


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


def _uv_line_color(space=None):
    """Match Blender's native Paint-mode UV overlay color (theme uv_shadow, not orange)."""
    alpha = 0.7
    try:
        uv_ed = getattr(space, "uv_editor", None)
        if uv_ed is not None:
            uv_alpha = float(getattr(uv_ed, "uv_edge_opacity", getattr(uv_ed, "uv_opacity", 1.0)))
            if 0.0 < uv_alpha <= 1.0:
                alpha = uv_alpha
    except Exception:
        pass
    try:
        c = bpy.context.preferences.themes[0].image_editor.uv_shadow
        a = float(c[3]) * alpha if len(c) > 3 else alpha
        return (c[0], c[1], c[2], a)
    except Exception:
        return (0.44, 0.44, 0.44, alpha)


def _image_shader(image, texture):
    """Pick the built-in image shader matching the texture's color space.

    When Blender uploads float or sRGB-decoded images via gpu.texture.from_image(),
    sampling returns scene-linear RGB; drawing those with the raw 'IMAGE' shader
    skips sRGB encoding and darkens the canvas. Non-color/raw data maps stay linear.
    """
    colorspace = ""
    try:
        colorspace = getattr(getattr(image, "colorspace_settings", None), "name", "")
    except Exception:
        pass
    tex_fmt = getattr(texture, "format", "")
    is_linear = (
        colorspace not in {'Non-Color', 'Raw'}
        and (
            getattr(image, "is_float", False)
            or "SRGB" in tex_fmt
            or tex_fmt in LINEAR_TEX_FORMATS
        )
    )
    if is_linear:
        try:
            return gpu.shader.from_builtin('IMAGE_SCENE_LINEAR_TO_REC709_SRGB')
        except Exception:
            pass
    return gpu.shader.from_builtin('IMAGE')


def _mesh_objects_for_uv(context):
    """Collect visible mesh objects whose UV maps should be shown over the canvas."""
    seen = set()
    objs = []
    candidates = []
    if getattr(context, "active_object", None) is not None:
        candidates.append(context.active_object)
    selected = getattr(context, "selected_objects", None) or ()
    candidates.extend(selected)
    for obj in candidates:
        if obj is None or obj.type != 'MESH' or obj.data is None or obj.name in seen:
            continue
        try:
            if hasattr(obj, "visible_get") and not obj.visible_get():
                continue
        except Exception:
            pass
        seen.add(obj.name)
        objs.append(obj)
    return objs


def _extract_uv_edges(objs):
    """Extract deduplicated UV edge pairs (u0, v0, u1, v1) from mesh objects."""
    edges = []
    seen_edges = set()

    def add_edge(u0, v0, u1, v1):
        p0 = (round(u0, 5), round(v0, 5))
        p1 = (round(u1, 5), round(v1, 5))
        key = (p0, p1) if p0 <= p1 else (p1, p0)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append((u0, v0, u1, v1))

    for obj in objs:
        mesh = obj.data
        if getattr(obj, "mode", 'OBJECT') == 'EDIT':
            try:
                import bmesh
                bm = bmesh.from_edit_mesh(mesh)
                uv_layer = bm.loops.layers.uv.active
                if uv_layer is None:
                    continue
                for face in bm.faces:
                    loops = face.loops
                    n = len(loops)
                    for i in range(n):
                        uv0 = loops[i][uv_layer].uv
                        uv1 = loops[(i + 1) % n][uv_layer].uv
                        add_edge(uv0.x, uv0.y, uv1.x, uv1.y)
            except Exception:
                continue
        else:
            uv_layer = mesh.uv_layers.active
            if uv_layer is None:
                continue
            uv_data = uv_layer.data
            for poly in mesh.polygons:
                loop_indices = poly.loop_indices
                n = len(loop_indices)
                for i in range(n):
                    uv0 = uv_data[loop_indices[i]].uv
                    uv1 = uv_data[loop_indices[(i + 1) % n]].uv
                    add_edge(uv0.x, uv0.y, uv1.x, uv1.y)
    return edges


def _uv_edges_cached(objs):
    """Cache Object/Paint-mode UV edges briefly so painting dense meshes stays smooth."""
    if not objs:
        return []
    any_edit = any(getattr(o, "mode", 'OBJECT') == 'EDIT' for o in objs)
    if any_edit:
        return _extract_uv_edges(objs)

    key = tuple(
        (
            o.name,
            getattr(o, "mode", 'OBJECT'),
            len(o.data.polygons),
            len(o.data.loops),
            o.data.uv_layers.active.name if o.data.uv_layers.active else "",
        )
        for o in objs
    )
    now = time.monotonic()
    cache = _state["uv_cache"]
    if cache["key"] == key and (now - cache["time"]) < UV_CACHE_TTL:
        return cache["edges"]

    edges = _extract_uv_edges(objs)
    _state["uv_cache"] = {"key": key, "time": now, "edges": edges}
    return edges


def _collect_uv_segments(context, region, angle):
    """Build rotated screen-space line vertices for active mesh UV edges."""
    objs = _mesh_objects_for_uv(context)
    edges = _uv_edges_cached(objs)
    if not edges:
        return []

    v2d = region.view2d
    x0, y0 = v2d.view_to_region(0.0, 0.0, clip=False)
    x1, y1 = v2d.view_to_region(1.0, 1.0, clip=False)
    sx, sy = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    c, s = math.cos(angle), math.sin(angle)

    verts = []
    for u0, v0, u1, v1 in edges:
        dx0, dy0 = (u0 - 0.5) * sx, (v0 - 0.5) * sy
        dx1, dy1 = (u1 - 0.5) * sx, (v1 - 0.5) * sy
        verts.append((cx + dx0 * c - dy0 * s, cy + dx0 * s + dy0 * c))
        verts.append((cx + dx1 * c - dy1 * s, cy + dx1 * s + dy1 * c))
    return verts


def _draw_uv_overlay(context, space, region, angle):
    """Draw the active mesh UV layout rotated along with the canvas."""
    p = props(context)
    if not p.show_uv_overlay:
        return
    overlay = getattr(space, "overlay", None)
    if overlay is not None and not getattr(overlay, "show_overlays", True):
        return

    verts = _collect_uv_segments(context, region, angle)
    if not verts:
        return

    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    batch = batch_for_shader(shader, 'LINES', {"pos": verts})
    gpu.state.line_width_set(1.0)
    shader.bind()
    shader.uniform_float("color", _uv_line_color(space))
    batch.draw(shader)


def draw_callback():
    context = bpy.context
    space = context.space_data
    region = context.region
    if space is None or space.type != 'IMAGE_EDITOR' or region is None:
        return
    if not is_active(context, space):
        return

    image = space.image
    if image is None:
        return
    try:
        texture = gpu.texture.from_image(image)
    except Exception:
        return

    angle = props(context).angle
    cx, cy, hw, hh = image_center(region)
    corners = [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]
    pts = [geometry.rotate(cx, cy, angle, x, y) for x, y in corners]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]

    # Draw opaque background without alpha blending.
    gpu.state.blend_set('NONE')
    flat = gpu.shader.from_builtin('UNIFORM_COLOR')
    w, h = region.width, region.height
    bg = batch_for_shader(flat, 'TRI_FAN', {"pos": [(0, 0), (w, 0), (w, h), (0, h)]})
    flat.bind()
    flat.uniform_float("color", _background_color())
    bg.draw(flat)

    gpu.state.blend_set('ALPHA')
    shader = _image_shader(image, texture)
    batch = batch_for_shader(shader, 'TRI_FAN', {"pos": pts, "texCoord": uvs})
    shader.bind()
    shader.uniform_sampler("image", texture)
    batch.draw(shader)

    # Draw rotated UV wireframe on top so UV maps rotate and stay visible with the canvas.
    _draw_uv_overlay(context, space, region, angle)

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
    _state["uv_cache"] = {"key": None, "time": 0.0, "edges": []}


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


def _use_pressure_size(context):
    """Return True if the active Image Paint brush modulates radius by pen pressure."""
    try:
        paint = getattr(context.tool_settings, "image_paint", None)
        brush = getattr(paint, "brush", None) if paint is not None else None
        if brush is None:
            return False
        return bool(getattr(brush, "use_pressure_size", False))
    except Exception:
        return False


def paint_chunk(context, area, region, pts, pressure, mode, tilt=(0.0, 0.0)):
    """Paint a short run of screen points, mapped back through the rotation.

    `pressure` may be a float or a (start, end) pair to interpolate smoothly across `pts`.
    `tilt` may be an (x, y) pair or ((x0, y0), (x1, y1)) to interpolate smoothly.
    """
    angle = props(context).angle
    size, source = _brush_size(context)
    field = size
    # The stroke's "size" is a screen RADIUS, while the Size field is a DIAMETER.
    # Measured on 5.3.1: sending the field value gave strokes about twice as wide as native ones.
    base_size = size * SIZE_FACTOR
    scale_size_by_pressure = _use_pressure_size(context)
    _state["size_info"] = f"field {field:.0f}px ({source}) -> sent {base_size:.1f}"

    if isinstance(pressure, (tuple, list)) and len(pressure) == 2:
        p0, p1 = float(pressure[0]), float(pressure[1])
    else:
        p0 = p1 = float(pressure)
    p0 = max(0.0, min(1.0, p0))
    p1 = max(0.0, min(1.0, p1))

    if (isinstance(tilt, (tuple, list)) and len(tilt) == 2
            and isinstance(tilt[0], (tuple, list))):
        t0 = (float(tilt[0][0]), float(tilt[0][1]))
        t1 = (float(tilt[1][0]), float(tilt[1][1]))
    else:
        t0 = t1 = (float(tilt[0]), float(tilt[1]))

    keys = _stroke_keys()
    count = max(1, len(pts) - 1)
    stroke = []
    for i, (px, py) in enumerate(pts):
        t = (i / count) if len(pts) > 1 else 1.0
        elem_p = p0 + (p1 - p0) * t
        elem_tx = t0[0] + (t1[0] - t0[0]) * t
        elem_ty = t0[1] + (t1[1] - t0[1]) * t
        # Blender's paint.image_paint EXEC_DEFAULT does NOT multiply element["size"] by pressure,
        # even when brush.use_pressure_size is enabled (verified on 5.3.1). Apply it here.
        if scale_size_by_pressure:
            elem_size = max(0.5, base_size * elem_p) if elem_p > 0.0 else 0.0
        else:
            elem_size = base_size
        if scale_size_by_pressure and elem_p <= 0.0:
            continue
        mx, my = screen_to_native(region, px, py, angle)
        element = {
            "name": "",
            "is_start": i == 0,
            "location": (0.0, 0.0, 0.0),
            "mouse": (mx, my),
            "mouse_event": (mx, my),
            "pen_flip": False,
            "pressure": elem_p,
            "size": elem_size,
            "time": float(i) * 0.01,
            "x_tilt": elem_tx,
            "y_tilt": elem_ty,
        }
        stroke.append({k: v for k, v in element.items() if k in keys})

    if not stroke:
        return
    # Ensure the first emitted element is marked as stroke start after any skipped zero-pressure point.
    if "is_start" in keys:
        stroke[0]["is_start"] = True

    kwargs = {"stroke": stroke}
    if mode != 'NORMAL':
        kwargs["mode"] = mode

    with context.temp_override(window=context.window, area=area, region=region,
                               space_data=area.spaces.active):
        bpy.ops.paint.image_paint('EXEC_DEFAULT', **kwargs)
    area.tag_redraw()
