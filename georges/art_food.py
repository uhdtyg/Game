"""All food art, drawn in code. See CONTRACT.md for the public functions.

Every picture is drawn once at about 4x size on a transparent canvas, in units
where the box is 100x100 centred on (0, 0), then scaled down smoothly and kept
in a bounded cache. Light comes from the top left.
"""
import math
import random
from collections import OrderedDict

import pygame

from .data import DOUGHS, INGREDIENTS, RECIPES, components_for

SS = 4                      # supersampling factor
_CACHE_MAX = 320
_cache = OrderedDict()

WHITE = (255, 255, 255)
CHAR, CHAR_LO, CHAR_HI = (52, 44, 42), (28, 23, 23), (92, 82, 78)
EMBER = (214, 92, 38)
INK = (74, 42, 26)


# ==================================================================== geometry
def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ell(cx, cy, rx, ry=None, r=0, n=44):
    ry = rx if ry is None else ry
    ca, sa = math.cos(math.radians(r)), math.sin(math.radians(r))
    out = []
    for i in range(n):
        a = i * math.tau / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


def smooth(pts, closed=True, n=8):
    """Catmull-Rom curve through the points."""
    m, out = len(pts), []
    for i in range(m if closed else m - 1):
        if closed:
            p = [pts[(i + k) % m] for k in (-1, 0, 1, 2)]
        else:
            p = [pts[min(m - 1, max(0, i + k))] for k in (-1, 0, 1, 2)]
        for j in range(n):
            t = j / n
            out.append(tuple(
                0.5 * (2 * p[1][d] + (p[2][d] - p[0][d]) * t
                       + (2 * p[0][d] - 5 * p[1][d] + 4 * p[2][d] - p[3][d]) * t * t
                       + (3 * p[1][d] - p[0][d] - 3 * p[2][d] + p[3][d]) * t ** 3)
                for d in (0, 1)))
    if not closed:
        out.append(pts[-1])
    return out


def wob(cx, cy, rx, ry, amp, n, seed):
    """Lumpy ellipse."""
    rnd = random.Random(seed)
    pts = []
    for i in range(n):
        a = i * math.tau / n
        k = 1 + rnd.uniform(-amp, amp)
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return smooth(pts)


def frill(cx, cy, rx, ry, waves, amp, n=140):
    """Ruffled ellipse."""
    out = []
    for i in range(n):
        a = i * math.tau / n
        k = 1 + amp * math.sin(a * waves) + amp * 0.5 * math.sin(a * (waves * 2 + 1) + 1)
        out.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return out


def rbox(x, y, w, h, r):
    out = []
    for cx, cy, a0 in ((x + w - r, y + h - r, 0), (x + r, y + h - r, 90),
                       (x + r, y + r, 180), (x + w - r, y + r, 270)):
        for i in range(7):
            a = math.radians(a0 + i * 15)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


# ====================================================================== canvas
class Canvas:
    """Surface plus a 2x2 matrix and offset, so parts can be placed anywhere."""

    def __init__(self, surf, m, o):
        self.surf, self.m, self.o = surf, m, o
        self.k = math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))

    def at(self, x=0, y=0, s=1.0, r=0, flip=False, sy=1.0):
        a, b, c, d = self.m
        ca, sa = math.cos(math.radians(r)), math.sin(math.radians(r))
        sx = -s if flip else s
        p, q, u, v = ca * sx, -sa * s * sy, sa * sx, ca * s * sy
        return Canvas(self.surf, (a * p + b * u, a * q + b * v, c * p + d * u, c * q + d * v),
                      self.pt((x, y)))

    def pt(self, p):
        a, b, c, d = self.m
        return (self.o[0] + a * p[0] + b * p[1], self.o[1] + c * p[0] + d * p[1])

    def screen(self, dx, dy):
        """Local vector that points along (dx, dy) on screen, length in local units."""
        a, b, c, d = self.m
        det = (a * d - b * c) or 1
        k = self.k
        return ((d * dx - b * dy) * k / det, (a * dy - c * dx) * k / det)

    def _paint(self, px, pad, col, fn):
        if len(col) < 4 or col[3] >= 255:
            fn(self.surf, 0, 0, col[:3])
            return
        x0 = max(0, int(min(p[0] for p in px) - pad - 1))
        y0 = max(0, int(min(p[1] for p in px) - pad - 1))
        x1 = min(self.surf.get_width(), int(max(p[0] for p in px) + pad + 2))
        y1 = min(self.surf.get_height(), int(max(p[1] for p in px) + pad + 2))
        if x1 <= x0 or y1 <= y0:
            return
        tmp = pygame.Surface((x1 - x0, y1 - y0), pygame.SRCALPHA)
        fn(tmp, x0, y0, col)
        self.surf.blit(tmp, (x0, y0))

    def poly(self, pts, col):
        px = [self.pt(p) for p in pts]
        self._paint(px, 0, col, lambda s, ox, oy, c: pygame.draw.polygon(
            s, c, [(x - ox, y - oy) for x, y in px]))

    def ell(self, cx, cy, rx, ry, col, r=0):
        self.poly(ell(cx, cy, rx, ry, r), col)

    def line(self, pts, w, col, closed=False):
        px = [self.pt(p) for p in pts]
        if closed:
            px.append(px[0])
        h = max(0.7, w * self.k / 2)

        def fn(s, ox, oy, c):
            q = [(x - ox, y - oy) for x, y in px]
            for (x1, y1), (x2, y2) in zip(q, q[1:]):
                ln = math.hypot(x2 - x1, y2 - y1)
                if ln > 0.01:
                    nx, ny = (y1 - y2) / ln * h, (x2 - x1) / ln * h
                    pygame.draw.polygon(s, c, [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                                               (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)])
            for x, y in q:
                pygame.draw.circle(s, c, (x, y), h)
        self._paint(px, h, col, fn)

    def curve(self, pts, w, col):
        self.line(smooth(pts, False), w, col)

    def soft(self, cx, cy, rx, ry, a=70, col=(50, 26, 12), r=0, steps=9):
        """Blurry ellipse: shadow or glow."""
        rings = [[self.pt(p) for p in ell(cx, cy, rx * k, ry * k, r)]
                 for k in (1 - i / steps * 0.75 for i in range(steps))]

        def fn(s, ox, oy, c):
            for i, ring in enumerate(rings):
                t = (i + 1) / steps
                pygame.draw.polygon(s, (*col, int(a * t * t * (3 - 2 * t))),
                                    [(x - ox, y - oy) for x, y in ring])
        self._paint(rings[0], 0, (*col, 1), fn)

    def clip(self, pts, base):
        return _Clip(self, pts, base)

    def solid(self, pts, base, lo, d=4.0, edge=None, ew=2.2):
        """Filled shape with a shaded lower-right side and an optional rim line."""
        if edge:
            self.line(pts, ew, edge, True)
        with self.clip(pts, lo) as k:
            dx, dy = self.screen(-d * 0.6, -d)
            k.poly([(x + dx, y + dy) for x, y in pts], base)


class _Clip:
    """Draw inside a shape: `with canvas.clip(pts, base) as k: k.ell(...)`."""

    def __init__(self, c, pts, base):
        self.c, self.base = c, base
        self.px = [c.pt(p) for p in pts]

    def __enter__(self):
        xs, ys = [p[0] for p in self.px], [p[1] for p in self.px]
        self.x, self.y = int(min(xs)) - 1, int(min(ys)) - 1
        size = (int(max(xs)) - self.x + 3, int(max(ys)) - self.y + 3)
        self.tmp = pygame.Surface(size, pygame.SRCALPHA)
        self.tmp.fill(self.base)
        c = self.c
        return Canvas(self.tmp, c.m, (c.o[0] - self.x, c.o[1] - self.y))

    def __exit__(self, *exc):
        mask = pygame.Surface(self.tmp.get_size(), pygame.SRCALPHA)
        mask.fill((255, 255, 255, 0))
        pygame.draw.polygon(mask, WHITE, [(x - self.x, y - self.y) for x, y in self.px])
        self.tmp.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.c.surf.blit(self.tmp, (self.x, self.y))


def pick(state, raw, cooked, burnt):
    return {"raw": raw, "burnt": burnt}.get(state, cooked)


def cracks(k, seed, spread=24, n=4):
    """Ash flecks and glowing cracks for burnt food."""
    rnd = random.Random(seed)
    for _ in range(n * 3):
        x, y = rnd.uniform(-spread, spread), rnd.uniform(-spread, spread) * 0.7
        k.ell(x, y, rnd.uniform(1, 2.6), rnd.uniform(0.8, 1.6), CHAR_HI)
    for _ in range(n):
        x, y = rnd.uniform(-spread, spread) * 0.8, rnd.uniform(-spread, spread) * 0.5
        a = rnd.uniform(0, math.tau)
        pts = [(x, y)]
        for _ in range(3):
            a += rnd.uniform(-0.9, 0.9)
            x, y = x + 5 * math.cos(a), y + 4 * math.sin(a)
            pts.append((x, y))
        k.line(pts, 1.8, EMBER)


# ================================================================= ingredients
def i_fish(c, st, shadow=True):
    if shadow:
        c.soft(2, 22, 42, 9)
    c = c.at(0, 0, 1, -10)
    if st == "raw":
        edge = (52, 84, 108)
        tail = smooth([(26, -2), (38, -15), (47, -19), (42, -2), (47, 16), (38, 11), (26, 4)])
        c.solid(tail, (104, 150, 178), (74, 118, 148), 3, edge)
        for y in (-10, -3, 5):
            c.line([(33, y * 0.4), (43, y * 1.2)], 1.3, (74, 118, 148))
        c.solid(smooth([(-10, -15), (2, -27), (16, -20), (18, -8)]), (104, 150, 178), (74, 118, 148), 2, edge)
        body = smooth([(-47, 3), (-34, -13), (-12, -20), (12, -14), (32, -2), (14, 13), (-12, 19), (-35, 14)])
        c.line(body, 2.2, edge, True)
        with c.clip(body, (222, 234, 238)) as k:
            k.poly(smooth([(-60, 0), (-30, -4), (0, -2), (36, -1), (30, -40), (-50, -40)]), (112, 164, 194))
            k.poly(smooth([(-60, -8), (-30, -12), (0, -11), (34, -6), (30, -40), (-50, -40)]), (78, 128, 164))
            k.curve([(-40, 14), (-12, 16), (20, 8)], 4, (190, 206, 214))
            for x in range(-14, 26, 9):
                for y in (-6, 2):
                    k.curve([(x + (y > 0) * 4, y - 4), (x + 4 + (y > 0) * 4, y), (x + (y > 0) * 4, y + 4)],
                            1.2, (150, 188, 206))
            k.curve([(-24, -16), (-19, -2), (-25, 13)], 2, (70, 112, 142))
            k.curve([(-32, -12), (-12, -16), (10, -11)], 2.4, (176, 212, 228))
        c.solid(smooth([(-14, 5), (-2, 4), (2, 12), (-8, 12)]), (104, 150, 178), (74, 118, 148), 2)
        c.ell(-33, -3, 5, 5, WHITE)
        c.ell(-33.5, -3, 3, 3, (24, 30, 40))
        c.ell(-34.5, -4.2, 1.1, 1.1, WHITE)
        c.curve([(-46, 5), (-41, 7), (-38, 6)], 1.4, edge)
        return
    base, lo, hi = pick(st, 0, ((240, 172, 56), (204, 120, 30), (255, 212, 112)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, 0, (156, 84, 22), (18, 14, 14))
    body = smooth([(-46, 4), (-40, -11), (-25, -14), (-14, -20), (0, -17), (12, -17), (22, -8), (31, -8),
                   (42, -17), (47, -10), (43, 0), (47, 11), (39, 14), (29, 7), (18, 13), (6, 14), (-6, 19),
                   (-20, 16), (-34, 17)])
    c.line(body, 2.4, edge, True)
    with c.clip(body, lo) as k:
        dx, dy = c.screen(-2.5, -5)
        k.poly([(x + dx, y + dy) for x, y in body], base)
        rnd = random.Random(4)
        for _ in range(22):
            x, y = rnd.uniform(-42, 42), rnd.uniform(-15, 13)
            w = rnd.uniform(2, 5)
            k.ell(x, y, w, w * 0.6, mix(base, lo, 0.55))
            k.ell(x - 0.8, y - 1, w * 0.7, w * 0.4, mix(base, hi, 0.6))
        k.curve([(-38, -6), (-22, -10), (-8, -13), (8, -11)], 3.6, hi)
        k.curve([(-32, 2), (-14, -2), (6, -2)], 1.8, mix(base, hi, 0.7))
        if st == "burnt":
            cracks(k, 3, 32, 5)


def stick(c, x, y, ln, w, r, st, seed=0):
    top, side, end = pick(st, ((252, 240, 190), (226, 204, 138), (255, 248, 216)),
                          ((252, 202, 78), (222, 146, 36), (200, 116, 28)), (CHAR, CHAR_LO, CHAR_HI))
    c = c.at(x, y, 1, r)
    h = ln / 2
    body = smooth([(-w / 2, -h), (w / 2, -h + 1), (w / 2 + 0.6, 0), (w / 2, h), (-w / 2, h - 1), (-w / 2 - 0.4, 0)], n=5)
    c.line(body, 1.8, pick(st, (190, 162, 96), (164, 92, 20), (16, 12, 12)), True)
    with c.clip(body, top) as k:
        k.poly([(w * 0.12, -h - 2), (w, -h - 2), (w, h + 2), (w * 0.12, h + 2)], side)
        k.ell(0, -h, w, 3.4, end)
        k.ell(0, h, w, 2.6, end)
        k.line([(-w * 0.26, -h * 0.6), (-w * 0.26, h * 0.3)], w * 0.16,
               pick(st, WHITE, (255, 234, 150), CHAR_HI))
        if st == "burnt" and seed % 2:
            k.line([(0, -4), (2, 2), (-1, 7)], 1.6, EMBER)


def i_chips(c, st, shadow=True):
    if shadow:
        c.soft(0, 32, 42, 9)
    for i, (x, y, ln, r) in enumerate([
            (-24, -6, 60, -30), (24, -6, 60, 30), (-10, -10, 66, -11), (10, -10, 66, 12),
            (0, -12, 64, 1), (-26, 10, 48, -56), (26, 11, 48, 58), (-13, 9, 54, -24),
            (14, 10, 54, 27), (1, 11, 56, 5), (-10, 24, 50, -78), (13, 26, 48, 82)]):
        stick(c, x, y, ln, 11, r, st, i)


def i_patty(c, st, shadow=True):
    if shadow:
        c.soft(2, 24, 46, 14)
    base, lo, hi = pick(st, ((226, 96, 92), (176, 56, 60), (246, 142, 130)),
                        ((134, 76, 42), (84, 44, 24), (174, 108, 64)), (CHAR, CHAR_LO, CHAR_HI))
    side = wob(0, 9, 43, 27, 0.02, 14, 2)
    top = wob(0, -3, 43, 28, 0.025, 14, 2)
    edge = pick(st, (140, 38, 46), (54, 26, 14), (14, 10, 10))
    c.line(side, 2.6, edge, True)
    c.line(top, 2.6, edge, True)
    c.poly(side, lo)
    with c.clip(top, base) as k:
        k.soft(-14, -14, 34, 20, 150, hi)
        rnd = random.Random(8)
        for _ in range(34):
            x, y = rnd.uniform(-38, 38), rnd.uniform(-28, 22)
            k.ell(x, y, rnd.uniform(1.2, 3), rnd.uniform(1, 2),
                  pick(st, (252, 206, 194), mix(base, lo, 0.7), CHAR_LO) if rnd.random() < 0.6 else mix(base, hi, 0.6))
        if st != "raw":
            for x in (-26, -9, 8, 25):
                k.line([(x - 9, 24), (x + 11, -32)], 5, pick(st, 0, (66, 34, 20), (20, 16, 16)))
        if st == "cooked":
            k.curve([(-32, -10), (-20, -21), (-4, -25)], 3, (226, 168, 116))
        if st == "burnt":
            cracks(k, 5, 30, 6)
    if st == "raw":
        c.curve([(-33, -10), (-21, -21), (-5, -25)], 3, (255, 190, 178))


def i_steak(c, st, shadow=True):
    if shadow:
        c.soft(2, 26, 44, 12)
    shape = smooth([(-44, -4), (-34, -25), (-10, -31), (14, -25), (34, -27), (46, -12), (41, 8), (24, 17),
                    (8, 28), (-16, 30), (-36, 20)])
    fat, fatlo = pick(st, ((255, 232, 214), (232, 192, 172)), ((226, 172, 104), (176, 116, 62)), ((78, 68, 64), CHAR_LO))
    base, lo, hi = pick(st, ((206, 44, 52), (162, 26, 40), (232, 92, 92)),
                        ((142, 74, 44), (92, 44, 26), (182, 108, 68)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (150, 70, 66), (74, 36, 20), (14, 10, 10))
    under = [(x, y + 6) for x, y in shape]
    c.line(under, 2.4, edge, True)
    c.poly(under, fatlo)
    c.line(shape, 2.4, edge, True)
    c.poly(shape, fat)
    inner = [(x * 0.87 + 0.5, y * 0.85) for x, y in shape]
    with c.clip(inner, base) as k:
        k.soft(-14, -14, 34, 20, 130, hi)
        if st == "raw":
            for p in ([(-34, 2), (-20, -4), (-8, 2), (4, -2)], [(-22, 18), (-12, 10), (0, 14)], [(-18, -20), (-8, -13), (6, -16)],
                      [(8, 12), (16, 4), (30, 2)], [(20, -16), (28, -8), (36, -10)]):
                k.curve(p, 2.6, (255, 206, 200))
        else:
            dark = pick(st, 0, (62, 30, 18), (18, 14, 14))
            for x in range(-48, 60, 17):
                k.line([(x - 18, 34), (x + 18, -34)], 4.6, dark)
            for x in range(-48, 60, 24):
                k.line([(x + 18, 34), (x - 18, -34)], 2.6, mix(dark, base, 0.45))
        if st == "burnt":
            cracks(k, 9, 30, 6)
    bone = [(23, -13), (32, -16), (36, -9), (30, -4), (23, -6)]
    c.solid(smooth(bone), pick(st, (255, 250, 236), (246, 226, 190), (112, 100, 94)),
            pick(st, (226, 204, 186), (204, 166, 116), CHAR_LO), 2, edge, 2)
    c.curve([(-36, -10), (-28, -20), (-10, -26), (8, -22)], 2.2, pick(st, WHITE, (250, 212, 156), CHAR_HI))


def lamb_cube(c, x, y, w, st, seed, r=0):
    c = c.at(x, y, w / 24, r)
    base, lo, hi = pick(st, ((232, 122, 124), (190, 76, 88), (250, 176, 170)),
                        ((158, 88, 46), (102, 50, 26), (208, 136, 78)), (CHAR, CHAR_LO, CHAR_HI))
    body = wob(0, 0, 12, 14, 0.07, 9, seed)
    c.line(body, 2.4, pick(st, (146, 52, 66), (66, 30, 16), (14, 10, 10)), True)
    with c.clip(body, lo) as k:
        dx, dy = c.screen(-3, -4)
        k.poly([(a + dx, b + dy) for a, b in body], base)
        if st == "raw":
            k.curve([(-8, 4), (0, 1), (9, 5)], 3, (255, 226, 218))
        else:
            for yy in (-5, 3):
                k.line([(-14, yy + 3), (14, yy - 3)], 2.6, pick(st, 0, (74, 36, 20), (18, 14, 14)))
        hx, hy = c.screen(-5, -8)
        k.ell(hx, hy, 3.6, 2.2, hi)
        if st == "burnt":
            k.line([(-6, 6), (-1, 3), (3, 7), (8, 4)], 1.8, EMBER)
        elif st == "cooked":
            k.ell(5, -8, 1.6, 0.9, (110, 146, 54))
            k.ell(-6, 8, 1.6, 0.9, (110, 146, 54))


def i_lamb(c, st, shadow=True):
    if shadow:
        c.soft(4, 24, 38, 9, 60)
    c = c.at(0, 0, 1, -34)
    wood = pick(st, (224, 184, 122), (206, 158, 92), (84, 66, 54))
    c.line([(-53, 0), (54, 0)], 5.4, mix(wood, INK, 0.6))
    c.line([(-53, 0), (54, 0)], 3.2, wood)
    for i, x in enumerate((-32, -10, 12, 34)):
        lamb_cube(c, x, 0, 27, st, 11 + i)


def i_roast(c, st, shadow=True):
    if shadow:
        c.soft(0, 30, 46, 10)
    base, lo, hi = pick(st, ((250, 212, 190), (226, 166, 148), (255, 238, 224)),
                        ((222, 134, 44), (166, 80, 22), (252, 192, 96)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (184, 114, 100), (112, 50, 14), (14, 10, 10))
    bone, blo = pick(st, (255, 246, 232), (252, 240, 214), (128, 116, 108)), pick(st, (222, 190, 172), (214, 180, 130), CHAR_LO)

    def leg(k, x, y, s, r):
        k = k.at(x, y, s, r)
        for dy in (-3.4, 3.4):
            k.ell(33, dy, 5.4, 5.0, edge)
        k.line([(16, 0), (31, 0)], 8.6, edge)
        k.line([(16, 0), (31, 0)], 5.6, bone)
        for dy in (-3.2, 3.2):
            k.solid(ell(33, dy, 4.2, 3.9), bone, blo, 1.4)
        k.solid(smooth([(-18, 0), (-12, -14), (2, -15), (14, -8), (22, -4), (22, 4), (14, 8), (0, 15), (-13, 13)]),
                base, lo, 5, edge)
        hx, hy = k.screen(-5, -8)
        k.ell(hx, hy, 6, 2.6, hi, -r - 20)
    leg(c, 20, -6, 0.86, -38)
    body = smooth([(-45, 8), (-40, -12), (-22, -27), (2, -29), (22, -20), (33, 0), (31, 20), (10, 30), (-20, 30), (-39, 23)])
    c.line(body, 2.4, edge, True)
    with c.clip(body, lo) as k:
        k.poly([(x - 3, y - 7) for x, y in body], base)
        k.soft(-14, -16, 28, 14, 210, hi)
        if st == "cooked":
            k.soft(4, 26, 34, 12, 120, (140, 60, 14))
            rnd = random.Random(6)
            for _ in range(14):
                k.ell(rnd.uniform(-38, 24), rnd.uniform(-22, 20), 1.7, 1, (120, 74, 20))
        elif st == "raw":
            rnd = random.Random(6)
            for _ in range(20):
                k.ell(rnd.uniform(-38, 26), rnd.uniform(-22, 24), 1.2, 1, (232, 178, 160))
        else:
            cracks(k, 14, 32, 6)
    c.solid(smooth([(-32, 6), (-22, -5), (-6, -3), (4, 6), (-6, 11), (-14, 9), (-19, 18), (-29, 16)]), base, lo, 4, edge)
    c.curve([(-26, 5), (-19, 0), (-8, 1)], 2.4, hi)
    leg(c, 14, 13, 1.0, -14)
    c.curve([(-34, -11), (-22, -20), (-6, -23)], 3.4, pick(st, WHITE, (255, 226, 158), CHAR_HI))


def noodles(c, st, rx=40, ry=27, seed=3, cy=0):
    """A nest of cooked pasta."""
    base, lo, hi = pick(st, ((250, 222, 138),) * 3, ((252, 220, 122), (214, 160, 58), (255, 242, 184)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (0, 0, 0), (170, 116, 34), (14, 10, 10))
    mound = wob(0, cy, rx, ry, 0.04, 14, seed)
    c.line(mound, 3, edge, True)
    c.poly(mound, lo)
    rnd = random.Random(seed)
    with c.clip([(x * 1.02, y) for x, y in mound], lo) as k:
        for i in range(30):
            t = 1 - i / 34
            a0 = rnd.uniform(0, 360)
            ox, oy = rnd.uniform(-7, 7) * (1 - t * 0.6), rnd.uniform(-5, 5) * (1 - t * 0.6) - (1 - t) * 5
            arc = [(ox + rx * t * math.cos(math.radians(a0 + j * 16)),
                    cy + oy + ry * t * math.sin(math.radians(a0 + j * 16))) for j in range(12)]
            k.line(arc, 5.0, mix(lo, INK, 0.18) if st != "burnt" else (14, 10, 10))
            k.line(arc, 3.2, base if i % 3 else hi)
        if st == "burnt":
            cracks(k, seed, 28, 5)


def i_pasta(c, st, shadow=True):
    if st == "raw":
        if shadow:
            c.soft(2, 26, 40, 9, 60)
        c = c.at(0, 0, 1, -38)
        cols = [(250, 214, 112), (240, 192, 78), (255, 230, 150), (232, 178, 62)]
        for i in range(13):
            y = (i - 6) * 2.5
            f = (i - 6) * 1.1
            l1, l2 = -47 + (i * 7 % 5) * 1.6, 47 - (i * 5 % 4) * 1.8
            c.line([(l1, y + f), (-8, y * 0.8), (8, y * 0.8), (l2, y + f)], 4.4, (176, 122, 34))
        for i in range(13):
            y = (i - 6) * 2.5
            f = (i - 6) * 1.1
            l1, l2 = -47 + (i * 7 % 5) * 1.6, 47 - (i * 5 % 4) * 1.8
            c.line([(l1, y + f), (-8, y * 0.8), (8, y * 0.8), (l2, y + f)], 2.6, cols[i % 4])
        c.solid(rbox(-8, -16, 16, 32, 3), (52, 112, 176), (34, 78, 136), 3, (26, 56, 100), 2)
        c.line([(-3, -11), (-3, 11)], 2, (140, 188, 226))
        return
    if shadow:
        c.soft(0, 24, 46, 14)
    noodles(c, st, 42, 30)
    if st == "cooked":
        c.curve([(-22, -14), (-8, -21), (8, -20)], 2.4, WHITE)


# ---- never cooked
def i_dough(c, st, gf=False, shadow=True, px=100):
    if shadow:
        c.soft(2, 7, 48, 46, 80)
    a, lo, edge = ((240, 212, 164), (214, 176, 118), (170, 124, 70)) if gf else ((252, 232, 192), (232, 200, 146), (190, 146, 88))
    out = wob(0, 0, 46, 45, 0.012, 16, 5)
    c.solid(out, a, lo, 4, edge)
    inner = wob(0, 1, 36, 35, 0.015, 14, 6)
    c.poly([(x - 0.8, y - 1.6) for x, y in inner], lo)
    c.poly(inner, mix(a, WHITE, 0.25))
    c.soft(-10, -12, 22, 16, 120, WHITE)
    rnd = random.Random(2)
    for _ in range(26 if gf else 9):
        x, y = rnd.uniform(-28, 28), rnd.uniform(-24, 26)
        if gf:
            c.ell(x, y, 1.7, 1.2, (166, 118, 62), rnd.uniform(0, 90))
        else:
            c.ell(x, y, rnd.uniform(2, 3.6), rnd.uniform(1.6, 2.6), lo)
            c.ell(x + 0.6, y + 0.8, 1.8, 1.4, mix(a, WHITE, 0.5))
    c.curve([(-39, -8), (-32, -25), (-16, -37)], 3, WHITE)
    if gf:
        badge(c, 0, 1, 22)


def badge(c, x, y, r):
    """Small green GF tag."""
    c = c.at(x, y, r / 20)
    c.soft(1, 3, 23, 23, 100)
    c.ell(0, 0, 20, 20, WHITE)
    c.solid(ell(0, 0, 17.4), (52, 156, 76), (34, 118, 56), 3)
    g = [(-9 + 6.2 * math.cos(math.radians(a)) + 1, 7.4 * math.sin(math.radians(a))) for a in range(-48, -345, -18)]
    c.line(g + [(-2.4, 0.8), (-6.2, 0.8)], 3.4, WHITE)
    c.line([(10.6, -7.2), (4, -7.2), (4, 7.6)], 3.4, WHITE)
    c.line([(4, 0), (9, 0)], 3.4, WHITE)


def prawn(c, x, y, s, r=0, flip=False, seed=0):
    """Curled cooked prawn, about 2*30 units wide at s=1."""
    c = c.at(x, y, s, r, flip)
    base, lo, hi, edge = (255, 146, 100), (228, 92, 62), (255, 208, 176), (176, 58, 40)
    fan = [(-13, 21), (-29, 17), (-31, 26), (-24, 27), (-25, 35), (-16, 31)]
    c.line(fan, 3, edge, True)
    c.poly(fan, (240, 82, 58))
    c.line([(-15, 23), (-27, 21)], 1.6, hi)
    c.line([(-16, 26), (-22, 31)], 1.6, hi)
    outer, inner = [], []
    for i in range(23):
        t = i / 22
        a = math.radians(140 - t * 250)
        w = 7 + 9.5 * math.sin(min(1, t * 1.15) * math.pi * 0.62)
        outer.append(((20 + w / 2) * math.cos(a), (18 + w / 2) * math.sin(a)))
        inner.append(((20 - w / 2) * math.cos(a), (18 - w / 2) * math.sin(a)))
    for i in (5, 8, 11, 14):
        ix, iy = inner[i]
        c.line([(ix, iy), (ix * 0.45 - 1, iy * 0.45 + 1)], 2.2, lo)
    body = outer + inner[::-1]
    ex, ey = outer[-1]
    c.curve([(ex + 1, ey + 2), (ex - 10, ey - 5), (ex - 22, ey + 1), (ex - 27, ey + 9)], 1.8, edge)
    c.line(body, 2.8, edge, True)
    with c.clip(body, base) as k:
        k.line([(p[0] * 0.9, p[1] * 0.9) for p in inner], 6, hi)
        k.line(outer, 4, lo)
        for i in range(3, 20, 3):
            k.line([outer[i], inner[i]], 2, lo)
        k.line([(p[0] * 0.9, p[1] * 0.9) for p in outer[6:14]], 2, (255, 196, 158))
    ix, iy = inner[-1]
    c.ell((ex + ix) / 2 + 2, (ey + iy) / 2 + 1, 2.4, 2.4, (36, 22, 24))


def i_prawns(c, st, shadow=True):
    if shadow:
        c.soft(0, 32, 40, 9, 60)
    prawn(c, 17, -13, 0.92, 12)
    prawn(c, -11, 9, 1.12, -4)


def i_chicken(c, st, shadow=True):
    """Sticky BBQ drumstick."""
    if shadow:
        c.soft(2, 32, 42, 9, 70)
    c = c.at(0, 0, 1, 38)
    edge = (74, 22, 12)
    for dy in (-5, 5):
        c.ell(42, dy, 7.2, 6.6, edge)
    c.line([(14, 0), (40, 0)], 11, edge)
    c.line([(14, 0), (40, 0)], 7.6, (252, 238, 212))
    for dy in (-4.6, 4.6):
        c.solid(ell(42, dy, 5.6, 5.2), (252, 238, 212), (214, 180, 136), 2)
    meat = smooth([(-46, -2), (-39, -21), (-18, -27), (4, -19), (20, -8), (25, 0), (20, 9), (2, 21), (-20, 26), (-40, 17)])
    c.line(meat, 2.6, edge, True)
    with c.clip(meat, (112, 34, 16)) as k:
        dx, dy = c.screen(-3, -6)
        k.poly([(x + dx, y + dy) for x, y in meat], (176, 62, 26))
        k.soft(-24, 0, 24, 16, 190, (222, 104, 40))
        for a, b in ((-32, 12), (-10, 14), (4, 6), (-6, -14), (-36, -8), (10, -6)):
            k.ell(a, b, 4, 2.6, (106, 32, 16), 20)
        for x in (-28, -12, 4):
            k.line([(x - 5, -30), (x + 5, 30)], 3.2, (92, 28, 14))
        k.curve([(-40, 6), (-36, 13), (-24, 19)], 3.4, (255, 196, 140))
        k.ell(-14, 18, 3, 1.8, (255, 196, 140))


def ham_slice(c, x, y, rx, ry, r):
    c = c.at(x, y, 1, r)
    s = smooth([(-rx, 0), (-rx * 0.75, -ry * 0.85), (0, -ry), (rx * 0.8, -ry * 0.8), (rx, 0), (rx * 0.75, ry * 0.8), (0, ry), (-rx * 0.8, ry * 0.8)])
    c.soft(2, 5, rx, ry, 70)
    c.line(s, 2.4, (190, 90, 104), True)
    c.poly(s, (255, 236, 226))
    with c.clip([(p[0] * 0.88, p[1] * 0.86) for p in s], (250, 164, 172)) as k:
        k.soft(-rx * 0.3, -ry * 0.4, rx * 0.7, ry * 0.6, 170, (255, 200, 202))
        k.curve([(-rx * 0.6, ry * 0.3), (-rx * 0.1, ry * 0.05), (rx * 0.6, ry * 0.35)], 2.2, (232, 130, 144))
        k.curve([(-rx * 0.2, -ry * 0.55), (rx * 0.2, -ry * 0.4), (rx * 0.6, -ry * 0.5)], 2.2, (255, 226, 222))


def i_ham(c, st, shadow=True):
    if shadow:
        c.soft(0, 28, 44, 12, 60)
    ham_slice(c, 10, -16, 34, 22, 10)
    ham_slice(c, -8, -3, 36, 23, -8)
    # rolled slice in front
    c.soft(6, 26, 36, 8, 70)
    k = c.at(6, 17, 1, -8)
    roll = smooth([(-32, -10), (28, -12), (36, 0), (28, 12), (-32, 12), (-36, 0)])
    k.solid(roll, (250, 160, 170), (220, 112, 130), 6, (184, 82, 98))
    k.line([(-20, -7), (24, -8)], 3, (255, 208, 208))
    k.solid(ell(-31, 1, 8, 11.5), (255, 232, 222), (240, 196, 190), 1, (184, 82, 98), 2)
    k.ell(-31, 1, 5.6, 8.8, (246, 146, 158))
    k.curve([(-34, 5), (-28, 6), (-27, -1), (-31, -4), (-33, 0), (-31, 2)], 1.8, (255, 236, 226))


def i_pineapple(c, st, shadow=True):
    if shadow:
        c.soft(2, 40, 34, 7)
    c = c.at(0, 0, 1, 0)
    for i, (r, ln) in enumerate(((-62, 22), (62, 22), (-40, 28), (40, 28), (-20, 33), (20, 33), (0, 36))):
        k = c.at(0, -13, 1, r)
        leaf = smooth([(-5, 2), (-6, -ln * 0.5), (0, -ln), (6, -ln * 0.5), (5, 2)])
        k.solid(leaf, (74, 158, 70) if i % 2 else (96, 180, 78), (44, 116, 56), 3, (30, 84, 44), 2)
        k.line([(0, -4), (0, -ln * 0.65)], 1.6, (156, 212, 104))
    body = smooth([(0, -17), (17, -13), (25, 4), (25, 22), (16, 38), (0, 42), (-16, 38), (-25, 22), (-25, 4), (-17, -13)])
    c.line(body, 2.6, (146, 82, 16), True)
    with c.clip(body, (248, 186, 44)) as k:
        k.soft(20, 28, 26, 34, 170, (208, 118, 20))
        k.soft(-12, -2, 18, 20, 190, (255, 226, 100))
        for i in range(-6, 8):
            k.line([(i * 11 - 45, -22), (i * 11 + 25, 48)], 2.2, (192, 114, 22))
            k.line([(i * 11 + 45, -22), (i * 11 - 25, 48)], 2.2, (192, 114, 22))
        for a in range(-5, 6):
            for b in range(-4, 8):
                if (a + b) % 2 == 0:
                    k.ell(a * 5.5, 12.5 + b * 5.5, 1.3, 1.3, (140, 76, 16))


def bun_top(c, w, h, y=0, seed=1):
    """Domed bun with sesame, flat side at y."""
    dome = smooth([(-w, y - 2), (-w * 0.93, y - h * 0.55), (-w * 0.55, y - h * 0.92), (0, y - h), (w * 0.55, y - h * 0.92),
                   (w * 0.93, y - h * 0.55), (w, y - 2), (w * 0.88, y + 3), (0, y + 4), (-w * 0.88, y + 3)])
    c.line(dome, 2.6, (138, 70, 20), True)
    with c.clip(dome, (194, 108, 34)) as k:
        k.poly([(x - 2, p - h * 0.14) for x, p in dome], (232, 152, 60))
        k.soft(-w * 0.3, y - h * 0.72, w * 0.7, h * 0.4, 220, (252, 200, 112))
        k.curve([(-w * 0.8, y - h * 0.42), (-w * 0.6, y - h * 0.72), (-w * 0.3, y - h * 0.88)], h * 0.08, (255, 230, 170))
        for i, (a, b, r) in enumerate(((-0.45, 0.58, 30), (-0.12, 0.78, -20), (0.22, 0.62, 15), (0.5, 0.72, 50), (-0.68, 0.3, 60),
                                       (-0.18, 0.4, -40), (0.12, 0.3, 70), (0.5, 0.38, -30), (0.75, 0.42, 40), (0.05, 0.92, 5))):
            k.ell(a * w + 0.6, y - b * h + 1.4, 3.4, 2.1, (178, 96, 30), r)
            k.ell(a * w, y - b * h, 3.4, 2.1, (255, 244, 212), r)


def i_bun(c, st, shadow=True):
    if shadow:
        c.soft(0, 32, 46, 9, 90)
    low = smooth([(-42, 12), (0, 8), (42, 12), (43, 24), (34, 33), (0, 35), (-34, 33), (-43, 24)])
    c.solid(low, (236, 164, 74), (196, 112, 36), 6, (138, 70, 20))
    c.ell(0, 12, 41, 7, (176, 104, 40))
    c.ell(0, 12, 38.5, 5.4, (255, 234, 186))
    bun_top(c, 44, 44, 5)


def toast_pts(s=1.0):
    return smooth([(-34 * s, 40 * s), (-37 * s, 10 * s), (-36 * s, -6 * s), (-44 * s, -19 * s), (-36 * s, -34 * s), (-16 * s, -39 * s), (0, -40 * s),
                   (16 * s, -39 * s), (36 * s, -34 * s), (44 * s, -19 * s), (36 * s, -6 * s), (37 * s, 10 * s), (34 * s, 40 * s), (0, 42 * s)], n=6)


def i_bread(c, st, shadow=True):
    if shadow:
        c.soft(3, 38, 42, 9, 80)
    crust = toast_pts()
    c.solid([(x + 3.5, y + 2.5) for x, y in crust], (156, 86, 32), (124, 62, 22), 1, (96, 48, 18))
    c.poly(crust, (190, 112, 44))
    face = [(x * 0.86, y * 0.86) for x, y in crust]
    with c.clip(face, (246, 206, 134)) as k:
        k.soft(6, 8, 42, 46, 210, (222, 152, 72))
        k.soft(4, 6, 24, 26, 120, (198, 118, 48))
        rnd = random.Random(3)
        for _ in range(26):
            k.ell(rnd.uniform(-30, 30), rnd.uniform(-32, 34), rnd.uniform(1, 2.2), rnd.uniform(0.8, 1.6),
                  (190, 116, 50) if rnd.random() < 0.6 else (255, 230, 172))
        k.curve([(-32, -18), (-25, -29), (-10, -32)], 3, (255, 236, 186))
    butter = [(-11, -9), (9, -12), (13, 6), (-8, 9)]
    c.soft(3, 2, 17, 14, 90)
    c.solid(smooth(butter, n=4), (255, 232, 110), (240, 200, 64), 3, (204, 158, 44), 1.6)
    c.line([(-6, -5), (4, -7)], 2.2, (255, 250, 200))


def pita_disc(c, x, y, rx, ry, seed, r=0):
    c = c.at(x, y, 1, r)
    s = wob(0, 0, rx, ry, 0.025, 13, seed)
    c.solid([(p[0], p[1] + 4) for p in s], (222, 176, 112), (194, 142, 78), 2, (156, 102, 50))
    with c.clip(s, (246, 214, 158)) as k:
        k.soft(-8, -7, rx * 0.8, ry * 0.7, 160, (255, 236, 196))
        rnd = random.Random(seed)
        for _ in range(9):
            a, d = rnd.uniform(0, math.tau), rnd.uniform(0.2, 0.85)
            x, y = rx * d * math.cos(a), ry * d * math.sin(a)
            w = rnd.uniform(3, 6.5)
            k.ell(x, y, w, w * 0.62, (218, 160, 92))
            k.ell(x, y, w * 0.6, w * 0.36, (170, 104, 50))


def i_pita(c, st, shadow=True):
    if shadow:
        c.soft(2, 26, 46, 14)
    pita_disc(c, 0, 14, 44, 20, 7)
    pita_disc(c, 1, 3, 44, 21, 8)
    pita_disc(c, -1, -9, 44, 22, 9)


def leaf(c, x, y, s, r=0, flip=False, dark=False):
    c = c.at(x, y, s, r, flip)
    a, lo, hi, edge = ((92, 172, 62), (56, 130, 48), (160, 214, 92), (36, 94, 40)) if dark else \
        ((126, 198, 72), (78, 154, 54), (190, 232, 120), (48, 112, 42))
    pts = []
    for i in range(130):
        t = i * math.tau / 130
        k = 1 + 0.07 * math.sin(t * 13) + 0.03 * math.sin(t * 23 + 1)
        ww = 34 - 9 * math.sin(t)
        pts.append((ww * k * math.cos(t), 42 * k * math.sin(t)))
    c.line(pts, 2.6, edge, True)
    with c.clip(pts, lo) as k:
        k.poly([(p[0] * 0.9 - 1, p[1] * 0.92 - 2) for p in pts], a)
        k.poly([(p[0] * 0.55 - 2, p[1] * 0.66 + 3) for p in pts], mix(a, hi, 0.65))
        k.poly([(-5, 46), (-1.2, -28), (1.2, -28), (5, 46)], (236, 248, 200))
        for yy, d in ((22, 20), (8, 22), (-6, 20), (-18, 14)):
            for sgn in (-1, 1):
                k.curve([(0, yy), (sgn * d * 0.6, yy - 7), (sgn * d, yy - 15)], 2.2, (224, 244, 176))


def i_lettuce(c, st, shadow=True):
    if shadow:
        c.soft(2, 36, 36, 9, 70)
    leaf(c, -15, 1, 0.92, -24, dark=True)
    leaf(c, 15, 1, 0.92, 24, dark=True)
    leaf(c, 0, 3, 1.0, 2)


def tomato_slice(c, x, y, s, r=0, sy=1.0):
    c = c.at(x, y, s, r, sy=sy)
    c.ell(0, 0, 27, 27, (150, 26, 24))
    c.ell(0, 0, 25, 25, (226, 52, 42))
    c.ell(0, 0, 21.5, 21.5, (252, 122, 92))
    for i in range(5):
        k = c.at(0, 0, 1, i * 72)
        k.poly(smooth([(0, -5), (7, -11), (6, -18), (0, -19.5), (-6, -18), (-7, -11)]), (214, 44, 34))
        for a, b in ((-2.6, -13), (2.6, -13), (0, -9)):
            k.ell(a, b, 1.2, 1.9, (255, 222, 140))
    c.ell(0, 0, 3.6, 3.6, (255, 190, 150))


def i_tomato(c, st, shadow=True):
    if shadow:
        c.soft(0, 34, 44, 9)
    body = smooth([(-8, -23), (8, -27), (26, -23), (36, -5), (31, 18), (12, 30), (-12, 30), (-30, 18), (-34, -5), (-25, -22)])
    k = c.at(-9, -3, 1.0)
    k.line(body, 2.6, (140, 22, 22), True)
    with k.clip(body, (184, 28, 28)) as q:
        q.poly([(x - 3, y - 6) for x, y in body], (230, 54, 42))
        q.soft(-14, -8, 18, 14, 150, (255, 130, 96))
        q.ell(-19, -8, 4.4, 7, (255, 212, 194), 28)
    for r in (-80, -40, 0, 45, 85):
        q = k.at(0, -23, 1, r)
        q.solid(smooth([(-3, 1), (-3.6, -8), (0, -17), (3.6, -8), (3, 1)]), (88, 168, 64), (52, 124, 48), 2, (32, 86, 38), 1.6)
    k.curve([(0, -23), (1, -32), (5, -37)], 5, (32, 86, 38))
    k.curve([(0, -23), (1, -32), (5, -37)], 3, (110, 178, 76))
    c.soft(24, 21, 26, 25, 90)
    tomato_slice(c, 23, 17, 0.92, 10)


def i_cheese(c, st, shadow=True):
    if shadow:
        c.soft(2, 30, 46, 9)
    edge = (184, 116, 14)
    top = [(-45, 0), (24, -29), (45, -10)]
    front = [(-45, 0), (45, -10), (45, 22), (-45, 30)]
    c.line(top, 2.6, edge, True)
    c.line(front, 2.6, edge, True)
    c.poly(top, (255, 232, 118))
    c.line([(-34, -3), (22, -26)], 2.6, (255, 248, 190))
    with c.clip(front, (252, 200, 52)) as k:
        k.poly([(-50, 22), (50, 13), (50, 40), (-50, 40)], (236, 172, 32))
        for x, y, r in ((-26, 14, 7), (-2, 7, 5), (14, 17, 8), (33, 2, 5), (36, 20, 4), (-10, 25, 4)):
            k.ell(x, y, r, r * 0.95, (204, 134, 18))
            k.ell(x + 1.2, y + 1.6, r * 0.8, r * 0.74, (232, 166, 34))
        k.line([(-44, 1.6), (45, -8.4)], 2.6, (255, 232, 130))
    c.ell(-6, -8, 6, 2.6, (226, 164, 34), -18)
    c.ell(20, -16, 5, 2.4, (226, 164, 34), -18)


def lemon_slice(c, x, y, s, r=0, half=False):
    c = c.at(x, y, s, r)
    pts = ell(0, 0, 27) if not half else [(-27, 0)] + [(27 * math.cos(math.radians(a)), 27 * math.sin(math.radians(a))) for a in range(180, -1, -8)]
    c.line(pts, 2.6, (190, 134, 10), True)
    with c.clip(pts, (255, 212, 40)) as k:
        k.ell(0, 0, 23.6, 23.6, (255, 250, 214))
        for i in range(8):
            q = k.at(0, 0, 1, i * 45 + 22.5)
            q.poly(smooth([(0, -3), (6.8, -16), (4.6, -20.6), (-4.6, -20.6), (-6.8, -16)], n=5), (255, 226, 74))
            q.line([(-1.6, -9), (-3, -17)], 1.6, (255, 244, 160))


def i_lemon(c, st, shadow=True):
    if shadow:
        c.soft(0, 31, 44, 9)
    k = c.at(-6, -6, 1, -18)
    body = smooth([(-41, 0), (-34, -7), (-20, -23), (4, -27), (24, -18), (33, -6), (41, 0), (33, 7), (23, 19), (2, 27), (-21, 22), (-34, 8)])
    k.line(body, 2.6, (190, 134, 10), True)
    with k.clip(body, (240, 182, 20)) as q:
        dx, dy = k.screen(-3, -7)
        q.poly([(x + dx, y + dy) for x, y in body], (255, 222, 56))
        q.soft(-10, -12, 18, 9, 220, (255, 248, 176))
        rnd = random.Random(1)
        for _ in range(16):
            q.ell(rnd.uniform(-28, 28), rnd.uniform(-18, 20), 1.1, 1.1, (232, 178, 24))
    c.soft(22, 17, 28, 26, 90)
    lemon_slice(c, 20, 13, 1.0, 10)


def olive(c, x, y, s, r=0, hole=True, green=False):
    c = c.at(x, y, s, r)
    b = ell(0, 0, 19, 14.5)
    edge, lo, base, hi = ((76, 88, 20), (118, 134, 36), (164, 180, 62), (230, 236, 160)) if green else \
        ((34, 14, 36), (58, 26, 62), (104, 52, 104), (206, 164, 204))
    c.line(b, 2.8, edge, True)
    with c.clip(b, lo) as k:
        dx, dy = c.screen(-3, -4)
        k.poly([(p[0] + dx, p[1] + dy) for p in b], base)
        hx, hy = c.screen(-6, -7)
        k.ell(hx, hy, 5.4, 2.6, hi, -r - 20)
    if hole:
        c.ell(12.4, 0, 4.6, 6, edge)
        c.ell(12.9, 0.3, 3.2, 4.4, (232, 70, 44))


def i_olives(c, st, shadow=True):
    if shadow:
        c.soft(0, 32, 42, 10, 70)
    c.curve([(-36, -30), (-8, -26), (16, -32), (38, -44)], 3.4, (112, 84, 40))
    for x, y, r in ((-24, -30, -160), (2, -28, -70), (22, -35, 5), (30, -30, 60)):
        k = c.at(x, y, 1, r)
        k.solid(smooth([(0, 0), (9, -5), (21, 0), (9, 5)]), (136, 172, 82), (94, 134, 58), 2, (62, 92, 40), 1.6)
    olive(c, 17, -8, 1.12, -24)
    olive(c, -20, -4, 1.18, 200)
    olive(c, 3, 18, 1.28, 8, green=True)


def cube(c, x, y, s, r=0, cols=((255, 255, 252), (236, 236, 228), (206, 210, 206)), edge=(158, 166, 166), pits=True):
    """Small block seen from above front."""
    c = c.at(x, y, s, r)
    top, fr, sd = [(-20, -9), (2, -19), (21, -10), (0, 1)], [(-20, -9), (0, 1), (0, 22), (-20, 11)], [(0, 1), (21, -10), (21, 11), (0, 22)]
    for p in (top, fr, sd):
        c.line(p, 2.8, edge, True)
    for p, col in zip((top, fr, sd), cols):
        c.poly(p, col)
    if pits:
        for a, b in ((-14, 0), (-6, 10), (-13, 7), (7, 5), (14, 0), (12, 9), (0, -10), (8, -12), (-5, -5)):
            c.ell(a, b, 1.5, 1.1, cols[2] if a < 0 or b < -4 else mix(cols[2], edge, 0.5))


def i_feta(c, st, shadow=True):
    if shadow:
        c.soft(2, 28, 46, 12, 80)
    cube(c, -5, -5, 1.75, 0)
    cube(c, 26, 18, 0.72, 0)
    cube(c, -29, 24, 0.56, 0)
    for x, y in ((4, 35), (-13, 35), (40, 34)):
        c.ell(x, y, 3, 2.2, (170, 178, 176))
        c.ell(x - 0.4, y - 0.6, 2.4, 1.7, WHITE)
    for x, y, r in ((-14, -23, 20), (4, -28, -30), (14, -18, 60), (-2, -17, 5)):
        c.ell(x, y, 3.4, 1.4, (92, 142, 62), r)


def cucumber(c, x, y, s, r=0, sy=1.0):
    c = c.at(x, y, s, r, sy=sy)
    c.ell(0, 0, 15, 15, (38, 98, 46))
    c.ell(0, 0, 12.6, 12.6, (214, 240, 176))
    c.ell(0, 0, 7.6, 7.6, (186, 224, 142))
    for i in range(6):
        k = c.at(0, 0, 1, i * 60)
        k.ell(0, -5.4, 1.2, 2.2, (250, 255, 226))


def i_tzatziki(c, st, shadow=True):
    if shadow:
        c.soft(0, 34, 42, 9)
    blue, blo, edge = (62, 132, 196), (36, 92, 152), (24, 62, 108)
    bowl = smooth([(-43, -8), (-38, 14), (-22, 32), (0, 35), (22, 32), (38, 14), (43, -8), (0, 4)])
    c.line(bowl, 2.6, edge, True)
    with c.clip(bowl, blue) as k:
        k.soft(26, 24, 30, 28, 200, blo)
        k.line([(x, 12 + (3 if i % 2 else -3)) for i, x in enumerate(range(-45, 50, 7))], 3, WHITE)
        k.curve([(-37, 4), (-33, 16), (-24, 26)], 3, (150, 198, 234))
    c.ell(0, -8, 45, 17, edge)
    c.ell(0, -8, 43, 15, (126, 182, 226))
    c.ell(0, -7, 38.5, 12, (214, 222, 210))
    c.poly(wob(0, -9, 38, 13, 0.03, 12, 4), (252, 255, 246))
    c.curve([(-24, -8), (-8, -15), (12, -13), (14, -6), (0, -4)], 3, (220, 232, 212))
    for x, y, r in ((-26, -11, 20), (-14, -4, -30), (-4, -11, 60), (6, -8, 10), (-20, -16, 40), (4, -18, -10), (18, 0, 30)):
        c.ell(x, y, 3.4, 1.4, (84, 152, 66), r)
    cucumber(c, 20, -20, 1.12, 10)


def i_cream(c, st, shadow=True):
    """Jug of cream sauce."""
    if shadow:
        c.soft(0, 40, 36, 8)
    edge, base, lo = (150, 68, 40), (222, 118, 74), (178, 80, 48)
    for w, col in ((10.5, edge), (6.4, base)):
        c.curve([(24, -14), (42, -14), (43, 8), (24, 20)], w, col)
    jug = smooth([(-24, -28), (-26, -12), (-34, 8), (-32, 30), (-18, 41), (12, 41), (28, 30), (30, 8), (24, -12), (24, -28)])
    c.line(jug, 2.6, edge, True)
    with c.clip(jug, base) as k:
        k.soft(24, 18, 24, 40, 220, lo)
        k.curve([(-27, 4), (-28, 18), (-24, 30)], 4.4, (250, 176, 132))
        k.poly(smooth([(-50, 14), (-20, 17), (10, 17), (50, 12), (50, 20), (10, 25), (-20, 25), (-50, 22)]), (255, 232, 196))
    rim = smooth([(-45, -31), (-24, -37), (0, -40), (22, -37), (27, -29), (20, -22), (0, -19), (-22, -21)])
    c.line(rim, 2.8, edge, True)
    c.poly(rim, (244, 156, 110))
    c.poly([(x * 0.86 - 1, (y + 30) * 0.74 - 30) for x, y in rim], (255, 248, 222))
    c.curve([(-22, -31), (-4, -34), (12, -32)], 2.4, WHITE)
    drip = smooth([(-42, -31), (-34, -27), (-28, -22), (-28, -6), (-31, 1), (-35, -5), (-36, -20)])
    c.solid(drip, (255, 248, 222), (238, 214, 168), 2.4, (206, 164, 112), 1.6)


ING_ART = {
    "fish": i_fish, "chips": i_chips, "patty": i_patty, "steak": i_steak, "lamb": i_lamb, "roast": i_roast,
    "pasta": i_pasta, "dough": i_dough, "gf_dough": lambda c, st: i_dough(c, st, True), "prawns": i_prawns,
    "chicken": i_chicken, "ham": i_ham, "pineapple": i_pineapple, "bun": i_bun, "bread": i_bread, "pita": i_pita,
    "lettuce": i_lettuce, "tomato": i_tomato, "cheese": i_cheese, "lemon": i_lemon, "olives": i_olives,
    "feta": i_feta, "tzatziki": i_tzatziki, "cream": i_cream,
}


# (x, y, scale) nudges that keep the wider shapes inside their box
FIT = {"fish": (0, 0, 0.97), "pineapple": (0, 0, 0.96), "cream": (0, 0, 0.95),
       "chips": (0, 1, 0.94), "roast": (-2, 0, 0.93), "pasta": (0, 0, 0.94), "prawns": (1, 1, 0.91),
       "lettuce": (0, -1, 0.91), "lamb": (0, 0, 0.97), "olives": (0, 1, 0.97)}


# ======================================================================= pizza
def _burn(col, st):
    return mix(col, (34, 26, 24), 0.68) if st == "burnt" else col


def t_ham(c, st, i):
    s = rbox(-8, -7, 16, 14, 2.4)
    c.soft(1, 2.4, 10, 9, 90)
    c.solid(s, _burn((252, 156, 166), st), _burn((222, 104, 122), st), 2.4, _burn((178, 66, 84), st), 1.8)
    c.line([(-4, -3.4), (3, -3.4)], 1.8, _burn((255, 212, 210), st))


def t_pineapple(c, st, i):
    s = smooth([(-8, 5), (-5, -5), (0, -7), (5, -5), (8, 5), (0, 8)], n=5)
    c.soft(1, 2.4, 10, 9, 90)
    c.solid(s, _burn((255, 226, 62), st), _burn((240, 178, 24), st), 2.4, _burn((182, 118, 10), st), 1.8)
    for x in (-3, 0, 3):
        c.line([(x * 0.6, -3.6), (x, 3.4)], 1.1, _burn((226, 160, 20), st))


def t_chicken(c, st, i):
    s = wob(0, 0, 9, 6.8, 0.14, 8, i + 3)
    c.soft(1, 2.4, 11, 9, 90)
    c.solid(s, _burn((250, 206, 146), st), _burn((214, 144, 80), st), 2.6, _burn((132, 66, 28), st), 1.8)
    c.line([(-5, 1), (4, -3)], 1.6, _burn((172, 88, 40), st))
    c.line([(-2, 4), (6, 0)], 1.6, _burn((172, 88, 40), st))


def t_prawns(c, st, i):
    c.soft(1, 3, 12, 11, 90)
    prawn(c, 0, 0, 0.38, 0, bool(i % 2))
    if st == "burnt":
        c.ell(0, 0, 13, 13, (30, 22, 20, 150))


def t_lemon(c, st, i):
    c.soft(1, 2.4, 11, 9, 80)
    lemon_slice(c, 0, 0, 0.36, i * 50)
    if st == "burnt":
        c.ell(0, 0, 10.4, 10.4, (30, 22, 20, 180))


def t_other(kind):
    def fn(c, st, i):
        ING_ART[kind](c.at(0, 0, 0.23), "raw")
        if st == "burnt":
            c.ell(0, 0, 11, 11, (30, 22, 20, 150))
    return fn


TOP_ART = {"ham": t_ham, "pineapple": t_pineapple, "chicken": t_chicken, "prawns": t_prawns, "lemon": t_lemon}
# spots for topping pieces (angle, radius): outer ring, inner ring, middle
SPOTS = [(a * 40 - 90, 27.5) for a in range(9)] + [(a * 90 - 60, 11) for a in range(4)]


def pizza(c, toppings, st, cut=False, badge_r=0, shadow=True):
    if shadow:
        c.soft(2, 6, 49, 47, 90)
    gf = "gf_dough" in toppings
    crust, lo, hi, edge = pick(
        st, ((250, 228, 184), (226, 190, 134), (255, 246, 220), (186, 140, 82)),
        ((226, 156, 74), (180, 100, 36), (252, 204, 124), (126, 64, 20)), (CHAR, CHAR_LO, CHAR_HI, (14, 10, 10)))
    if gf and st == "raw":
        crust, lo = (238, 208, 158), (208, 168, 110)
    out = wob(0, 0, 46.5, 46, 0.014 if st == "raw" else 0.025, 18, 5)
    c.solid(out, crust, lo, 4, edge)
    rnd = random.Random(7)
    if st == "cooked":
        for i in range(17):
            a = i * math.tau / 17 + rnd.uniform(-0.1, 0.1)
            c.ell(41.5 * math.cos(a), 41 * math.sin(a), rnd.uniform(1.6, 4), rnd.uniform(1.2, 2.4),
                  (156, 82, 28), math.degrees(a) + 90)
    c.curve([(-41, -9), (-34, -25), (-18, -38)], 2.8, hi)
    kinds = [t for t in dict.fromkeys(toppings) if t not in DOUGHS and t in ING_ART]
    sauce = _burn((206, 58, 34), st)
    area = wob(0, 0, 38, 37.5, 0.02, 15, 8)
    c.poly([(x * 1.02, y * 1.02) for x, y in area], mix(sauce, INK, 0.35))
    with c.clip(area, sauce) as k:
        k.curve([(-24, 12), (-8, 22), (12, 20), (22, 6)], 3, mix(sauce, WHITE, 0.16) if st != "burnt" else sauce)
        k.curve([(-22, -8), (-8, -18), (10, -16)], 3, mix(sauce, WHITE, 0.16) if st != "burnt" else sauce)
        if "cheese" in kinds:
            if st == "raw":
                for i in range(120):
                    a, d = rnd.uniform(0, math.tau), 36 * math.sqrt(rnd.random())
                    q = k.at(d * math.cos(a), d * math.sin(a), 1, rnd.uniform(0, 180))
                    q.line([(-4, 1), (4, 1)], 3.0, (214, 150, 40))
                    q.line([(-4, 0), (4, 0)], 2.4, (255, 236, 146) if i % 3 else (255, 216, 96))
            else:
                k.poly(wob(0, 0, 35.5, 35, 0.05, 20, 12), _burn((232, 150, 40), st))
                k.poly(wob(-0.6, -1.2, 34.5, 34, 0.05, 20, 12), _burn((255, 212, 98), st))
                for i in range(26):
                    a, d = rnd.uniform(0, math.tau), 33 * math.sqrt(rnd.random())
                    x, y, w = d * math.cos(a), d * math.sin(a), rnd.uniform(2, 5.5)
                    k.ell(x, y, w, w * 0.8, _burn((255, 236, 156), st) if i % 3 else _burn((226, 140, 44), st))
                for x, y in ((-20, -4), (6, -22), (18, 12), (-6, 18), (-14, -20)):
                    k.ell(x, y, 3, 2, _burn(sauce, st))
    tops = [t for t in kinds if t != "cheese"]
    if tops:
        spots = SPOTS if len(tops) > 1 else [(a * 60 - 80, 26) for a in range(6)] + [(100, 9), (-80, 8)]
        for i, (a, d) in enumerate(spots):
            x, y = d * math.cos(math.radians(a)), d * math.sin(math.radians(a))
            t = tops[i % len(tops)]
            if len(tops) == 2 and t == "lemon" and i % 4 == 1:
                t = tops[0]             # mostly prawns, a few lemon slices
            big = 0.98 if len(tops) > 1 else 1.12
            TOP_ART.get(t, t_other(t))(c.at(x, y, big, (i * 67) % 70 - 35), st, i)
    if "chicken" in kinds and st != "raw":
        with c.clip(area, (0, 0, 0, 0)) as k:
            zig = [(-37 + i * 12.4, (-1) ** i * 31) for i in range(7)]
            k.line(smooth(zig, False, 8), 3.0, _burn((110, 32, 16), st))
            k.line([(x - 0.5, y - 0.7) for x, y in smooth(zig, False, 8)], 0.9, _burn((206, 104, 58), st))
    if st == "cooked" and ("prawns" in kinds or cut):
        for i in range(11):
            a, d = rnd.uniform(0, math.tau), 34 * math.sqrt(rnd.random())
            c.at(d * math.cos(a), d * math.sin(a), 1, rnd.uniform(0, 180)).ell(0, 0, 2.6, 1.4, (72, 142, 52))
    if st == "burnt":
        with c.clip(out, (20, 14, 12, 70)) as k:
            cracks(k, 21, 38, 8)
    if cut:
        for a in (22, 67, 112, 157):
            x, y = 45 * math.cos(math.radians(a)), 45 * math.sin(math.radians(a))
            c.line([(-x, -y), (x, y)], 0.9, (150, 80, 30, 190))
    if gf and badge_r:
        badge(c, 48 - badge_r, 48 - badge_r, badge_r)


# ====================================================================== dishes
def plate(c, rx=48, ry=38, cy=8, rim=(66, 132, 190)):
    c.soft(1, cy + 6, rx + 1, ry, 110)
    c.ell(0, cy + 1.6, rx, ry, (164, 166, 172))
    c.ell(0, cy, rx, ry, (252, 251, 247))
    c.line(ell(0, cy, rx * 0.93, ry * 0.92), 1.6, rim, True)
    c.ell(0, cy + 0.6, rx * 0.77, ry * 0.75, (214, 214, 214))
    c.ell(0, cy + 1.6, rx * 0.755, ry * 0.73, (244, 243, 238))


def d_fish_chips(c, gf, px):
    plate(c, 49, 38, 10)
    c.soft(0, 26, 40, 14, 90)
    i_chips(c.at(-7, -10, 0.78), "cooked", False)
    c.soft(6, 27, 42, 13, 110)
    i_fish(c.at(1, 15, 0.98, 2), "cooked", False)
    c.soft(33, -4, 14, 12, 90)
    lemon_slice(c, 32, -11, 0.62, 40, True)
    c.solid(ell(33, 34, 10, 7), (250, 250, 246), (200, 204, 210), 2, (130, 140, 154), 1.6)
    c.ell(33, 32, 7.6, 4, (240, 236, 196))


def frill_strip(c, x0, x1, y, h, col, edge, waves=7):
    top = [(x0, y - h), (x1, y - h)]
    n = 60
    low = [(x1 + (x0 - x1) * i / n, y + h * 0.7 * math.sin(i / n * waves * math.tau) + (2 if i % 2 else 2)) for i in range(n + 1)]
    pts = top + low
    c.line(pts, 2.2, edge, True)
    c.poly(pts, col)


def d_burger(c, gf, px):
    plate(c, 49, 22, 26)
    c.soft(0, 36, 40, 9, 130)
    low = smooth([(-36, 18), (36, 18), (38, 26), (30, 35), (0, 37), (-30, 35), (-38, 26)])
    c.solid(low, (238, 166, 76), (196, 112, 36), 6, (138, 70, 20))
    patty = rbox(-41, 4, 82, 17, 8)
    c.line(patty, 2.4, (48, 22, 12), True)
    with c.clip(patty, (112, 58, 32)) as k:
        k.poly([(-50, 14), (50, 14), (50, 30), (-50, 30)], (76, 38, 22))
        k.line([(-36, 7.5), (32, 7.5)], 2.6, (158, 94, 56))
        rnd = random.Random(3)
        for _ in range(20):
            k.ell(rnd.uniform(-38, 38), rnd.uniform(6, 20), 1.8, 1.2, (66, 32, 18))
    ch = [(-42, -1), (42, -1), (40, 5), (28, 6), (20, 17), (12, 6), (-6, 6), (-15, 13), (-24, 6), (-40, 6)]
    c.solid(ch, (255, 206, 58), (240, 168, 28), 2, (190, 116, 14), 2)
    c.line([(-38, 0.6), (36, 0.6)], 1.6, (255, 240, 158))
    frill_strip(c, -43, 43, -4, 5, (124, 196, 70), (46, 112, 42))
    c.line([(-40, -7), (40, -7)], 2.6, (186, 230, 116))
    bun_top(c, 41, 36, -10)


def d_souvlaki(c, gf, px):
    plate(c, 49, 36, 11)
    c.soft(4, 26, 38, 14, 120)
    c = c.at(-1, 1, 0.98, 28)
    # fillings poking out of the top
    leaf(c, -12, -26, 0.44, -22)
    leaf(c, 14, -27, 0.44, 24)
    lamb_cube(c, -14, -21, 18, "cooked", 3, 10)
    lamb_cube(c, 0, -29, 20, "cooked", 5, -10)
    lamb_cube(c, 15, -20, 18, "cooked", 8, 24)
    tomato_slice(c, -7, -16, 0.36)
    tomato_slice(c, 10, -14, 0.38, 30)
    # pita cone
    cone = smooth([(-29, -16), (-12, -8), (10, -8), (29, -17), (25, 6), (14, 34), (4, 43), (-6, 42), (-15, 32), (-26, 4)])
    c.line(cone, 2.6, (150, 94, 42), True)
    with c.clip(cone, (246, 212, 152)) as k:
        k.soft(20, 14, 22, 40, 170, (212, 156, 88))
        k.soft(-14, 2, 12, 18, 180, (255, 238, 200))
        for x, y in ((-14, -2), (6, 0), (18, -6), (-6, 10), (-20, 4), (12, 10)):
            k.ell(x, y, 4, 2.4, (206, 142, 74), 20)
            k.ell(x, y, 2.4, 1.3, (166, 100, 46), 20)
    sauce = smooth([(-22, -15), (-8, -19), (4, -15), (16, -19), (24, -14), (15, -8), (13, 1), (9, -5), (-2, -6), (-6, 4), (-10, -6), (-18, -9)])
    c.solid(sauce, (253, 254, 248), (214, 224, 212), 2, (150, 164, 146), 1.6)
    for x, y in ((-14, -13), (0, -11), (14, -13)):
        c.ell(x, y, 2, 1, (92, 156, 70), 30)
    # paper with a Greek-blue band
    paper = smooth([(-24, 14), (-8, 20), (12, 14), (24, 9), (15, 35), (5, 46), (-7, 45), (-17, 33)], n=6)
    c.line(paper, 2.2, (110, 134, 164), True)
    with c.clip(paper, WHITE) as k:
        for i in range(-4, 9):
            k.line([(i * 9 - 30, 5), (i * 9 - 4, 55)], 3.2, (74, 146, 208))
        k.soft(18, 32, 14, 26, 110, (60, 80, 110))


def bowl(c, col, lo, edge, inside):
    c.soft(0, 37, 42, 9, 120)
    b = smooth([(-48, -2), (-43, 16), (-28, 35), (-14, 42), (14, 42), (28, 35), (43, 16), (48, -2)], False)
    c.line(b, 2.4, edge, True)
    with c.clip(b, col) as k:
        k.soft(26, 28, 34, 26, 200, lo)
        k.curve([(-41, 8), (-36, 20), (-26, 30)], 3, WHITE)
    c.ell(0, -2, 49, 23, edge)
    c.ell(0, -2, 47, 21, mix(col, WHITE, 0.5))
    c.ell(0, -1, 43, 18, inside)


def d_greek_salad(c, gf, px):
    c = c.at(0, 2, 0.92)
    bowl(c, (74, 142, 200), (38, 92, 152), (26, 64, 110), (40, 92, 44))
    for x, y, r, s in ((-30, -8, -62, .46), (30, -8, 62, .46), (-17, -20, -26, .48), (17, -20, 26, .48), (0, -24, 0, .48),
                       (-28, 6, -100, .4), (28, 6, 100, .4), (0, 4, 180, .42), (0, -8, 20, .46)):
        leaf(c, x, y, s, r, dark=int(abs(x)) % 2 == 0)
    for x, y, r in ((-31, -8, 0), (27, 4, 0), (3, -31, 0)):
        c.soft(x, y + 3, 12, 9, 80)
        cucumber(c, x, y, 0.74, r, 0.8)
    for x, y, r in ((-16, 5, 20), (27, -14, 200), (-14, -22, 150), (9, 9, -15)):
        k = c.at(x, y, 0.62, r)
        w = [(-18, 0)] + [(18 * math.cos(math.radians(a)), 18 * math.sin(math.radians(a))) for a in range(180, -1, -15)]
        k.soft(1, 9, 20, 14, 90)
        k.solid(w, (232, 54, 42), (186, 30, 30), 3, (140, 22, 22), 3)
        k.line([(-13, 2.5), (13, 2.5)], 5, (255, 142, 108))
    c.soft(0, -4, 22, 12, 90)
    cube(c, -5, -11, 0.72)
    cube(c, 13, -6, 0.56)
    cube(c, -19, -6, 0.4)
    for x, y, r in ((17, -24, 10), (-29, 2, 200), (-1, 7, -10), (33, -4, 60)):
        olive(c, x, y, 0.42, r, px > 80)
    if px > 80:
        c.curve([(-10, -27), (-1, -20), (12, -21)], 2.2, (176, 66, 128))
        c.curve([(18, 10), (27, 10), (34, 3)], 2.2, (176, 66, 128))


def d_steak_sanga(c, gf, px):
    plate(c, 49, 22, 26)
    c.soft(0, 37, 42, 9, 130)

    def slab(y, top=True):
        edge = (104, 52, 18)
        side = rbox(-39, y, 78, 10, 3)
        c.solid(side, (244, 208, 142), (222, 176, 104), 2, edge, 2.4)
        c.line([(-38, y + 9), (38, y + 9)], 1.8, (180, 104, 42))
        if top:
            face = smooth([(-38, y + 2), (-31, y - 16), (-26, y - 19), (26, y - 19), (31, y - 16), (38, y + 2)], n=4)
            c.line(face, 2.4, edge, True)
            c.poly(face, (178, 102, 40))
            inner = [(p[0] * 0.9, (p[1] - y + 8) * 0.8 + y - 8) for p in face]
            with c.clip(inner, (240, 194, 118)) as k:
                k.soft(4, y - 6, 34, 12, 220, (206, 132, 58))
                for x in (-22, -7, 8, 23):
                    k.line([(x - 4, y + 4), (x + 1, y - 20)], 3.2, (158, 88, 36))
                k.line([(-26, y - 15), (-6, y - 16)], 2, (255, 232, 176))
    slab(27, False)
    st = rbox(-43, 12, 86, 15, 7)
    c.line(st, 2.4, (56, 24, 14), True)
    with c.clip(st, (132, 68, 42)) as k:
        k.poly([(-50, 17), (50, 17), (50, 23), (-50, 23)], (206, 88, 82))
        k.line([(-38, 14.4), (34, 14.4)], 2.2, (184, 116, 76))
        k.poly([(-50, 23.6), (50, 23.6), (50, 30), (-50, 30)], (84, 40, 24))
    for x in (-25, 0, 25):
        s = rbox(x - 15, 5, 30, 7, 3)
        c.solid(s, (234, 56, 44), (190, 32, 30), 2, (140, 22, 22), 2)
        c.line([(x - 9, 7.6), (x + 8, 7.6)], 1.8, (255, 150, 120))
    frill_strip(c, -44, 44, 1, 5, (124, 196, 70), (46, 112, 42))
    c.line([(-41, -2), (41, -2)], 2.4, (186, 230, 116))
    slab(-13)
    c.line([(0, -21), (0, -47)], 3.6, (120, 76, 34))
    c.line([(0, -21), (0, -47)], 2, (240, 206, 146))
    olive(c, 0, -37, 0.42, 0, False)


def d_pasta(c, gf, px):
    c = c.at(0, 1, 0.96)
    bowl(c, (246, 242, 232), (196, 186, 172), (134, 116, 98), (232, 204, 150))
    noodles(c, "cooked", 39, 21, 5, -7)
    c.soft(2, -8, 24, 12, 60)
    sauce = smooth([(-25, -10), (-18, -21), (0, -26), (18, -22), (26, -11), (20, -3), (13, 5), (6, -1), (-6, 1), (-12, 7), (-18, -2)])
    c.solid(sauce, (255, 249, 228), (238, 218, 172), 3.4, (206, 170, 110), 1.8)
    c.curve([(-15, -15), (-4, -21), (8, -20)], 2.4, WHITE)
    for x, y, r in ((-10, -8, 30), (3, -14, -40), (13, -8, 10), (-3, -3, 80), (19, -15, 50), (-18, -13, 0)):
        c.ell(x, y, 3.6, 1.8, (66, 142, 52), r)
    for x, y, r in ((-4, -12, 20), (8, -5, -30), (13, -16, 70), (-14, -4, -60)):
        k = c.at(x, y, 1, r)
        k.line([(-5, 0), (5, 0)], 4, (206, 142, 34))
        k.line([(-5, 0), (5, 0)], 2.4, (255, 214, 92))
    # basil sprig
    for r in (-60, 50, -5):
        k = c.at(0, -25, 0.9, r)
        k.solid(smooth([(0, 2), (-7, -6), (0, -18), (7, -6)]), (92, 176, 66), (52, 128, 48), 2, (34, 92, 38), 1.8)
        k.line([(0, 0), (0, -12)], 1.2, (170, 220, 120))


def d_roast_chicken(c, gf, px):
    c = c.at(0, 0, 0.95)
    plate(c, 49, 36, 12)
    for x, y, r in ((-32, 8, -70), (-29, 22, -115), (35, 15, 75), (-24, -6, -40)):
        leaf(c, x, y, 0.4, r)
    c.soft(0, 26, 42, 12, 110)
    for i, (x, y, r) in enumerate(((34, 6, 60), (29, 0, 35), (36, 18, 80))):
        stick(c, x, y, 26, 7, r, "cooked", i)
    i_roast(c.at(-3, -5, 0.92), "cooked", False)
    for i, (x, y, r) in enumerate(((-26, 30, 70), (-12, 32, 100), (3, 34, 82), (18, 31, 65), (29, 27, 110), (-3, 28, 60), (13, 27, 118))):
        stick(c, x, y, 25, 7.4, r, "cooked", i)


def d_pizza(rid):
    def fn(c, gf, px):
        c.soft(2, 6, 50, 48, 100)
        c.ell(0, 1.4, 49.4, 48.4, (146, 150, 158))
        c.ell(0, 0, 49.4, 48.4, (226, 228, 232))
        c.line(ell(0, 0, 48.6, 47.6), 1.2, WHITE, True)
        r = max(12, min(19, 900 / px))
        pizza(c.at(0, 0, 0.99), components_for(rid, gf), "cooked", True, r, False)
    return fn


DISH_ART = {
    "fish_chips": d_fish_chips, "burger": d_burger, "souvlaki": d_souvlaki, "greek_salad": d_greek_salad,
    "steak_sanga": d_steak_sanga, "pasta": d_pasta, "roast_chicken": d_roast_chicken,
    "hawaiian": d_pizza("hawaiian"), "bbq_pizza": d_pizza("bbq_pizza"), "seafood_pizza": d_pizza("seafood_pizza"),
}


# ====================================================================== output
_PREMUL = hasattr(pygame.Surface, "premul_alpha")
_FLAGS = pygame.BLEND_PREMULTIPLIED if _PREMUL else 0


def _render(key, w, h, draw):
    """Cached w x h picture; draw(canvas) works in output pixels centred on 0, 0."""
    img = _cache.get(key)
    if img is not None:
        _cache.move_to_end(key)
        return img
    ss = SS if max(w, h) <= 220 else 3 if max(w, h) <= 400 else 2
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    draw(Canvas(big, (ss, 0, 0, ss), (w * ss / 2, h * ss / 2)))
    if _PREMUL:                      # keeps edges free of dark fringes
        big = big.premul_alpha()
    img = pygame.transform.smoothscale(big, (w, h))
    _cache[key] = img
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return img


def _blit(surf, img, cx, cy):
    surf.blit(img, (round(cx - img.get_width() / 2), round(cy - img.get_height() / 2)), special_flags=_FLAGS)


def _key(item):
    return (item.kind, item.state, tuple(getattr(item, "toppings", None) or ()))


def _draw_kind(c, kind, state, toppings, px):
    if kind == "pizza":
        pizza(c, toppings, state, False, max(12, min(19, 900 / px)))
    elif kind in ING_ART:
        ING_ART[kind](c.at(*FIT.get(kind, (0, 0, 1))), state)


def _item_img(kind, state, toppings, size):
    size = max(4, int(round(size)))
    return _render(("i", kind, state, toppings, size), size, size,
                   lambda c: _draw_kind(c.at(0, 0, size / 100), kind, state, toppings, size))


def draw_item(surf, item, cx, cy, size):
    _blit(surf, _item_img(*_key(item), size), cx, cy)


def draw_ingredient(surf, ing_id, state, cx, cy, size):
    _blit(surf, _item_img(ing_id, state, (), size), cx, cy)


def draw_dish(surf, recipe_id, gf, cx, cy, size):
    size = max(4, int(round(size)))
    _blit(surf, _render(("d", recipe_id, bool(gf), size), size, size,
                        lambda c: DISH_ART[recipe_id](c.at(0, 0, size / 100), bool(gf), size)), cx, cy)


def _finished(keys):
    """Recipe id when these are exactly the cooked parts of a non-pizza dish."""
    kinds = sorted(k[0] for k in keys)
    for rid, rec in RECIPES.items():
        if not rec[4] and kinds == sorted(rec[2]):
            if all(st == "cooked" or k not in ("fish", "chips", "patty", "steak", "lamb", "roast", "pasta")
                   for k, st, _ in keys):
                return rid
    return None


def _platter(c, w, h):
    """Long oval serving plate."""
    rx, ry = w / 2, h / 2
    c.soft(1, 4, rx, ry, 110)

    def oval(k, dy=0):
        return [(math.copysign(abs(math.cos(a)) ** 0.72, math.cos(a)) * (rx - k),
                 math.copysign(abs(math.sin(a)) ** 0.85, math.sin(a)) * (ry - k) + dy)
                for a in (i * math.tau / 90 for i in range(90))]
    c.poly(oval(0, 1.8), (150, 150, 158))
    c.poly(oval(0), (252, 251, 247))
    c.line(oval(3), 1.2, (66, 132, 190), True)
    c.poly(oval(8), (214, 214, 214))
    c.poly(oval(8.6, 0.8), (244, 243, 238))


def _board(c, keys, w, h):
    done = _finished(keys)
    if done:
        DISH_ART[done](c.at(0, 0, (h - 2) / 100), False, h)
        return
    base = next((i for i, k in enumerate(keys) if k[0] in DOUGHS), None)
    if base is not None:
        # pizza being built: the pizza itself, then a saucer for each topping on it
        rest = keys[:base] + keys[base + 1:]
        size = h - 4
        tops = [k for k in rest if k[0] in ING_ART and INGREDIENTS[k[0]][1] is None and k[0] not in DOUGHS]
        n = len(rest)
        step = min(48.0 * h / 90, (w - size - 14) / n) if n else 0
        x = -(size + n * step + (6 if n else 0)) / 2 + size / 2
        kinds = (keys[base][0],) + tuple(k[0] for k in tops)
        if len(kinds) > 1:
            pizza(c.at(x, 0, size / 100), kinds, "raw", False, max(12, min(19, 900 / size)))
        else:
            _draw_kind(c.at(x, 0, size / 100), kinds[0], "raw", (), size)
        x += size / 2 + 6 + step / 2
        for kind, st, tp in rest:
            d = min(step - 2, 46 * h / 90)
            c.soft(x + 1, 3, d / 2 + 1, d / 2, 90)
            c.ell(x, 1, d / 2, d / 2, (164, 164, 170))
            c.ell(x, 0, d / 2, d / 2, (252, 251, 247))
            c.ell(x, 0, d * 0.4, d * 0.4, (238, 236, 230))
            _draw_kind(c.at(x, -1, d * 0.8 / 100), kind, st, tp, d * 0.8)
            x += step
        return
    n = len(keys)
    size = min(h * 0.86, (w - 26) / n * 1.12)
    step = min(size * 1.04, (w - 26 - size) / (n - 1)) if n > 1 else 0
    _platter(c, min(w - 2, max(h * 1.7, step * (n - 1) + size + 26)), h - 6)
    for i, (kind, st, tp) in enumerate(keys):
        big = size
        if kind == "pizza":
            big = min(h - 4, size * 1.1)
        _draw_kind(c.at((i - (n - 1) / 2) * step, -2, big / 100), kind, st, tp, big)


def draw_board_items(surf, items, rect):
    if not items:
        return
    x, y, w, h = (int(v) for v in rect)
    keys = [_key(it) for it in items]
    img = _render(("b", tuple(keys), w, h), w, h, lambda c: _board(c, keys, w, h))
    _blit(surf, img, x + w / 2, y + h / 2)
