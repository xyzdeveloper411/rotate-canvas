# Rotate Canvas 


<img src="rotate_canvas_icon_256.png" width="96" align="right" alt="Rotate Canvas icon">

A Blender extension that rotates the view of the image in the Image Editor while you paint,
like turning a sheet of paper. The image pixels are never rotated or copied. Only the display is
rotated, and your strokes are mapped back so they land under the cursor.

Developed and tested on Blender 5.3.1 (Linux and Windows). Free and open source (GPL-3.0-or-later).
![Rotate Canvas demo](demo.gif)
## Install
1. Download `rotate_canvas-0.3.0.zip` from the **Releases** page.
2. In Blender: Edit > Preferences > Get Extensions, open the arrow at the top right, and choose
   **Install from Disk...**, then pick the zip.
3. Tick the extension, then **restart Blender**. Restart again after every update.

## Use
1. Open an Image Editor, create or open an image, and set the mode to **Paint**.
2. Press **N**, open the **Rotate** tab, and click **Rotated Canvas**.
3. Set the angle with the slider or the -90 / -15 / +15 / +90 buttons. **Reset** returns to 0.

Shortcuts (mouse over the image):
- Ctrl+Left / Ctrl+Right: rotate by 15 degrees
- Ctrl+Up: reset to 0
- Hold R and drag: rotate like turning paper. Hold Shift to snap to 15 degrees. Esc cancels.
- S: eyedropper, sampling the color under the cursor
- Shift+drag: smooth (blur) stroke while rotated
- Ctrl+drag: erase

At 0 degrees the extension steps aside and Blender paints normally.

## Works while rotated
Brush, Blur, Smear, Fill and Mask tools; eyedropper (S); Shift+drag smooth; Ctrl+drag erase;
undo and redo; pan and zoom; brush size matches Blender's own strokes; non-square images;
save and reopen (rotation resets).

## Known limits
- Clone does not work while the view is rotated. Selecting it shows the view unrotated.
- Annotations (blue pen lines) and the UV layout overlay are hidden while rotated. They return at 0 degrees. Nothing is deleted.
- Alt+click is ignored while rotated.
- Rotation is always around the image center, not around the cursor.
- The rotated view may look slightly rougher than Blender's own display. The painted pixels are not affected.
- Shift+drag smooth works by briefly switching the brush type to Soften for that stroke. If a stroke is interrupted, reselect your brush.
- Not tested: tablet pressure and tilt, stroke methods such as Space, Airbrush, Anchored and Line, Stabilize Stroke, symmetry painting, very large images, macOS, and Blender versions other than 5.3.1.

## Why these limits exist
Blender extensions are Python only. Python cannot change how the Image Editor draws or how its
tools read the view, so anything Blender draws itself has to be redrawn by the extension.

## Help wanted
Clone, annotations, the UV overlay, rotating around the cursor, and testing on tablets, macOS and
other Blender versions. Pull requests are welcome.

## Reporting a bug
Open an Issue and include your Blender version, operating system, what you did, and the last lines
of the `rotate_canvas_log` text block (Text Editor, hover and press Ctrl+End). The panel's
Rotate tab also shows the extension version and the last error.

## License
GPL-3.0-or-later. See `LICENSE`.
