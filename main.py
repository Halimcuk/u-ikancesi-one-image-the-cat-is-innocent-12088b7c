#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

A flat vector-style illustration drawn entirely in code (pure Python,
no third-party packages): a prim orange tabby sits with serene closed
eyes and cobalt-blue front paws, while a trail of blue pawprints arcs
across the white floor from a tipped paint can straight to those paws.
Rendered supersampled, then box-downsampled to a 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

W = 1024
SS = 3                      # supersample factor
SW = W * SS

# Palette
CREAM = (250, 238, 214)
CREAM_D = (243, 224, 188)
FLOOR = (252, 250, 246)
FLOOR_LINE = (232, 226, 214)
SKIRT = (238, 228, 206)
SHADOW = (196, 188, 172)
COBALT = (24, 78, 196)
COBALT_D = (16, 56, 150)
COBALT_L = (96, 150, 240)
ORANGE = (244, 158, 62)
ORANGE_D = (214, 116, 34)
ORANGE_L = (252, 196, 116)
CREAM_FUR = (255, 246, 230)
PINK = (244, 150, 160)
PINK_D = (232, 110, 128)
INK = (74, 48, 36)
GREY = (150, 140, 128)
STEEL = (198, 206, 214)
STEEL_D = (140, 152, 164)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def _blend(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(color)
            elif alpha > 0.0:
                a = alpha
                b = 1.0 - a
                self.px[i] = int(color[0] * a + self.px[i] * b)
                self.px[i + 1] = int(color[1] * a + self.px[i + 1] * b)
                self.px[i + 2] = int(color[2] * a + self.px[i + 2] * b)

    def fill_all(self, color):
        row = bytes(color) * self.w
        for y in range(self.h):
            self.px[y * self.w * 3:(y + 1) * self.w * 3] = row

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        x0, y0 = max(0, int(x0 * SS)), max(0, int(y0 * SS))
        x1, y1 = min(self.w, int(x1 * SS)), min(self.h, int(y1 * SS))
        if alpha >= 1.0:
            row = bytes(color) * (x1 - x0)
            for y in range(y0, y1):
                i = (y * self.w + x0) * 3
                self.px[i:i + len(row)] = row
        else:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    self._blend(x, y, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        r = max(rx, ry)
        x0, x1 = int(cx - r - 1), int(cx + r + 1)
        y0, y1 = int(cy - r - 1), int(cy + r + 1)
        cosr, sinr = math.cos(-rot), math.sin(-rot)
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            dy = y - cy
            # x span for unrotated case is fast; rotated falls back per-pixel
            if rot == 0.0:
                t = 1.0 - (dy * dy) / (ry * ry)
                if t < 0:
                    continue
                dx = rx * math.sqrt(t)
                xa, xb = int(cx - dx), int(cx + dx)
                if alpha >= 1.0:
                    xa, xb = max(0, xa), min(self.w - 1, xb)
                    i = (y * self.w + xa) * 3
                    n = (xb - xa + 1) * 3
                    self.px[i:i + n] = bytes(color) * (xb - xa + 1)
                else:
                    for x in range(xa, xb + 1):
                        self._blend(x, y, color, alpha)
            else:
                for x in range(max(0, x0), min(self.w, x1 + 1)):
                    dx = x - cx
                    u = dx * cosr - dy * sinr
                    v = dx * sinr + dy * cosr
                    if (u * u) / (rx * rx) + (v * v) / (ry * ry) <= 1.0:
                        self._blend(x, y, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(self.h - 1, int(max(ys)))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    nodes.append(x1 + (yc - y1p) / (y2p - y1p) * (x2 - x1))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                xa, xb = int(nodes[k]), int(nodes[k + 1])
                if alpha >= 1.0:
                    xa, xb = max(0, xa), min(self.w - 1, xb)
                    if xb >= xa:
                        i = (y * self.w + xa) * 3
                        self.px[i:i + (xb - xa + 1) * 3] = \
                            bytes(color) * (xb - xa + 1)
                else:
                    for x in range(xa, xb + 1):
                        self._blend(x, y, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def thick_line(self, pts, width, color, alpha=1.0):
        """Stroke a polyline by stamping circles along it."""
        r = width / 2.0
        step = max(1.0, r * 0.45)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / step))
            for s in range(steps + 1):
                t = s / steps
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                            r, color, alpha)

    def downsample(self):
        out = bytearray(W * W * 3)
        area = SS * SS
        sw3 = self.w * 3
        for y in range(W):
            for x in range(W):
                r = g = b = 0
                base = (y * SS) * sw3 + x * SS * 3
                for dy in range(SS):
                    i = base + dy * sw3
                    for dx in range(SS):
                        j = i + dx * 3
                        r += self.px[j]
                        g += self.px[j + 1]
                        b += self.px[j + 2]
                o = (y * W + x) * 3
                out[o] = r // area
                out[o + 1] = g // area
                out[o + 2] = b // area
        return out


def bez(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + \
            3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + \
            3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def blob(cx, cy, rx, ry, wobbles):
    """Organic closed blob from radial wobble factors."""
    pts = []
    n = len(wobbles)
    for i in range(72):
        a = i / 72 * 2 * math.pi
        t = i / 72 * n
        k = int(t) % n
        frac = t - int(t)
        smooth = 0.5 - 0.5 * math.cos(frac * math.pi)
        f = wobbles[k] * (1 - smooth) + wobbles[(k + 1) % n] * smooth
        pts.append((cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)))
    return pts


def pawprint(cv, cx, cy, size, rot, color=COBALT):
    """One pawprint: main pad + four toe beans, rotated by rot radians."""
    cosr, sinr = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return (cx + dx * cosr - dy * sinr, cy + dx * sinr + dy * cosr)

    # main pad (wider than tall, below toes in local space: toes point -y)
    px_, py_ = place(0, size * 0.28)
    cv.ellipse(px_, py_, size * 0.62, size * 0.48, color, rot=rot)
    toes = [(-0.66, -0.34, 0.30), (-0.24, -0.58, 0.34),
            (0.24, -0.58, 0.34), (0.66, -0.34, 0.30)]
    for dx, dy, tr in toes:
        tx, ty = place(dx * size, dy * size)
        cv.ellipse(tx, ty, tr * size, tr * size * 1.25, color, rot=rot)
    # glossy highlight on the pad
    hx, hy = place(-size * 0.22, size * 0.12)
    cv.ellipse(hx, hy, size * 0.16, size * 0.09, COBALT_L, alpha=0.85,
               rot=rot)


def draw_scene(cv):
    # ---- room: cream wall, white floor, skirting board ----
    cv.fill_all(FLOOR)
    cv.rect(0, 0, W, 330, CREAM)
    cv.rect(0, 306, W, 336, SKIRT)
    cv.rect(0, 330, W, 338, CREAM_D)

    # ---- soft shadows ----
    cv.ellipse(215, 688, 185, 40, SHADOW, alpha=0.55)
    cv.ellipse(712, 902, 250, 46, SHADOW, alpha=0.55)

    # ---- paint puddle spilling from the can ----
    puddle = blob(330, 668, 150, 46,
                  [1.0, 0.94, 1.06, 0.9, 1.02, 0.96, 1.08, 0.92])
    cv.polygon(puddle, COBALT)
    cv.polygon(blob(300, 656, 92, 24,
                    [1.0, 0.95, 1.05, 0.92, 1.0, 0.97]), COBALT_L,
               alpha=0.55)
    # drips
    cv.ellipse(468, 690, 26, 13, COBALT)
    cv.ellipse(196, 706, 20, 10, COBALT)

    # ---- tipped paint can (left, mouth facing right) ----
    # body: horizontal cylinder
    body = [(92, 512), (238, 512), (238, 668), (92, 668)]
    cv.polygon(body, STEEL)
    # rounded left end
    cv.ellipse(96, 590, 27, 78, STEEL_D)
    cv.ellipse(96, 590, 17, 62, STEEL)
    # label band with cobalt stripe
    cv.rect(128, 512, 206, 668, WHITE)
    cv.rect(128, 544, 206, 636, COBALT)
    cv.rect(128, 544, 206, 562, COBALT_L)
    # top highlight + bottom shade on the cylinder
    cv.rect(112, 512, 238, 536, WHITE, alpha=0.45)
    cv.rect(112, 644, 238, 668, STEEL_D, alpha=0.5)
    # open mouth: rim ellipse, paint inside
    cv.ellipse(240, 590, 40, 80, STEEL_D)
    cv.ellipse(240, 590, 31, 69, COBALT_D)
    cv.ellipse(242, 600, 24, 56, COBALT)
    cv.ellipse(234, 562, 10, 26, COBALT_L, alpha=0.8)
    # paint dribbling over the lower lip into the puddle
    drip = bez((252, 640), (286, 656), (300, 664), (330, 670), 24)
    cv.thick_line(drip, 26, COBALT)
    cv.circle(258, 648, 15, COBALT)
    # lid leaning beside the can
    cv.ellipse(120, 716, 58, 20, STEEL_D)
    cv.ellipse(120, 712, 58, 20, STEEL)
    cv.ellipse(120, 712, 40, 13, COBALT, alpha=0.85)

    # ---- pawprint trail: puddle -> cat, arcing across the floor ----
    trail = [
        (468, 724, 36, 1.20),
        (402, 806, 37, 1.55),
        (492, 856, 38, 1.25),
        (420, 928, 38, 1.60),
        (540, 952, 38, 1.30),
    ]
    for cx, cy, size, rot in trail:
        pawprint(cv, cx, cy, size, rot)

    # ---- the cat (right of centre, sitting prim and blameless) ----
    cx = 712
    # tail curled neatly around the feet, in front of the body base
    tail = bez((862, 856), (920, 900), (880, 946), (770, 950), 30) + \
        bez((770, 950), (660, 952), (566, 936), (548, 896), 30)
    # body: pear silhouette
    body_pts = (bez((cx, 470), (560, 500), (528, 640), (540, 780), 36) +
                bez((540, 780), (548, 884), (616, 918), (cx, 918), 30) +
                bez((cx, 918), (808, 918), (876, 884), (884, 780), 30) +
                bez((884, 780), (896, 640), (864, 500), (cx, 470), 36))
    cv.polygon(body_pts, ORANGE)
    # haunches
    cv.ellipse(584, 812, 74, 104, ORANGE, rot=0.25)
    cv.ellipse(840, 812, 74, 104, ORANGE, rot=-0.25)
    # side stripes on haunches
    for sx, srot in ((556, 0.5), (868, -0.5)):
        for k in range(3):
            cv.ellipse(sx, 748 + k * 52, 34, 11, ORANGE_D, rot=srot)
    # white chest bib
    chest = (bez((cx, 540), (648, 580), (640, 700), (652, 812), 30) +
             bez((652, 812), (662, 880), (762, 880), (772, 812), 30) +
             bez((772, 812), (784, 700), (776, 580), (cx, 540), 30))
    cv.polygon(chest, CREAM_FUR)

    # front legs planted neatly together, dipped blue to the wrist
    for lx in (cx - 42, cx + 42):
        cv.thick_line([(lx, 700), (lx, 884)], 64, ORANGE_D)
        cv.thick_line([(lx, 700), (lx, 884)], 54, ORANGE)
        cv.thick_line([(lx, 806), (lx, 884)], 62, COBALT_D)
        cv.thick_line([(lx, 806), (lx, 884)], 54, COBALT)
        cv.ellipse(lx, 896, 34, 24, COBALT)          # blue paw
        cv.ellipse(lx - 10, 888, 12, 6, COBALT_L, alpha=0.8)
        # toe lines on the blue paw
        for tx in (-12, 12):
            cv.thick_line([(lx + tx, 884), (lx + tx, 904)], 5, COBALT_D)

    # tail over the feet with tabby rings + pale tip
    cv.thick_line(tail, 52, ORANGE)
    for i in range(8, len(tail) - 8, 12):
        cv.thick_line(tail[i:i + 4], 50, ORANGE_D)
    tx, ty = tail[-1]
    cv.circle(tx, ty, 26, CREAM_FUR)
    # last pawprints land right at the blue paws, over the tail wrap
    pawprint(cv, 622, 968, 34, 1.35)

    # ears (behind head)
    for ex, flip in ((cx - 118, -1), (cx + 118, 1)):
        ear = [(ex - 62 * flip, 268), (ex + 18 * flip, 128),
               (ex + 74 * flip, 244)]
        cv.polygon(ear, ORANGE)
        inner = [(ex - 34 * flip, 252), (ex + 14 * flip, 164),
                 (ex + 48 * flip, 238)]
        cv.polygon(inner, PINK)

    # head: big and round, chin up
    cv.ellipse(cx, 372, 168, 150, ORANGE)
    cv.ellipse(cx - 108, 442, 66, 56, ORANGE)   # cheeks
    cv.ellipse(cx + 108, 442, 66, 56, ORANGE)
    # forehead tabby stripes
    for dx, ln in ((-64, 44), (-22, 56), (22, 56), (64, 44)):
        cv.thick_line([(cx + dx, 238), (cx + dx * 0.92, 238 + ln)],
                      15, ORANGE_D)
    # cheek stripes
    for sx, flip in ((cx - 158, -1), (cx + 158, 1)):
        for k in range(2):
            cv.ellipse(sx, 420 + k * 40, 30, 9, ORANGE_D,
                       rot=0.35 * flip)
    # white muzzle
    cv.ellipse(cx, 462, 88, 62, CREAM_FUR)
    cv.ellipse(cx - 44, 448, 46, 40, CREAM_FUR)
    cv.ellipse(cx + 44, 448, 46, 40, CREAM_FUR)
    # blush
    cv.ellipse(cx - 112, 452, 30, 16, PINK, alpha=0.55)
    cv.ellipse(cx + 112, 452, 30, 16, PINK, alpha=0.55)

    # serene closed eyes: gentle downward arcs, lashes
    for ex in (cx - 74, cx + 74):
        arc = bez((ex - 34, 386), (ex - 12, 406), (ex + 12, 406),
                  (ex + 34, 386), 24)
        cv.thick_line(arc, 11, INK)
        cv.thick_line([(ex - 34, 386), (ex - 44, 376)], 8, INK)
    # brows raised in innocence
    for ex in (cx - 74, cx + 74):
        brow = bez((ex - 30, 336), (ex - 8, 324), (ex + 14, 324),
                   (ex + 32, 334), 20)
        cv.thick_line(brow, 9, ORANGE_D)

    # pink nose with the incriminating blue dot on its tip
    nose = [(cx - 20, 436), (cx + 20, 436), (cx, 460)]
    cv.polygon(nose, PINK_D)
    cv.circle(cx + 9, 442, 13, COBALT)
    cv.circle(cx + 5, 438, 4, COBALT_L)
    # tiny smug mouth (omega shape)
    mouth_l = bez((cx, 466), (cx - 16, 482), (cx - 34, 480),
                  (cx - 40, 466), 20)
    mouth_r = bez((cx, 466), (cx + 16, 482), (cx + 34, 480),
                  (cx + 40, 466), 20)
    cv.thick_line(mouth_l, 7, INK)
    cv.thick_line(mouth_r, 7, INK)
    # whiskers
    for flip in (-1, 1):
        for k, dy in enumerate((-14, 4, 22)):
            start = (cx + flip * 62, 448 + dy)
            end = (cx + flip * (156 + (k == 1) * 18), 436 + dy * 1.7)
            mid = (cx + flip * 118, 440 + dy * 1.35)
            cv.thick_line(bez(start, mid, mid, end, 20), 5, GREY,
                          alpha=0.8)


def write_png(path, pixels):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if not os.path.isdir(out_dir):
        out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "output")
        os.makedirs(out_dir, exist_ok=True)
    cv = Canvas(SW, SW)
    draw_scene(cv)
    write_png(os.path.join(out_dir, "entry.png"), cv.downsample())


if __name__ == "__main__":
    main()
