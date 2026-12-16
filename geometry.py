"""Pure geometry helpers. No Blender imports, so they can be tested anywhere.

Conventions: angles are radians, counter-clockwise on screen (region pixels,
y up), which is how the rotated image is drawn.
"""

import math


def wrap(angle):
    """Normalise an angle to [-pi, pi]."""
    return math.remainder(angle, math.tau)


def rotate(cx, cy, angle, px, py):
    """Rotate point (px, py) around (cx, cy) by angle (counter-clockwise)."""
    c, s = math.cos(angle), math.sin(angle)
    dx, dy = px - cx, py - cy
    return cx + dx * c - dy * s, cy + dx * s + dy * c


def inverse_rotate(cx, cy, angle, px, py):
    """Undo rotate(): map a point on the rotated picture back to unrotated space."""
    return rotate(cx, cy, -angle, px, py)


def snap(angle, step_degrees):
    """Round an angle to the nearest multiple of step_degrees."""
    step = math.radians(step_degrees)
    return round(angle / step) * step


def interpolate(last, current, step):
    """Points from `last` to `current`, about `step` apart, starting at `last`.

    Returns None if the two points are less than one pixel apart.
    """
    lx, ly = last
    px, py = current
    dist = math.hypot(px - lx, py - ly)
    if dist < 1.0:
        return None
    n = max(1, int(dist / step))
    pts = [(lx, ly)]
    for k in range(1, n + 1):
        t = k / n
        pts.append((lx + (px - lx) * t, ly + (py - ly) * t))
    return pts
