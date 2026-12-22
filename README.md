# Rotate Canvas

<img src="rotate_canvas_icon_256.png" width="96" align="right" alt="Rotate Canvas icon">

A Blender extension that rotates the view of the image in the Image Editor while you paint,
like turning a sheet of paper. The image pixels are never rotated or copied. Only the display is
rotated, and your strokes are mapped back so they land under the cursor.

Developed and tested on Blender 5.3.1 (Linux and Windows). Free and open source (GPL-3.0-or-later).

![Rotate Canvas demo](demo.gif)

## Install
1. Download `rotate_canvas-0.4.0.zip` from the **Releases** page.
2. In Blender: Edit > Preferences > Get Extensions, open the arrow at the top right, and choose
   **Install from Disk...**, then pick the zip.
3. Tick the extension, then **restart Blender**. Restart again after every update.

## Use
1. Open an Image Editor (the Texture Paint workspace works well), open an image, and set the mode to **Paint**. An image must be loaded.
2. Click the rotate button in the Image Editor header, pick the **Rotate Canvas** tool in the left toolbar,
   or press **N**, open the **Rotate** tab and click **Rotated Canvas**.
3. Set the angle with the slider, by dragging with the Rotate Canvas tool, or with the -90 / -15 / +15 / +90 buttons.
   **Reset** returns to 0.
4. Tick **Show UV Overlay** to keep the active mesh's UV layout visible and rotating with the canvas.

Shortcuts (while Rotated Canvas is on and the mouse is over the image):
- `4` / `6` (or Numpad `4` / `6`): rotate by 15 degrees, Krita-style. In View mode while rotated, these replace the `4` zoom preset.
- `5` (or Numpad `5`): reset to 0 degrees
- `Ctrl+Left` / `Ctrl+Right` / `Ctrl+Up`: rotate by 15 degrees / reset (older shortcuts)
- Hold `R` and drag, or drag with the Rotate Canvas tool: rotate around the image center. `Shift` or `Ctrl` snaps to 15 degrees. `Esc` or right-click cancels.
- `S`: eyedropper
- `Shift`+drag: smooth (blur) stroke while rotated
- `Ctrl`+drag: paint with the secondary color (Blender's "invert" mode). This is not a true eraser.

At 0 degrees the extension steps aside and Blender paints normally.

## Works while rotated
UV layout overlay; Brush, Blur, Smear, Fill and Mask tools; eyedropper (`S`); `Shift`+drag smooth;
`Ctrl`+drag secondary color; pen pressure and tilt; undo and redo; pan and zoom; brush size matches
Blender's own strokes; non-square images; save and reopen (rotation resets).

## Known limits
- Clone does not work while the view is rotated. Selecting it shows the view unrotated.
- Annotations (blue pen lines) are hidden while rotated. They return at 0 degrees. Nothing is deleted.
- Alt+click is ignored while rotated.
- Rotation is always around the image center, not around the cursor.
- The UV overlay is redrawn in Python, so very dense meshes may feel slower while rotating. Untick **Show UV Overlay** if so.
- The rotated view may look slightly rougher than Blender's own display. The painted pixels are not affected.
- The `S` eyedropper key was reported not to work on one setup, possibly a key conflict. Please open an issue if it happens to you.
- Pen pressure and tilt were tested by a contributor with a Huion tablet on Linux. Other tablets and Windows are untested.
- Not tested: stroke methods such as Space, Airbrush, Anchored and Line, Stabilize Stroke, symmetry painting, very large images, macOS, and Blender versions other than 5.3.1.

## Why these limits exist
Blender extensions are Python only. Python cannot change how the Image Editor draws or how its
tools read the view, so anything Blender draws itself has to be redrawn by the extension.

## Help wanted
Clone, annotations, rotating around the cursor, faster UV overlay for dense meshes, and testing on
tablets, macOS and other Blender versions. Pull requests are welcome.

## Reporting a bug
Open an Issue and include your Blender version, operating system and what you did. If you can,
tick **Debug info** at the bottom of the Rotate tab, repeat the problem, and paste the last lines of
the `rotate_canvas_log` text block (Text Editor, hover and press Ctrl+End). The Rotate tab also
shows the extension version and the last error.

## Credits
UV overlay, pen pressure and tilt, header button, toolbar tool and Krita-style shortcuts by
[querrieoh](https://github.com/querrieoh).

## License
GPL-3.0-or-later. See `LICENSE`.
