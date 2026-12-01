#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — draws one square PNG (1024x1024) of the cutest
tiny robot buddy holding a cup of coffee.

Pure Python standard library only (struct + zlib for the PNG encoder).
Writes /output/entry.png.
"""

import math
import os
import struct
import zlib

W = H = 1024
OUT = "/output/entry.png"


# ---------------------------------------------------------------- canvas ----
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, r, g, b, a):
        """Blend one pixel; a in [0, 1]."""
        if a <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if a >= 1.0:
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b
            return
        ia = 1.0 - a
        self.px[i] = int(r * a + self.px[i] * ia + 0.5)
        self.px[i + 1] = int(g * a + self.px[i + 1] * ia + 0.5)
        self.px[i + 2] = int(b * a + self.px[i + 2] * ia + 0.5)

    # -- signed-distance shapes with smooth (anti-aliased) edges -----------

    def circle(self, cx, cy, r, color, alpha=1.0):
        x0 = max(0, int(cx - r - 2))
        x1 = min(self.w - 1, int(cx + r + 2))
        y0 = max(0, int(cy - r - 2))
        y1 = min(self.h - 1, int(cy + r + 2))
        cr, cg, cb = color
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                d = math.sqrt(dx * dx + dy * dy) - r
                a = clamp(0.5 - d, 0.0, 1.0) * alpha
                if a > 0.0:
                    self.blend(x, y, cr, cg, cb, a)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        x0 = max(0, int(cx - rx - 2))
        x1 = min(self.w - 1, int(cx + rx + 2))
        y0 = max(0, int(cy - ry - 2))
        y1 = min(self.h - 1, int(cy + ry + 2))
        cr, cg, cb = color
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            for x in range(x0, x1 + 1):
                dx = (x - cx) / rx
                d = math.sqrt(dx * dx + dy * dy) - 1.0
                # scale the edge falloff back to roughly pixel units
                a = clamp(0.5 - d * min(rx, ry) * 0.5, 0.0, 1.0) * alpha
                if a > 0.0:
                    self.blend(x, y, cr, cg, cb, a)

    def rrect(self, x, y, w, h, r, color, alpha=1.0):
        """Filled rounded rectangle (x, y = top-left)."""
        x0 = max(0, int(x - 2))
        x1 = min(self.w - 1, int(x + w + 2))
        y0 = max(0, int(y - 2))
        y1 = min(self.h - 1, int(y + h + 2))
        cr, cg, cb = color
        cx, cy = x + w / 2.0, y + h / 2.0
        hx, hy = w / 2.0 - r, h / 2.0 - r
        for yy in range(y0, y1 + 1):
            for xx in range(x0, x1 + 1):
                qx = abs(xx - cx) - hx
                qy = abs(yy - cy) - hy
                ox = max(qx, 0.0)
                oy = max(qy, 0.0)
                d = math.sqrt(ox * ox + oy * oy) + min(max(qx, qy), 0.0) - r
                a = clamp(0.5 - d, 0.0, 1.0) * alpha
                if a > 0.0:
                    self.blend(xx, yy, cr, cg, cb, a)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=1.0):
        """Thick line segment with round caps."""
        x0 = max(0, int(min(x1, x2) - r - 2))
        x1b = min(self.w - 1, int(max(x1, x2) + r + 2))
        y0 = max(0, int(min(y1, y2) - r - 2))
        y1b = min(self.h - 1, int(max(y1, y2) + r + 2))
        cr, cg, cb = color
        dx, dy = x2 - x1, y2 - y1
        seg2 = dx * dx + dy * dy
        for yy in range(y0, y1b + 1):
            for xx in range(x0, x1b + 1):
                t = 0.0 if seg2 == 0 else clamp(
                    ((xx - x1) * dx + (yy - y1) * dy) / seg2, 0.0, 1.0)
                px, py = x1 + t * dx, y1 + t * dy
                ddx, ddy = xx - px, yy - py
                d = math.sqrt(ddx * ddx + ddy * ddy) - r
                a = clamp(0.5 - d, 0.0, 1.0) * alpha
                if a > 0.0:
                    self.blend(xx, yy, cr, cg, cb, a)

    def arc(self, cx, cy, r, a0, a1, thick, color, alpha=1.0, steps=48):
        """Arc drawn as a chain of small capsules (a smile)."""
        prev = None
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(t), cy + r * math.sin(t))
            if prev is not None:
                self.capsule(prev[0], prev[1], p[0], p[1], thick, color, alpha)
            prev = p

    def polygon(self, points, color, alpha=1.0):
        """Filled polygon with 2x2 supersampled edges (crisp star/hearts)."""
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        x0 = max(0, int(min(xs) - 2))
        x1 = min(self.w - 1, int(max(xs) + 2))
        y0 = max(0, int(min(ys) - 2))
        y1 = min(self.h - 1, int(max(ys) + 2))
        cr, cg, cb = color
        n = len(points)

        def inside(px, py):
            # even-odd ray casting
            c = False
            j = n - 1
            for i in range(n):
                xi, yi = points[i]
                xj, yj = points[j]
                if (yi > py) != (yj > py):
                    xint = (xj - xi) * (py - yi) / (yj - yi) + xi
                    if px < xint:
                        c = not c
                j = i
            return c

        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                hits = 0
                for oy in (0.25, 0.75):
                    for ox in (0.25, 0.75):
                        if inside(x + ox, y + oy):
                            hits += 1
                a = (hits / 4.0) * alpha
                if a > 0.0:
                    self.blend(x, y, cr, cg, cb, a)

    def star(self, cx, cy, r_out, r_in, color, alpha=1.0, points=5, rot=-math.pi / 2):
        """5-pointed star polygon."""
        pts = []
        for i in range(points * 2):
            r = r_out if i % 2 == 0 else r_in
            a = rot + i * math.pi / points
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polygon(pts, color, alpha)

    def heart(self, cx, cy, s, color, alpha=1.0):
        """Small heart of overall size ~s, centred at (cx, cy)."""
        r = s * 0.32
        self.circle(cx - r * 0.85, cy - r * 0.35, r, color, alpha)
        self.circle(cx + r * 0.85, cy - r * 0.35, r, color, alpha)
        self.polygon([
            (cx - r * 1.75, cy - r * 0.1),
            (cx + r * 1.75, cy - r * 0.1),
            (cx, cy + r * 1.9),
        ], color, alpha)


# ---------------------------------------------------------------- palette ---
CREAM = (255, 243, 224)
PEACH = (255, 214, 170)
GLOW = (255, 224, 178)
INK = (46, 58, 69)          # soft dark outline / eyes
BODY = (95, 184, 166)       # mint-teal robot
BODY_DARK = (74, 158, 141)
BELLY = (255, 248, 236)     # cream belly panel
CORAL = (255, 138, 122)     # cheeks / accents
SUNNY = (255, 201, 77)      # antenna star
CUP = (224, 120, 86)        # terracotta cup
CUP_DARK = (198, 96, 64)
COFFEE = (107, 66, 38)
STEAM = (255, 255, 255)
SHADOW = (176, 120, 74)


# ---------------------------------------------------------------- drawing ---
def draw(cv):
    # -- background: warm vertical gradient + soft radial glow --------------
    for y in range(H):
        t = y / (H - 1)
        r = int(CREAM[0] + (PEACH[0] - CREAM[0]) * t)
        g = int(CREAM[1] + (PEACH[1] - CREAM[1]) * t)
        b = int(CREAM[2] + (PEACH[2] - CREAM[2]) * t)
        row = y * W * 3
        for x in range(W):
            i = row + x * 3
            cv.px[i] = r
            cv.px[i + 1] = g
            cv.px[i + 2] = b
    # radial glow behind the robot
    gx, gy, gr = 512, 470, 430
    for y in range(max(0, gy - gr), min(H, gy + gr)):
        for x in range(max(0, gx - gr), min(W, gx + gr)):
            d = math.sqrt((x - gx) ** 2 + (y - gy) ** 2) / gr
            if d < 1.0:
                a = (1.0 - d) * 0.45
                cv.blend(x, y, GLOW[0], GLOW[1], GLOW[2], a)

    # -- soft background bokeh dots (cozy, out of focus) --------------------
    for (bx, by, br, ba) in [
        (150, 180, 26, 0.35), (880, 150, 20, 0.30), (905, 830, 30, 0.28),
        (120, 780, 22, 0.30), (820, 300, 14, 0.35), (200, 420, 12, 0.30),
    ]:
        cv.circle(bx, by, br, (255, 255, 255), ba)

    # -- little sparkles -----------------------------------------------------
    for (sx, sy, s) in [(240, 300, 14), (800, 240, 11), (860, 620, 13),
                        (170, 560, 10), (740, 880, 12)]:
        cv.capsule(sx - s, sy, sx + s, sy, 3, SUNNY, 0.9)
        cv.capsule(sx, sy - s, sx, sy + s, 3, SUNNY, 0.9)

    # -- ground shadow -------------------------------------------------------
    cv.ellipse(512, 872, 250, 46, SHADOW, 0.35)

    # -- robot: feet ---------------------------------------------------------
    cv.rrect(398, 800, 92, 58, 26, BODY_DARK)
    cv.rrect(534, 800, 92, 58, 26, BODY_DARK)
    cv.rrect(398, 800, 92, 58, 26, BODY)
    cv.rrect(534, 800, 92, 58, 26, BODY)

    # -- robot: body ---------------------------------------------------------
    cv.rrect(372, 560, 280, 260, 70, INK)          # outline
    cv.rrect(380, 568, 264, 244, 62, BODY)         # body
    # belly panel
    cv.rrect(442, 620, 140, 150, 46, INK)
    cv.rrect(448, 626, 128, 138, 40, BELLY)
    # belly buttons: tiny heart + dots
    cv.circle(512, 668, 12, CORAL)
    cv.circle(512, 700, 7, SUNNY)
    cv.circle(512, 730, 7, BODY_DARK)

    # -- left arm: waving hello ---------------------------------------------
    cv.capsule(388, 640, 300, 560, 26, INK)
    cv.capsule(388, 640, 300, 560, 20, BODY)
    cv.circle(296, 552, 34, INK)
    cv.circle(296, 552, 28, BODY)
    # waving fingers
    for dx in (-16, 0, 16):
        cv.capsule(296 + dx, 528, 296 + dx, 500, 8, INK)
        cv.capsule(296 + dx, 528, 296 + dx, 500, 5, BODY)

    # -- robot: neck + head --------------------------------------------------
    cv.rrect(482, 520, 60, 46, 14, BODY_DARK)
    cv.rrect(330, 250, 364, 300, 96, INK)          # head outline
    cv.rrect(338, 258, 348, 284, 88, BODY)         # head
    # head side bolts (ears)
    cv.circle(330, 400, 26, INK)
    cv.circle(330, 400, 19, SUNNY)
    cv.circle(694, 400, 26, INK)
    cv.circle(694, 400, 19, SUNNY)

    # -- antenna with a glowing star -----------------------------------------
    cv.capsule(512, 258, 512, 178, 10, INK)
    cv.capsule(512, 258, 512, 178, 6, BODY_DARK)
    cv.star(512, 164, 40, 17, INK)
    cv.star(512, 164, 32, 13, SUNNY)

    # -- face: big happy eyes -------------------------------------------------
    for ex in (428, 596):
        cv.ellipse(ex, 386, 34, 44, INK)
        cv.ellipse(ex, 386, 30, 40, (255, 255, 255))
        cv.circle(ex, 390, 20, INK)
        cv.circle(ex - 7, 378, 7, (255, 255, 255))
    # happy closed-eye lashes (little arcs above the eyes)
    cv.arc(428, 372, 46, math.pi * 1.15, math.pi * 1.85, 5, INK)
    cv.arc(596, 372, 46, math.pi * 1.15, math.pi * 1.85, 5, INK)
    # blush cheeks
    cv.ellipse(392, 462, 30, 16, CORAL, 0.85)
    cv.ellipse(632, 462, 30, 16, CORAL, 0.85)
    # big open smile
    cv.arc(512, 428, 52, math.pi * 0.15, math.pi * 0.85, 9, INK)
    # tongue hint inside the smile
    cv.ellipse(512, 486, 20, 10, CORAL, 0.9)

    # -- right arm holding the coffee cup ------------------------------------
    cv.capsule(636, 640, 716, 700, 26, INK)
    cv.capsule(636, 640, 716, 700, 20, BODY)

    # -- coffee cup (held up beside the face) --------------------------------
    # cup body
    cv.rrect(700, 600, 150, 130, 26, INK)
    cv.rrect(708, 608, 134, 114, 20, CUP)
    # cream band + little heart on the cup
    cv.rrect(708, 650, 134, 34, 12, BELLY)
    cv.heart(772, 664, 26, CORAL)
    # handle
    cv.capsule(852, 628, 892, 640, 14, INK)
    cv.capsule(852, 628, 892, 640, 9, CUP)
    cv.capsule(892, 640, 878, 690, 14, INK)
    cv.capsule(892, 640, 878, 690, 9, CUP)
    cv.capsule(878, 690, 850, 700, 14, INK)
    cv.capsule(878, 690, 850, 700, 9, CUP)
    # coffee surface
    cv.ellipse(775, 612, 58, 12, COFFEE)
    # robot hand gripping the cup
    cv.circle(716, 700, 30, INK)
    cv.circle(716, 700, 24, BODY)

    # -- steam curls rising from the cup --------------------------------------
    for (sx, phase) in [(745, 0.0), (775, 1.4), (805, 2.8)]:
        prev = None
        for i in range(26):
            t = i / 25.0
            px = sx + 16 * math.sin(t * 5.0 + phase)
            py = 596 - t * 105
            if prev is not None:
                cv.capsule(prev[0], prev[1], px, py, 7, STEAM, 0.75 * (1 - t * 0.45))
            prev = (px, py)

    # -- tiny hearts floating near the cup ------------------------------------
    for (hx, hy, s) in [(884, 522, 26), (908, 468, 20)]:
        cv.heart(hx, hy, s, CORAL, 0.9)


# ------------------------------------------------------------------- png ----
def png_chunk(kind, data):
    chunk = struct.pack(">I", len(data)) + kind + data
    chunk += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return chunk


def write_png(cv, path):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)  # filter: none
        raw += cv.px[y * cv.w * 3:(y + 1) * cv.w * 3]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += png_chunk(b"IHDR", ihdr)
    png += png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += png_chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cv = Canvas(W, H)
    draw(cv)
    size = write_png(cv, OUT)
    print(f"wrote {OUT} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
