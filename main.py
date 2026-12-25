#!/usr/bin/env python3
"""Moonlight Noodles - a shopfront shaped like a steaming bowl of noodles.

Pure-stdlib deterministic rasteriser (2x supersampling, own PNG encoder,
own stroke font) so the entry runs anywhere with only Python 3.
Writes entry.png (600x800) to $MAKEFUN_OUTPUT_DIR or /output.
"""
import math
import os
import struct
import zlib

W, H, SS = 600, 800, 2
CW, CH = W * SS, H * SS


def C(hexs, a=255):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16), a)


# palette
NAVY = C("#14264d"); TEALSKY = C("#1d5f6e"); CREAM = C("#fff3d6")
NOODLE = C("#ffd98a"); NOODLE_D = C("#f2b95c"); SOUP = C("#e8873a")
RED = C("#c62f3b"); RED_D = C("#8e1f2c"); RED_L = C("#e04a52")
GOLD = C("#ffc94d"); TEAL = C("#12808a"); TEAL_D = C("#0b5560")
WOOD = C("#7a4a26"); WOOD_D = C("#5a351b"); INK = C("#241a2e")
WHITE = C("#ffffff"); PAVE = C("#4a4460"); PAVE_D = C("#38334c")
GREEN = C("#3fae6a"); GREEN_D = C("#2a7d4c"); PINK = C("#ff8fab")
ORANGE = C("#ff9f43"); GLOW = C("#ffe9a8")


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def blend(self, x, y, col):
        if 0 <= x < CW and 0 <= y < CH:
            a = col[3] / 255.0
            i = (y * CW + x) * 3
            if a >= 1.0:
                self.px[i:i + 3] = bytes(col[:3])
            elif a > 0:
                self.px[i] = int(self.px[i] * (1 - a) + col[0] * a)
                self.px[i + 1] = int(self.px[i + 1] * (1 - a) + col[1] * a)
                self.px[i + 2] = int(self.px[i + 2] * (1 - a) + col[2] * a)

    def gradient(self, y0, y1, top, bot):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = bytes(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            row = col * CW
            self.px[yy * CW * 3:(yy + 1) * CW * 3] = row

    def rect(self, x0, y0, x1, y1, col):
        for yy in range(max(0, int(y0 * SS)), min(CH, int(y1 * SS))):
            for xx in range(max(0, int(x0 * SS)), min(CW, int(x1 * SS))):
                self.blend(xx, yy, col)

    def ellipse(self, cx, cy, rx, ry, col):
        x0, x1 = int((cx - rx) * SS), int((cx + rx) * SS)
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(max(0, y0), min(CH, y1)):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            half = rx * math.sqrt(1 - dy * dy)
            for xx in range(max(0, int((cx - half) * SS)), min(CW, int((cx + half) * SS))):
                self.blend(xx, yy, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def ring(self, cx, cy, rx, ry, width, col, a0=0.0, a1=360.0):
        steps = max(24, int(abs(a1 - a0) * 1.2))
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            self.circle(cx + rx * math.cos(t), cy + ry * math.sin(t), width / 2, col)

    def polygon(self, pts, col):
        ys = [p[1] for p in pts]
        for yy in range(max(0, int(min(ys) * SS)), min(CH, int(max(ys) * SS))):
            y = yy / SS
            nodes = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    nodes.append(x_a + (y - y_a) / (y_b - y_a) * (x_b - x_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for xx in range(max(0, int(nodes[i] * SS)), min(CW, int(nodes[i + 1] * SS))):
                    self.blend(xx, yy, col)

    def rrect(self, x0, y0, x1, y1, r, col):
        self.rect(x0 + r, y0, x1 - r, y1, col)
        self.rect(x0, y0 + r, x1, y1 - r, col)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, col)

    def line(self, x0, y0, x1, y1, width, col):
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(length * SS))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col)

    def polyline(self, pts, width, col):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], width, col)

    def curve(self, pts, width, col):
        # Catmull-Rom through pts
        p = [pts[0]] + list(pts) + [pts[-1]]
        out = []
        for i in range(len(p) - 3):
            for j in range(16):
                t = j / 16
                out.append(tuple(
                    0.5 * ((2 * p[i + 1][k]) + (-p[i][k] + p[i + 2][k]) * t +
                           (2 * p[i][k] - 5 * p[i + 1][k] + 4 * p[i + 2][k] - p[i + 3][k]) * t * t +
                           (-p[i][k] + 3 * p[i + 1][k] - 3 * p[i + 2][k] + p[i + 3][k]) * t ** 3)
                    for k in range(2)))
        out.append(pts[-1])
        self.polyline(out, width, col)

    def downsample(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                for k in range(3):
                    s = 0
                    for dy in range(SS):
                        base = ((y * SS + dy) * CW + x * SS) * 3 + k
                        for dx in range(SS):
                            s += self.px[base + dx * 3]
                    out[(y * W + x) * 3 + k] = s // (SS * SS)
        return bytes(out)


# ---- stroke font: glyphs as polylines in a 0..0.72 x 0..1 box (y down) ----
def _arc(cx, cy, rx, ry, a0, a1, n=10):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


GLYPHS = {
    "A": [[(0, 1), (0.36, 0), (0.72, 1)], [(0.17, 0.66), (0.55, 0.66)]],
    "B": [[(0.05, 0), (0.05, 1)], [(0.05, 0), (0.42, 0)] + _arc(0.42, 0.25, 0.2, 0.25, -90, 90) + [(0.05, 0.5)],
          [(0.05, 0.5), (0.46, 0.5)] + _arc(0.46, 0.75, 0.22, 0.25, -90, 90) + [(0.05, 1)]],
    "C": [_arc(0.38, 0.5, 0.34, 0.5, -55, -305)],
    "D": [[(0.05, 0), (0.05, 1)], [(0.05, 0), (0.34, 0)] + _arc(0.34, 0.5, 0.34, 0.5, -90, 90) + [(0.05, 1)]],
    "E": [[(0.66, 0), (0.05, 0), (0.05, 1), (0.66, 1)], [(0.05, 0.5), (0.55, 0.5)]],
    "F": [[(0.66, 0), (0.05, 0), (0.05, 1)], [(0.05, 0.5), (0.55, 0.5)]],
    "G": [_arc(0.38, 0.5, 0.34, 0.5, -55, -330), [(0.72, 0.62), (0.72, 1), (0.45, 1)], [(0.45, 0.62), (0.72, 0.62)]],
    "H": [[(0.05, 0), (0.05, 1)], [(0.67, 0), (0.67, 1)], [(0.05, 0.5), (0.67, 0.5)]],
    "I": [[(0.36, 0), (0.36, 1)], [(0.12, 0), (0.6, 0)], [(0.12, 1), (0.6, 1)]],
    "J": [[(0.62, 0), (0.62, 0.72)] + _arc(0.34, 0.72, 0.28, 0.28, 0, 160)],
    "K": [[(0.05, 0), (0.05, 1)], [(0.68, 0), (0.08, 0.52)], [(0.24, 0.38), (0.68, 1)]],
    "L": [[(0.05, 0), (0.05, 1), (0.66, 1)]],
    "M": [[(0, 1), (0, 0), (0.36, 0.55), (0.72, 0), (0.72, 1)]],
    "N": [[(0.05, 1), (0.05, 0), (0.67, 1), (0.67, 0)]],
    "O": [_arc(0.36, 0.5, 0.36, 0.5, 0, 360, 20)],
    "P": [[(0.05, 1), (0.05, 0), (0.42, 0)] + _arc(0.42, 0.26, 0.24, 0.26, -90, 90) + [(0.05, 0.52)]],
    "Q": [_arc(0.36, 0.48, 0.36, 0.48, 0, 360, 20), [(0.45, 0.72), (0.74, 1)]],
    "R": [[(0.05, 1), (0.05, 0), (0.42, 0)] + _arc(0.42, 0.26, 0.24, 0.26, -90, 90) + [(0.05, 0.52)],
          [(0.36, 0.52), (0.7, 1)]],
    "S": [[(0.64, 0.16), (0.42, 0.0), (0.16, 0.1), (0.1, 0.32), (0.3, 0.5), (0.56, 0.6),
           (0.64, 0.82), (0.44, 1.0), (0.16, 0.94), (0.06, 0.8)]],
    "T": [[(0.02, 0), (0.7, 0)], [(0.36, 0), (0.36, 1)]],
    "U": [[(0.05, 0), (0.05, 0.62)] + _arc(0.36, 0.62, 0.31, 0.38, 180, 0) + [(0.67, 0)]],
    "V": [[(0, 0), (0.36, 1), (0.72, 0)]],
    "W": [[(0, 0), (0.18, 1), (0.36, 0.35), (0.54, 1), (0.72, 0)]],
    "X": [[(0.02, 0), (0.7, 1)], [(0.7, 0), (0.02, 1)]],
    "Y": [[(0, 0), (0.36, 0.45), (0.72, 0)], [(0.36, 0.45), (0.36, 1)]],
    "Z": [[(0.04, 0), (0.68, 0), (0.04, 1), (0.68, 1)]],
    "0": [_arc(0.36, 0.5, 0.32, 0.5, 0, 360, 20)],
    "1": [[(0.16, 0.22), (0.42, 0), (0.42, 1)], [(0.16, 1), (0.64, 1)]],
    "2": [[(0.1, 0.2), (0.3, 0), (0.56, 0.08), (0.62, 0.32), (0.08, 1), (0.68, 1)]],
    "3": [[(0.08, 0.12), (0.4, 0)] + _arc(0.4, 0.25, 0.24, 0.25, -90, 90) + [(0.3, 0.5)],
          [(0.3, 0.5)] + _arc(0.4, 0.75, 0.26, 0.25, -90, 90) + [(0.08, 0.95)]],
    "4": [[(0.48, 1), (0.48, 0), (0.02, 0.68), (0.7, 0.68)]],
    "5": [[(0.64, 0), (0.12, 0), (0.1, 0.42), (0.42, 0.38)] + _arc(0.42, 0.68, 0.26, 0.32, -90, 140)],
    "6": [_arc(0.38, 0.68, 0.3, 0.32, 0, 360, 18), [(0.62, 0.12), (0.3, 0.3), (0.1, 0.62)]],
    "7": [[(0.04, 0), (0.68, 0), (0.3, 1)]],
    "8": [_arc(0.36, 0.26, 0.24, 0.26, 0, 360, 18), _arc(0.36, 0.74, 0.3, 0.26, 0, 360, 18)],
    "9": [_arc(0.36, 0.32, 0.3, 0.32, 0, 360, 18), [(0.64, 0.4), (0.5, 0.78), (0.18, 0.96)]],
    "&": [[(0.62, 0.86), (0.2, 0.44), (0.14, 0.2), (0.34, 0.02), (0.54, 0.14), (0.44, 0.4),
           (0.1, 0.78), (0.2, 0.98), (0.48, 0.92), (0.72, 0.66)]],
    "'": [[(0.36, 0), (0.3, 0.2)]],
    "-": [[(0.1, 0.5), (0.62, 0.5)]],
    "!": [[(0.36, 0), (0.36, 0.68)], [(0.36, 0.94), (0.36, 0.97)]],
}


def text(cv, s, cx, y, size, col, width=None, tracking=0.16):
    width = width or size * 0.16
    adv = size * (0.72 + tracking)
    total = adv * len(s) - size * tracking
    x = cx - total / 2
    for ch in s.upper():
        if ch == " ":
            x += adv
            continue
        if ch == ".":
            cv.circle(x + size * 0.36, y + size * 0.95, width * 0.62, col)
            x += adv
            continue
        for stroke in GLYPHS.get(ch, []):
            pts = [(x + px * size, y + py * size) for px, py in stroke]
            cv.polyline(pts, width, col)
        x += adv
    return total


def lantern(cv, cx, cy, r, col):
    cv.circle(cx, cy, r + 13, C("#ffca7a", 46))
    cv.ellipse(cx, cy, r, r * 0.86, col)
    for f in (-0.55, 0, 0.55):
        cv.ring(cx, cy, r * abs(f) + 2, r * 0.86, 2.2, C("#000000", 55))
    cv.rect(cx - r * 0.34, cy - r * 0.95, cx + r * 0.34, cy - r * 0.8, GOLD)
    cv.line(cx, cy + r * 0.86, cx, cy + r * 1.25, 3, GOLD)
    cv.circle(cx, cy + r * 1.32, 4, GOLD)


def bowl_icon(cv, cx, cy, s):
    cv.ellipse(cx, cy - s * 0.12, s * 0.52, s * 0.2, CREAM)
    cv.polygon([(cx - s * 0.52, cy - s * 0.12), (cx + s * 0.52, cy - s * 0.12),
                (cx + s * 0.3, cy + s * 0.34), (cx - s * 0.3, cy + s * 0.34)], RED)
    cv.ring(cx, cy - s * 0.16, s * 0.3, s * 0.13, s * 0.09, NOODLE, 180, 360)
    cv.curve([(cx - s * 0.18, cy - s * 0.3), (cx - s * 0.28, cy - s * 0.5), (cx - s * 0.14, cy - s * 0.68)],
             3.4, C("#ffffff", 190))
    cv.curve([(cx + s * 0.16, cy - s * 0.3), (cx + s * 0.06, cy - s * 0.5), (cx + s * 0.2, cy - s * 0.68)],
             3.4, C("#ffffff", 190))


def draw():
    cv = Canvas()
    # sky + stars + moon
    cv.gradient(0, 688, NAVY, TEALSKY)
    seed = 12345
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = 14 + seed % 572
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = 12 + seed % 430
        cv.circle(sx, sy, 1.6 if seed % 3 else 2.6, C("#ffffff", 150))
    cv.circle(540, 66, 30, C("#ffe9a8", 55))
    cv.circle(540, 66, 24, GLOW)
    cv.circle(530, 57, 5.5, C("#ecd28e")); cv.circle(551, 77, 4, C("#ecd28e"))

    # string lights across the top-left corner only (moon owns the right)
    cv.curve([(0, 24), (90, 54), (185, 40), (268, 60)], 2.4, C("#0d1830"))
    for i, (lx, ly) in enumerate([(42, 40), (96, 52), (150, 47), (205, 47), (252, 57)]):
        lantern(cv, lx, ly + 11, 8.5, [ORANGE, PINK, GOLD, TEAL][i % 4])

    # sign board
    cv.rrect(46, 62, 386, 198, 20, WOOD_D)
    cv.rrect(54, 70, 378, 190, 16, RED_D)
    cv.rrect(62, 78, 370, 182, 12, C("#a32433"))
    text(cv, "MOONLIGHT", 216, 92, 37, CREAM, width=6.6, tracking=0.07)
    text(cv, "NOODLES", 216, 140, 31, GOLD, width=5.6, tracking=0.30)

    # steam curls
    for sx, ph in ((150, 0), (222, 26), (452, 12)):
        cv.curve([(sx, 322), (sx - 18, 282), (sx + 16, 246), (sx - 8, 208)],
                 9, C("#ffffff", 92))
        cv.curve([(sx, 322), (sx - 18, 282), (sx + 16, 246), (sx - 8, 208)],
                 4, C("#ffffff", 130))

    # noodle dome (the roof)
    cv.ellipse(300, 386, 218, 104, NOODLE_D)
    cv.ellipse(300, 376, 210, 98, NOODLE)
    for i in range(7):
        yy = 318 + i * 19
        half = 196 - abs(i - 2.4) * 26
        pts = [(300 - half + j * (2 * half / 8), yy + (10 if j % 2 else -8)) for j in range(9)]
        cv.curve(pts, 11, NOODLE_D if i % 2 else C("#ffe3a1"))
    # toppings on the dome: egg, greens, chilli
    cv.ellipse(196, 330, 34, 24, WHITE); cv.circle(196, 330, 14, ORANGE)
    cv.ellipse(408, 322, 30, 21, WHITE); cv.circle(408, 322, 12, ORANGE)
    for gx, gy in ((262, 308), (330, 300), (150, 372), (452, 368), (300, 352)):
        cv.circle(gx, gy, 11, GREEN); cv.circle(gx, gy, 6, GREEN_D)
    for gx, gy in ((228, 356), (368, 348), (300, 318)):
        cv.ring(gx, gy, 9, 9, 5, RED_L)
    # loose strands spilling over the front of the dome
    for i, sx in enumerate((128, 168, 438, 472)):
        cv.curve([(sx, 392), (sx - 8, 424), (sx + 7, 452), (sx - 4, 476)],
                 7, NOODLE if i % 2 else C("#ffe3a1"))

    # chopsticks lifting a bundle of noodles clear of the dome
    for i, off in enumerate(range(-24, 28, 8)):
        sway = 12 if i % 2 else -9
        cv.curve([(398 + off, 238), (388 + off + sway, 292), (402 + off - sway, 338),
                  (394 + off, 384)], 6.5, C("#ffe3a1") if i % 2 else NOODLE_D)
    cv.ellipse(398, 240, 34, 17, NOODLE)
    cv.ring(398, 240, 24, 11, 6, NOODLE_D, 180, 360)
    cv.line(500, 92, 390, 248, 13, WOOD)
    cv.line(500, 92, 390, 248, 6, C("#a06a38"))
    cv.line(552, 140, 414, 252, 13, WOOD_D)
    cv.line(552, 140, 414, 252, 6, WOOD)

    # bowl rim
    cv.ellipse(300, 438, 256, 52, RED_D)
    cv.ellipse(300, 430, 256, 52, RED)
    cv.ellipse(300, 426, 232, 42, SOUP)
    cv.ellipse(300, 422, 210, 34, C("#f49a4a"))

    # bowl body (the building)
    body = [(52, 438), (548, 438), (500, 596), (440, 672), (160, 672), (100, 596)]
    cv.polygon(body, RED)
    cv.polygon([(52, 438), (170, 438), (150, 672), (160, 672), (100, 596)], RED_L)
    cv.polygon([(548, 438), (452, 438), (452, 672), (440, 672), (500, 596)], RED_D)
    # gold wave pattern + dots on the bowl
    for row, yy in enumerate((492, 640)):
        for i in range(9):
            cx = 108 + i * 48 + (24 if row else 0)
            if 238 < cx < 362 and yy > 560:
                continue
            cv.ring(cx, yy, 20, 13, 4.5, C("#ffc94d", 205), 180, 360)
    # scalloped gold trim under the rim
    for i in range(13):
        cv.circle(76 + i * 37.3, 466, 13, GOLD)
    cv.rect(52, 438, 548, 462, RED)
    cv.ellipse(300, 438, 256, 30, RED)

    # windows with glowing interiors + mini bowls
    for wx in (150, 450):
        cv.rrect(wx - 62, 500, wx + 62, 606, 26, WOOD_D)
        cv.rrect(wx - 54, 508, wx + 54, 598, 20, GLOW)
        cv.rrect(wx - 54, 508, wx + 54, 598, 20, C("#ffd98a", 120))
        cv.line(wx, 508, wx, 598, 6, WOOD_D)
        bowl_icon(cv, wx, 566, 74)
        cv.rrect(wx - 66, 600, wx + 66, 614, 6, WOOD)

    # central arched door + number plaque
    cv.rrect(238, 492, 362, 676, 30, WOOD_D)
    cv.ellipse(300, 522, 62, 44, WOOD_D)
    cv.rrect(248, 502, 352, 676, 24, TEAL)
    cv.ellipse(300, 528, 52, 38, TEAL)
    cv.rrect(262, 540, 338, 606, 14, C("#bfeef2"))
    cv.line(300, 540, 300, 606, 5, TEAL_D)
    cv.line(262, 573, 338, 573, 5, TEAL_D)
    cv.circle(338, 628, 7, GOLD)
    cv.rrect(262, 614, 300, 664, 8, TEAL_D)
    # number 88 big on a gold plaque beside/above the door glass
    cv.rrect(258, 478, 342, 530, 14, GOLD)
    cv.rrect(264, 484, 336, 524, 10, CREAM)
    text(cv, "88", 300, 488, 34, RED_D, width=6.4, tracking=0.22)
    # OPEN tag on door
    cv.rrect(304, 614, 346, 640, 6, CREAM)
    text(cv, "OPEN", 325, 620, 14, RED_D, width=2.6, tracking=0.05)

    # bowl foot
    cv.rrect(196, 668, 404, 694, 8, RED_D)
    cv.rrect(216, 692, 384, 706, 6, WOOD_D)

    # pavement
    cv.rect(0, 688, 600, 800, PAVE)
    cv.rect(0, 688, 600, 700, C("#6a6288"))
    for i in range(6):
        cv.line(i * 120, 700, i * 120 - 26, 800, 4, PAVE_D)
    cv.line(0, 744, 600, 744, 4, PAVE_D)
    cv.ellipse(300, 716, 238, 20, C("#ffca7a", 52))
    cv.ellipse(300, 712, 150, 13, C("#ffca7a", 60))

    # planters + menu board + stools on the pavement
    for px in (66, 534):
        cv.polygon([(px - 30, 716), (px + 30, 716), (px + 22, 762), (px - 22, 762)], TEAL_D)
        for gx, gy, gr in ((-18, 700, 20), (0, 686, 24), (18, 700, 20), (-8, 672, 15), (10, 674, 14)):
            cv.circle(px + gx, gy, gr, GREEN if (gx + gy) % 2 else GREEN_D)
        for gx, gy in ((-14, 692), (12, 684), (0, 706)):
            cv.circle(px + gx, gy, 6, PINK)
    cv.polygon([(452, 700), (522, 700), (532, 778), (442, 778)], WOOD_D)
    cv.polygon([(460, 708), (514, 708), (522, 770), (452, 770)], C("#2e4a4a"))
    text(cv, "HOT", 487, 714, 20, CREAM, width=3.6, tracking=0.14)
    text(cv, "SOUP", 487, 740, 20, GOLD, width=3.6, tracking=0.10)
    for sx in (118, 168):
        cv.ellipse(sx, 724, 24, 8, RED_L)
        cv.line(sx - 14, 728, sx - 18, 760, 6, WOOD_D)
        cv.line(sx + 14, 728, sx + 18, 760, 6, WOOD_D)

    # hanging lanterns flanking the bowl
    cv.line(58, 452, 58, 486, 3, INK); lantern(cv, 58, 516, 26, ORANGE)
    cv.line(542, 452, 542, 486, 3, INK); lantern(cv, 542, 516, 26, PINK)

    # tagline strip at the very bottom of the pavement
    text(cv, "STEAMING BOWLS TILL LATE", 252, 770, 16, C("#e8e2ff"), width=3.0, tracking=0.08)
    return cv


def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        out_dir = "out"
        os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, draw().downsample())
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
