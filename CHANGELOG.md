# Changelog

## 0.4.0
- UV layout overlay that rotates with the canvas, with a "Show UV Overlay" toggle (by querrieoh).
- Pen pressure and tilt while rotated (by querrieoh, tested on a Huion tablet).
- Rotate button in the Image Editor header and a Rotate Canvas tool in the left toolbar (by querrieoh).
- Krita-style shortcuts: 4 and 6 rotate, 5 resets (by querrieoh).
- Color-managed drawing of the canvas for sRGB and float images (by querrieoh).
- Diagnostics and the rotate_canvas_log text block are now off by default. Tick "Debug info" in the Rotate tab for bug reports.
- Documentation: Ctrl+drag paints with the secondary color, it is not a true eraser.
- Manifest: copyright lines added.

## 0.3.0 - first public release
- Rotated Image Editor view while painting, with strokes mapped back under the cursor.
- Brush, Blur, Smear, Fill and Mask while rotated.
- Eyedropper (S) mapped through the rotation.
- Shift+drag smooth while rotated.
- Ctrl+drag, undo and redo, pan and zoom, non-square images.
- Brush size matches Blender's own strokes.
- Rotation controls: slider, step buttons, Ctrl+arrow keys, hold R and drag.
- Known limits: Clone, annotations, UV overlay.
