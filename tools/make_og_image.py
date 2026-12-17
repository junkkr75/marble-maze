#!/usr/bin/env python3
"""Generate og-image.png (1200x630) for Marble³ social/OG previews.

Drawn programmatically with Pillow in the game's own style: warm
paper background with a faint isometric grid, the tilt cube with
depth extruding to the top-right, solid and ghost blocks, the
orange marble and the green goal ring. Flat colors keep the PNG
well under WhatsApp's ~300 KB preview limit.

Usage: python3 tools/make_og_image.py
Writes ../og-image.png relative to this file.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SS = 2  # supersample factor, downscaled at the end for smooth edges
W, H = 1200 * SS, 630 * SS

PAPER = (243, 234, 217)
PAPER_DEEP = (236, 223, 198)
INK = (42, 47, 74)
INK_DIM = (110, 106, 128)
ACCENT = (20, 112, 122)
FRONT = (43, 94, 167)       # Ocean face
FRONT_LIGHT = (74, 128, 196)
TOP = (224, 160, 46)        # Gold face
RIGHT = (184, 74, 110)      # plum side
BLOCK = (42, 47, 74)
MARBLE = (228, 87, 46)
GOAL = (46, 160, 90)
CREAM = (255, 250, 240)


def font(size, bold=True, serif=False):
    if serif:
        name = "DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"
        path = f"/usr/share/fonts/truetype/dejavu/{name}"
    else:
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        path = f"/usr/share/fonts/truetype/dejavu/{name}"
    return ImageFont.truetype(path, size * SS)


def pt(x, y):
    return (x * SS, y * SS)


def main():
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img, "RGBA")

    # Warm paper gradient bands + faint isometric grid.
    for i in range(24):
        t = i / 23
        col = tuple(int(PAPER[c] + (PAPER_DEEP[c] - PAPER[c]) * t)
                    for c in range(3))
        d.rectangle([0, H * i // 24, W, H * (i + 1) // 24], fill=col)
    grid = (42, 47, 74, 22)
    step = 56 * SS
    for x in range(-H, W + H, step):
        d.line([(x, 0), (x + H // 2, H)], fill=grid, width=2 * SS)
        d.line([(x, 0), (x - H // 2, H)], fill=grid, width=2 * SS)

    # --- The cube (right side), depth extruding top-right ---
    fx, fy, fs = 712, 205, 330          # front face origin + size
    dx, dy = 96, -96                    # depth offset
    cell = fs / 4

    # Soft shadow under the cube.
    d.ellipse([pt(fx - 30, fy + fs + 18), pt(fx + fs + dx + 10, fy + fs + 74)],
              fill=(84, 62, 25, 46))

    # Top and right faces.
    d.polygon([pt(fx, fy), pt(fx + dx, fy + dy),
               pt(fx + fs + dx, fy + dy), pt(fx + fs, fy)], fill=TOP)
    d.polygon([pt(fx + fs, fy), pt(fx + fs + dx, fy + dy),
               pt(fx + fs + dx, fy + fs + dy), pt(fx + fs, fy + fs)],
              fill=RIGHT)
    # Grid lines on top/right faces (depth lanes).
    for i in range(1, 4):
        t = i / 4
        d.line([pt(fx + fs * t, fy), pt(fx + fs * t + dx, fy + dy)],
               fill=(255, 250, 240, 110), width=3 * SS)
        d.line([pt(fx + dx * t, fy + dy * t),
                pt(fx + fs + dx * t, fy + dy * t)],
               fill=(255, 250, 240, 110), width=3 * SS)
        d.line([pt(fx + fs, fy + fs * t),
                pt(fx + fs + dx, fy + fs * t + dy)],
               fill=(255, 250, 240, 110), width=3 * SS)
        d.line([pt(fx + fs + dx * t, fy + dy * t),
                pt(fx + fs + dx * t, fy + fs + dy * t)],
               fill=(255, 250, 240, 110), width=3 * SS)

    # Front face with checkerboard lane shading.
    d.rectangle([pt(fx, fy), pt(fx + fs, fy + fs)], fill=FRONT)
    for cx in range(4):
        for cy in range(4):
            if (cx + cy) % 2 == 0:
                d.rectangle([pt(fx + cx * cell, fy + cy * cell),
                             pt(fx + (cx + 1) * cell, fy + (cy + 1) * cell)],
                            fill=FRONT_LIGHT)
    for i in range(5):
        d.line([pt(fx + i * cell, fy), pt(fx + i * cell, fy + fs)],
               fill=(255, 250, 240, 130), width=3 * SS)
        d.line([pt(fx, fy + i * cell), pt(fx + fs, fy + i * cell)],
               fill=(255, 250, 240, 130), width=3 * SS)

    def cell_box(cx, cy, inset=9):
        return [pt(fx + cx * cell + inset, fy + cy * cell + inset),
                pt(fx + (cx + 1) * cell - inset, fy + (cy + 1) * cell - inset)]

    # Solid blocks (in the marble's lane) + one ghost (other lane).
    for cx, cy in [(1, 1), (2, 2), (1, 3), (3, 2)]:
        d.rounded_rectangle(cell_box(cx, cy), radius=14 * SS, fill=BLOCK)
        box = cell_box(cx, cy)
        d.rounded_rectangle([box[0], (box[1][0], box[0][1] + 16 * SS)],
                            radius=8 * SS, fill=(255, 250, 240, 60))
    ghost = cell_box(2, 0)
    for seg in range(0, 100, 14):  # dashed outline
        t0, t1 = seg / 100, min(seg + 8, 100) / 100
        for a, b in [((ghost[0][0], ghost[0][1]), (ghost[1][0], ghost[0][1])),
                     ((ghost[1][0], ghost[0][1]), (ghost[1][0], ghost[1][1])),
                     ((ghost[1][0], ghost[1][1]), (ghost[0][0], ghost[1][1])),
                     ((ghost[0][0], ghost[1][1]), (ghost[0][0], ghost[0][1]))]:
            d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0),
                    (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)],
                   fill=(255, 250, 240, 170), width=4 * SS)

    # Goal ring (top-right cell) with glow.
    gx, gy = fx + 3.5 * cell, fy + 0.5 * cell
    for r, alpha in [(52, 46), (44, 80)]:
        d.ellipse([pt(gx - r, gy - r), pt(gx + r, gy + r)],
                  fill=(46, 200, 110, alpha))
    d.ellipse([pt(gx - 34, gy - 34), pt(gx + 34, gy + 34)],
              outline=GOAL, width=13 * SS)
    d.ellipse([pt(gx - 10, gy - 10), pt(gx + 10, gy + 10)], fill=GOAL)

    # Marble (bottom-left cell) with shadow + highlight.
    mx, my = fx + 0.5 * cell, fy + 3.5 * cell
    d.ellipse([pt(mx - 34, my + 22), pt(mx + 38, my + 44)],
              fill=(20, 24, 48, 90))
    d.ellipse([pt(mx - 36, my - 36), pt(mx + 36, my + 36)], fill=MARBLE)
    d.ellipse([pt(mx - 36, my - 36), pt(mx + 36, my + 36)],
              outline=(160, 52, 22), width=4 * SS)
    d.ellipse([pt(mx - 20, my - 24), pt(mx + 2, my - 4)], fill=(255, 226, 205))

    # Cube outline.
    outline = [pt(fx, fy + fs), pt(fx, fy), pt(fx + dx, fy + dy),
               pt(fx + fs + dx, fy + dy), pt(fx + fs + dx, fy + fs + dy),
               pt(fx + fs, fy + fs)]
    d.line(outline + [outline[0]], fill=INK, width=6 * SS, joint="curve")
    d.line([pt(fx + fs, fy), pt(fx + fs, fy + fs)], fill=INK, width=5 * SS)
    d.line([pt(fx, fy), pt(fx + fs, fy)], fill=INK, width=5 * SS)

    # --- Title block (left) ---
    x = 84
    # Tier diamonds.
    for i, col in enumerate([(42, 157, 143), (224, 160, 46), (184, 74, 110)]):
        cx, cy, r = x + 14 + i * 44, 118, 13
        d.polygon([pt(cx, cy - r), pt(cx + r, cy), pt(cx, cy + r),
                   pt(cx - r, cy)], fill=col)
    d.text(pt(x, 152), "Marble³", font=font(118, serif=True), fill=INK)
    d.text(pt(x + 4, 292), "The tilt-cube marble maze",
           font=font(38, serif=True), fill=ACCENT)
    d.line([pt(x + 4, 362), pt(x + 190, 362)], fill=TOP, width=7 * SS)
    lines = ["Rotate the cube in 90° steps —",
             "gravity changes, and the",
             "maze changes with it."]
    for i, line in enumerate(lines):
        d.text(pt(x + 4, 388 + i * 50), line, font=font(37, bold=False),
               fill=INK_DIM)
    d.text(pt(x + 4, 552), "15 LEVELS  ·  DAILY CHALLENGE",
           font=font(27), fill=INK)

    img = img.resize((1200, 630), Image.LANCZOS)
    out = Path(__file__).resolve().parent.parent / "og-image.png"
    img.save(out, optimize=True)
    print(out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
