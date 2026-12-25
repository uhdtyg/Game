"""All food art, drawn in code. See CONTRACT.md for the public functions.

Every picture is painted once at high resolution on a transparent canvas, in
units where the box is 100x100 centred on (0, 0), then turned into pixel art on
the grid of pixel.py, outlined and kept in a bounded cache. Detail finer than an
art pixel is left out while painting. Light comes from the top left.
"""
import math
import random
from collections import OrderedDict

import pygame

from . import pixel
from .data import DOUGHS, INGREDIENTS, RECIPES, components_for
from .pixel import PX

_CACHE_MAX = 480
_cache = OrderedDict()

WHITE = (255, 255, 255)
CHAR, CHAR_LO, CHAR_HI = (56, 56, 62), (34, 33, 38), (104, 104, 110)
EMBER = (236, 98, 40)
INK = (74, 42, 26)
OUTLINE = (33, 19, 14)
EDGE = 0.75


# ==================================================================== geometry
def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


_UNIT = {n: [(math.cos(i * math.tau / n), math.sin(i * math.tau / n)) for i in range(n)] for n in (12, 20, 44)}


def ell(cx, cy, rx, ry=None, r=0, n=44):
    ry = rx if ry is None else ry
    ca, sa = math.cos(math.radians(r)), math.sin(math.radians(r))
    a, b, c, d = rx * ca, -ry * sa, rx * sa, ry * ca
    return [(cx + a * x + b * y, cy + c * x + d * y) for x, y in _UNIT[n]]


def smooth(pts, closed=True, n=8):
    """Catmull-Rom curve through the points."""
    m, out = len(pts), []
    for i in range(m if closed else m - 1):
        if closed:
            p = [pts[(i + k) % m] for k in (-1, 0, 1, 2)]
        else:
            p = [pts[min(m - 1, max(0, i + k))] for k in (-1, 0, 1, 2)]
        cx, cy = ((0.5 * (p[2][d] - p[0][d]), 0.5 * (2 * p[0][d] - 5 * p[1][d] + 4 * p[2][d] - p[3][d]),
                   0.5 * (3 * p[1][d] - p[0][d] - 3 * p[2][d] + p[3][d])) for d in (0, 1))
        x, y = p[1]
        for j in range(n):
            t = j / n
            out.append((x + t * (cx[0] + t * (cx[1] + t * cx[2])), y + t * (cy[0] + t * (cy[1] + t * cy[2]))))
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


def rbox(x, y, w, h, r):
    out = []
    for cx, cy, a0 in ((x + w - r, y + h - r, 0), (x + r, y + h - r, 90),
                       (x + r, y + r, 180), (x + w - r, y + r, 270)):
        for i in range(7):
            a = math.radians(a0 + i * 15)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def rough(pts, amp, seed):
    """Crisp, uneven outline for batter and crusts."""
    rnd = random.Random(seed)
    out, dx, dy = [], 0, 0
    for x, y in pts:
        dx, dy = dx * 0.45 + rnd.uniform(-amp, amp), dy * 0.45 + rnd.uniform(-amp, amp)
        out.append((x + dx, y + dy))
    return out


_TILE = 160
_tiles = OrderedDict()


def _tile(n, lo, hi, seed):
    """White square whose alpha is cloudy noise (n lumps across), faded in from lo to hi."""
    key = (n, lo, hi, seed)
    tile = _tiles.get(key)
    if tile is None:
        rnd = random.Random(seed * 1000 + n)
        total = pygame.Surface((_TILE, _TILE), 0, 32)
        for m, weight in ((n, 150), (n * 2, 70), (n * 4, 35)):
            m = min(m, _TILE)
            noise = pygame.image.frombuffer(rnd.getrandbits(m * m * 24).to_bytes(m * m * 3, "big"), (m, m), "RGB")
            octave = pygame.Surface((m, m), 0, 32)
            octave.blit(noise, (0, 0))
            octave = pygame.transform.smoothscale(octave, (_TILE, _TILE))
            octave.fill((weight,) * 3, special_flags=pygame.BLEND_RGB_MULT)
            total.blit(octave, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        ramp = []
        for v in range(256):
            t = min(1, max(0, (v / 255 - lo) / (hi - lo)))
            ramp.append(int(255 * t * t * (3 - 2 * t)))
        data = bytearray(b"\xff" * (_TILE * _TILE * 4))
        data[3::4] = pygame.image.tostring(total, "RGB")[::3].translate(bytes(ramp))
        tile = pygame.image.frombuffer(bytes(data), (_TILE, _TILE), "RGBA")
        _tiles[key] = tile
        while len(_tiles) > 48:
            _tiles.popitem(last=False)
    return tile


# ====================================================================== canvas
class Canvas:
    """Surface plus a 2x2 matrix and offset, so parts can be placed anywhere."""

    def __init__(self, surf, m, o, ap):
        self.surf, self.m, self.o = surf, m, o
        self.ap = ap            # canvas pixels per finished art pixel
        self.k = math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))

    def at(self, x=0, y=0, s=1.0, r=0, flip=False, sy=1.0):
        a, b, c, d = self.m
        ca, sa = math.cos(math.radians(r)), math.sin(math.radians(r))
        sx = -s if flip else s
        p, q, u, v = ca * sx, -sa * s * sy, sa * sx, ca * s * sy
        return Canvas(self.surf, (a * p + b * u, a * q + b * v, c * p + d * u, c * q + d * v),
                      self.pt((x, y)), self.ap)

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
        big = max(rx, ry) * self.k      # tiny dots need fewer corners
        if big < 0.42 * self.ap:
            return
        self.poly(ell(cx, cy, rx, ry, r, 12 if big < 6 else 20 if big < 16 else 44), col)

    def line(self, pts, w, col, closed=False):
        wide = w * self.k / self.ap
        if closed and wide > 0.12:
            wide = max(wide, EDGE)      # rims keep overlapping parts apart at any size
        if wide < 0.5:
            return                      # would only blur the art pixel under it
        px = [self.pt(p) for p in pts]
        if closed:
            px.append(px[0])
        h = max(0.9, wide) * self.ap / 2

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
        x0, y0 = self.pt((cx, cy))
        edge = [self.pt(p) for p in ell(cx, cy, rx, ry, r, 20 if rx * self.k < 40 else 44)]
        arms = [(x - x0, y - y0) for x, y in edge]

        def fn(s, ox, oy, c):
            px, py = x0 - ox, y0 - oy
            for i in range(steps):
                t, k = (i + 1) / steps, 1 - i / steps * 0.75
                pygame.draw.polygon(s, (*col, int(a * t * t * (3 - 2 * t))),
                                    [(px + x * k, py + y * k) for x, y in arms])
        self._paint(edge, 0, (*col, 1), fn)

    def clip(self, pts, base):
        return _Clip(self, pts, base)

    def solid(self, pts, base, lo, d=4.0, edge=None, ew=1.2):
        """Filled shape shading to lo at the lower right, with an optional rim line."""
        if edge:
            self.line(pts, ew, edge, True)
        steps = max(1, min(5, int(d * self.k / 2.5)))
        with self.clip(pts, lo) as k:
            dx, dy = self.screen(-d * 0.6, -d)
            for i in range(1, steps + 1):
                t = i / steps
                k.poly([(x + dx * t, y + dy * t) for x, y in pts], mix(lo, base, t))

    def tex(self, col, n, lo, hi, seed, a=255, off=0.0):
        """Cloudy patches of a colour over the whole canvas; use inside clip()."""
        size = max(8, int(112 * self.k))
        if size / n < 1.5 * self.ap:
            return                      # lumps too fine for the pixel grid
        img = pygame.transform.smoothscale(_tile(n, lo, hi, seed), (size, size))
        img.fill((*col, a), special_flags=pygame.BLEND_RGBA_MULT)
        o = off * self.k
        self.surf.blit(img, (self.o[0] - size / 2 + o, self.o[1] - size / 2 + o * 1.4))

    def bump(self, n, seed, light, dark, off):
        """Lumpy, crisp surface lit from the top left."""
        self.tex(dark, n, 0.5, 0.72, seed, 230, off)
        self.tex(light, n, 0.53, 0.72, seed, 220, -off)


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
        return Canvas(self.tmp, c.m, (c.o[0] - self.x, c.o[1] - self.y), c.ap)

    def __exit__(self, *exc):
        mask = pygame.Surface(self.tmp.get_size(), pygame.SRCALPHA)
        mask.fill((255, 255, 255, 0))
        pygame.draw.polygon(mask, WHITE, [(x - self.x, y - self.y) for x, y in self.px])
        self.tmp.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.c.surf.blit(self.tmp, (self.x, self.y))


def coarse(c):
    """True when the picture is so small that only its main shapes will show."""
    return c.k / c.ap < 0.28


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
        k.line(pts, max(1.8, 0.8 * k.ap / k.k), EMBER)


# ================================================================= ingredients
def i_fish(c, st):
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
    fillet(c, st)


def fillet(c, st):
    """Long battered fillet, thick at the left and tapering to a tail."""
    base, lo, hi = pick(st, 0, ((238, 164, 58), (170, 86, 22), (255, 216, 128)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, 0, (122, 58, 16), (14, 10, 10))
    body = rough(smooth([(-47, 5), (-43, -9), (-30, -15), (-14, -19), (4, -18), (18, -13), (29, -9), (37, -10),
                         (46, -14), (47, -7), (44, 1), (47, 10), (38, 11), (29, 10), (16, 15), (-4, 18),
                         (-24, 19), (-39, 16)], n=7), 0.8, 4)
    c.line(body, 1.3, edge, True)
    with c.clip(body, lo) as k:
        dx, dy = c.screen(-1, -2)
        for i in range(1, 5):
            k.poly([(x * (1 - i * 0.012) + dx * i, y * (1 - i * 0.03) + dy * i * 0.8) for x, y in body], mix(lo, base, i / 4))
        k.bump(15, 5, mix(base, hi, 0.75), mix(base, lo, 0.8), 0.7)
        if st == "burnt":
            cracks(k, 3, 32, 5)
            return
        k.tex((176, 88, 24), 9, 0.52, 0.8, 7, 200)
        k.line(body, 3.2, (150, 74, 20, 120), True)
        k.soft(-14, -8, 26, 6, 150, (255, 226, 150), -4)
        for a in ([(-37, -5), (-30, -10), (-20, -12)], [(-12, -13), (0, -14), (9, -11)], [(-30, 4), (-22, 2), (-15, 3)],
                  [(2, 0), (10, -2), (17, 0)], [(35, -6), (42, -9)]):
            k.curve(a, 1.5, (255, 240, 200))


def stick(c, x, y, ln, w, r, st, seed=0):
    """One thick straight-cut chip."""
    top, side, end = pick(st, ((250, 240, 200), (220, 202, 146), (255, 250, 224)),
                          ((255, 226, 142), (236, 182, 88), (204, 134, 50)), (CHAR, CHAR_LO, CHAR_HI))
    if st == "cooked":
        top = mix(top, (246, 196, 96), (seed * 37 % 10) / 14)
    c = c.at(x, y, 1, r)
    h, b = ln / 2, (seed * 53 % 7 - 3) * 0.35
    body = [(-w / 2, -h + 1), (-w * 0.3, -h), (w * 0.36, -h + 0.6), (w / 2, -h + 2), (w / 2 + b, 0), (w / 2, h - 1),
            (w * 0.3, h), (-w * 0.4, h - 0.6), (-w / 2, h - 2), (-w / 2 + b, 0)]
    dx, dy = c.screen(0.7, 1.7)
    dark = pick(st, (176, 152, 104), (178, 112, 38), (12, 9, 9))
    c.poly([(p + dx, q + dy) for p, q in body], dark)
    c.line(body, 0.9, dark, True)
    # the long face turned away from the light is the darker one
    sgn = 1 if c.m[0] + c.m[2] > 0 else -1
    c.poly(body, top)
    c.poly([(sgn * w * 0.24, -h + 0.6), (sgn * w * 0.42, -h + 1), (sgn * w / 2 + b, 0), (sgn * w * 0.42, h - 0.8),
            (sgn * w * 0.24, h - 0.4), (sgn * w * 0.24 + b, 0)], side)
    for q in (-h, h):
        c.poly([(-w * 0.44, q * 0.98), (w * 0.44, q * 0.97), (w * 0.4, q * 0.88), (0, q * 0.84), (-w * 0.4, q * 0.9)], end)
    c.line([(-sgn * w * 0.26, -h * 0.7), (-sgn * w * 0.26 + b, h * 0.1)], w * 0.13, pick(st, WHITE, (255, 246, 206), CHAR_HI))
    if st == "cooked" and seed % 3 == 0:
        c.line([(-sgn * w * 0.1, h * 0.35), (-sgn * w * 0.12, h * 0.62)], w * 0.2, (212, 142, 56))
    if st == "burnt" and seed % 3 == 0:
        c.line([(0, -4), (2, 2), (-1, 7)], 1.4, EMBER)


def pile(c, n, w, y0, y1, ln, thick, st, seed):
    """Heap of chips: narrow at the back (y0), full width at the front (y1)."""
    rnd = random.Random(seed)
    for i in range(n):
        t = i / (n - 1)
        hw = w * (0.42 + 0.58 * math.sin(min(1, t * 1.7) * math.pi / 2)) - ln * 0.4
        x = hw * (((i * 0.618) % 1) * 2 - 1)
        # chips near the ends lie flatter so that none stick out of the heap
        steep = rnd.uniform(10, 42) if i % 3 else rnd.uniform(42, 74) * (1 - 0.6 * abs(x) / hw)
        tilt = 90 + steep * (-1) ** (i // 2)
        stick(c, x, y0 + (y1 - y0) * t, ln * rnd.uniform(0.82, 1.12), thick * rnd.uniform(0.9, 1.1), tilt, st, i)


def i_chips(c, st):
    if not coarse(c):
        pile(c, 27, 50, -24, 26, 52, 8.6, st, 12)
        return
    # too few pixels for a heap: a handful of thick chips instead
    for i, (x, y, ln, r) in enumerate(((-22, -8, 58, -32), (22, -8, 58, 32), (-7, -14, 60, -10), (12, -13, 60, 14), (-24, 14, 50, -58),
                                       (25, 15, 50, 58), (2, 2, 58, 2), (-10, 26, 60, -78), (14, 28, 54, 82))):
        stick(c, x, y, ln, 14, r, st, i)


def i_patty(c, st):
    base, lo, hi = pick(st, ((218, 88, 84), (158, 44, 50), (246, 142, 130)),
                        ((122, 68, 38), (62, 30, 16), (190, 122, 74)), (CHAR, CHAR_LO, CHAR_HI))
    side = rough(smooth(ell(0, 9, 43, 27, n=20)), 0.5, 2)
    top = rough(smooth(ell(0, -3, 43, 28, n=20)), 0.5, 3)
    edge = pick(st, (116, 28, 38), (36, 16, 8), (10, 8, 8))
    c.line(side, 1.4, edge, True)
    with c.clip(side, lo) as k:
        k.bump(26, 4, mix(lo, base, 0.6), edge, 0.6)
    c.line(top, 1.2, edge, True)
    with c.clip(top, base) as k:
        k.soft(-14, -14, 36, 22, 150, hi)
        k.bump(24, 8, mix(base, hi, 0.8), lo, 0.8)
        if st == "raw":
            k.tex((255, 212, 200), 34, 0.62, 0.74, 5, 230)
            k.curve([(-32, -10), (-20, -21), (-4, -25)], 2, (255, 214, 206))
            return
        for x in (-26, -9, 8, 25):
            k.line([(x - 9, 24), (x + 11, -32)], 4.6, pick(st, 0, (44, 20, 10), (16, 12, 12)))
        if st == "cooked":
            for a in ([(-34, -8), (-29, -15)], [(-15, -23), (-5, -25)], [(-22, 6), (-16, 4)], [(2, -10), (6, -12)]):
                k.line(a, 1.7, (246, 204, 156))
        else:
            cracks(k, 5, 30, 6)


def i_steak(c, st):
    shape = smooth([(-44, -4), (-34, -25), (-10, -31), (14, -25), (34, -27), (46, -12), (41, 8), (24, 17),
                    (8, 28), (-16, 30), (-36, 20)])
    fat, fatlo = pick(st, ((255, 232, 214), (232, 192, 172)), ((226, 172, 104), (176, 116, 62)), ((78, 68, 64), CHAR_LO))
    base, lo, hi = pick(st, ((206, 44, 52), (162, 26, 40), (232, 92, 92)),
                        ((142, 74, 44), (92, 44, 26), (182, 108, 68)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (150, 70, 66), (74, 36, 20), (14, 10, 10))
    under = [(x, y + 6) for x, y in shape]
    c.line(under, 1.3, edge, True)
    c.poly(under, fatlo)
    c.line(shape, 1.3, edge, True)
    c.poly(shape, fat)
    inner = [(x * 0.87 + 0.5, y * 0.85) for x, y in shape]
    with c.clip(inner, base) as k:
        k.soft(-14, -14, 34, 20, 130, hi)
        k.bump(20, 6, mix(base, hi, 0.7), lo, 0.6)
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
    c.line(body, 1.3, pick(st, (146, 52, 66), (66, 30, 16), (14, 10, 10)), True)
    with c.clip(body, lo) as k:
        dx, dy = c.screen(-3, -4)
        k.poly([(a + dx, b + dy) for a, b in body], base)
        k.bump(40, seed % 4, mix(base, hi, 0.8), lo, 0.8)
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


def i_lamb(c, st):
    c = c.at(0, 0, 1, -34)
    wood = pick(st, (224, 184, 122), (206, 158, 92), (84, 66, 54))
    c.line([(-53, 0), (54, 0)], 5.4, mix(wood, INK, 0.6))
    c.line([(-53, 0), (54, 0)], 3.2, wood)
    for i, x in enumerate((-32, -10, 12, 34)):
        lamb_cube(c, x, 0, 27, st, 11 + i)


def i_roast(c, st):
    base, lo, hi = pick(st, ((248, 208, 186), (214, 148, 132), (255, 240, 228)),
                        ((206, 112, 38), (112, 46, 14), (255, 196, 104)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (166, 96, 84), (74, 28, 8), (12, 9, 9))
    bone, blo = pick(st, (255, 246, 232), (250, 234, 204), (128, 116, 108)), pick(st, (222, 190, 172), (196, 156, 108), CHAR_LO)

    def skin(k, seed):
        if st == "raw":
            k.tex((228, 160, 146), 34, 0.6, 0.72, seed, 150)
        else:
            k.tex(pick(st, 0, (112, 42, 12), CHAR_LO), 10, 0.46, 0.78, seed, 220)
            k.tex(pick(st, 0, (246, 170, 74), CHAR_HI), 26, 0.62, 0.8, seed + 1, 150)

    def leg(x, y, s, r):
        k = c.at(x, y, s, r)
        k.line([(16, 0), (31, 0)], 7.4, edge)
        k.line([(16, 0), (31, 0)], 5.6, bone)
        for dy in (-3.2, 3.2):
            k.solid(ell(33, dy, 4.4, 4.1), bone, blo, 2, edge)
        shape = smooth([(-18, 0), (-12, -14), (2, -15), (14, -8), (22, -4), (22, 4), (14, 8), (0, 15), (-13, 13)])
        k.solid(shape, base, lo, 8, edge)
        with k.clip(shape, (0, 0, 0, 0)) as q:
            skin(q, 9)
            hx, hy = k.screen(-5, -8)
            q.soft(hx, hy, 11, 6, 200, hi, -r)
            q.ell(hx, hy, 4.4, 1.3, pick(st, WHITE, (255, 238, 206), CHAR_HI), -r - 14)
    leg(20, -6, 0.86, -38)
    body = smooth([(-45, 8), (-40, -12), (-22, -27), (2, -29), (22, -20), (33, 0), (31, 20), (10, 30), (-20, 30), (-39, 23)])
    c.solid(body, base, lo, 12, edge)
    with c.clip(body, (0, 0, 0, 0)) as k:
        skin(k, 3)
        k.soft(-14, -15, 26, 12, 230, hi)
        k.curve([(-34, -11), (-24, -19), (-12, -22)], 2.2, pick(st, WHITE, (255, 240, 208), CHAR_HI))
        k.line([(-4, -25), (4, -25)], 1.6, pick(st, WHITE, (255, 226, 170), CHAR_HI))
        if st == "burnt":
            cracks(k, 14, 32, 6)
    c.solid(smooth([(-32, 6), (-22, -5), (-6, -3), (4, 6), (-6, 11), (-14, 9), (-19, 18), (-29, 16)]), base, lo, 7, edge)
    c.curve([(-26, 5), (-19, 0), (-10, 0)], 1.6, pick(st, WHITE, (255, 226, 170), CHAR_HI))
    leg(14, 13, 1.0, -14)


def noodles(c, st, rx=40, ry=27, seed=3, cy=0):
    """A nest of cooked pasta."""
    base, lo, hi = pick(st, ((250, 222, 138),) * 3, ((252, 220, 122), (214, 160, 58), (255, 242, 184)), (CHAR, CHAR_LO, CHAR_HI))
    edge = pick(st, (0, 0, 0), (170, 116, 34), (14, 10, 10))
    mound = wob(0, cy, rx, ry, 0.04, 14, seed)
    c.line(mound, 3, edge, True)
    c.poly(mound, lo)
    rnd = random.Random(seed)
    with c.clip([(x * 1.02, y) for x, y in mound], lo) as k:
        n, fat = (9, 2.0) if coarse(c) else (30, 1.0)
        for i in range(n):
            t = 1 - i / (n * 1.13)
            a0 = rnd.uniform(0, 360)
            ox, oy = rnd.uniform(-7, 7) * (1 - t * 0.6), rnd.uniform(-5, 5) * (1 - t * 0.6) - (1 - t) * 5
            arc = [(ox + rx * t * math.cos(math.radians(a0 + j * 16)),
                    cy + oy + ry * t * math.sin(math.radians(a0 + j * 16))) for j in range(12)]
            k.line(arc, 5.0 * fat, mix(lo, INK, 0.18) if st != "burnt" else (14, 10, 10))
            k.line(arc, 3.0 * fat, base if i % 3 else hi)
        if st == "burnt":
            cracks(k, seed, 28, 5)


def i_pasta(c, st):
    if st == "raw":
        c = c.at(0, 0, 1, -38)
        if coarse(c):
            for i in range(5):
                y = (i - 2) * 7
                c.line([(-46, y * 1.2), (-8, y * 0.8), (8, y * 0.8), (46, y * 1.2)], 8, [(252, 226, 142), (218, 150, 62)][i % 2])
            c.poly(rbox(-9, -17, 18, 34, 3), (66, 122, 190))
            return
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
    noodles(c, st, 42, 30)
    if st == "cooked":
        c.curve([(-22, -14), (-8, -21), (8, -20)], 2.4, WHITE)


# ---- never cooked
def i_dough(c, st, gf=False):
    a, lo, edge = ((240, 212, 164), (214, 176, 118), (170, 124, 70)) if gf else ((252, 232, 192), (232, 200, 146), (190, 146, 88))
    out = wob(0, 0, 46, 45, 0.012, 16, 5)
    c.solid(out, a, lo, 4, edge)
    inner = wob(0, 1, 36, 35, 0.015, 14, 6)
    c.poly([(x - 0.8, y - 1.6) for x, y in inner], lo)
    c.poly(inner, mix(a, WHITE, 0.25))
    with c.clip(out, (0, 0, 0, 0)) as k:
        k.tex(lo, 18, 0.54, 0.8, 4, 130)
        k.tex(WHITE, 24, 0.55, 0.75, 5, 190)
    rnd = random.Random(2)
    for _ in range(26 if gf else 9):
        x, y = rnd.uniform(-28, 28), rnd.uniform(-24, 26)
        if gf:
            c.ell(x, y, 1.7, 1.2, (166, 118, 62), rnd.uniform(0, 90))
        else:
            c.ell(x, y, rnd.uniform(2, 3.6), rnd.uniform(1.6, 2.6), lo)
            c.ell(x + 0.6, y + 0.8, 1.8, 1.4, mix(a, WHITE, 0.5))
    c.curve([(-39, -8), (-32, -25), (-16, -37)], 3, WHITE)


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
    c.line(body, 1.3, edge, True)
    with c.clip(body, base) as k:
        k.line([(p[0] * 0.9, p[1] * 0.9) for p in inner], 6, hi)
        k.line(outer, 4, lo)
        for i in range(3, 20, 3):
            k.line([outer[i], inner[i]], 3 if coarse(k) else 2, lo)
        k.line([(p[0] * 0.9, p[1] * 0.9) for p in outer[6:14]], 2, (255, 196, 158))
    ix, iy = inner[-1]
    c.ell((ex + ix) / 2 + 2, (ey + iy) / 2 + 1, 2.4, 2.4, (36, 22, 24))


def i_prawns(c, st):
    if coarse(c):
        prawn(c, 7, -4, 1.45, -8)
        return
    prawn(c, 17, -13, 0.92, 12)
    prawn(c, -11, 9, 1.12, -4)


def quarter(c):
    """Dark roasted quarter chook: thigh with the drumstick and knuckle at the right."""
    edge, lo, base = (52, 18, 6), (88, 32, 10), (178, 84, 28)
    c.line([(20, -9), (38, -17)], 9, edge)
    c.line([(20, -9), (38, -17)], 6.6, (232, 204, 162))
    for x, y in ((38, -21), (41, -14)):
        c.solid(ell(x, y, 5.4, 4.8), (250, 234, 206), (190, 150, 104), 2.4, (110, 70, 36))
    body = rough(smooth([(-42, 4), (-36, -14), (-20, -24), (-4, -21), (8, -20), (22, -17), (29, -11), (27, -3), (14, 5),
                         (6, 16), (-8, 24), (-26, 21), (-38, 17)]), 0.6, 6)
    c.solid(body, base, lo, 11, edge, 1.5)
    with c.clip(body, (0, 0, 0, 0)) as k:
        k.tex((70, 22, 8), 8, 0.44, 0.72, 4, 235)
        k.tex((236, 150, 62), 18, 0.58, 0.8, 8, 220)
        k.curve([(6, -18), (1, -6), (4, 8)], 3, (66, 22, 8, 170))
        k.soft(-20, -11, 16, 8, 210, (250, 178, 92), -24)
        k.soft(16, -12, 9, 4, 190, (250, 178, 92), 10)
        for a in ([(-33, -8), (-26, -16), (-18, -19)], [(10, -16), (19, -14)], [(-20, 2), (-12, -1)], [(-30, 9), (-26, 7)]):
            k.line(smooth(a, False) if len(a) > 2 else a, 1.6, (255, 236, 202))


def i_chicken(c, st):
    """Sticky BBQ drumstick."""
    c = c.at(0, 0, 1, 38)
    edge, bone = (64, 18, 8), (250, 234, 206)
    c.line([(14, 0), (40, 0)], 9.4, edge)
    c.line([(14, 0), (40, 0)], 7.4, bone)
    for dy in (-4.6, 4.6):
        c.solid(ell(42, dy, 6, 5.6), bone, (196, 156, 110), 3, edge)
    meat = rough(smooth([(-46, -2), (-39, -21), (-18, -27), (4, -19), (20, -8), (25, 0), (20, 9), (2, 21), (-20, 26), (-40, 17)]), 0.4, 3)
    c.solid(meat, (182, 72, 28), (84, 24, 10), 12, edge, 1.5)
    with c.clip(meat, (0, 0, 0, 0)) as k:
        k.tex((78, 20, 8), 10, 0.46, 0.7, 5, 230)
        k.tex((232, 124, 50), 20, 0.6, 0.8, 6, 210)
        hx, hy = k.screen(-14, -16)
        k.soft(hx - 6, hy, 18, 9, 200, (240, 140, 66), 40)
        k.curve([(-41, 3), (-37, 12), (-27, 18)], 2.8, (255, 222, 186))
        k.line([(-16, 20), (-9, 19)], 2.2, (255, 222, 186))
        k.line([(-24, 4), (-19, 6)], 1.8, (255, 206, 160))


def ham_slice(c, x, y, rx, ry, r):
    c = c.at(x, y, 1, r)
    s = smooth([(-rx, 0), (-rx * 0.75, -ry * 0.85), (0, -ry), (rx * 0.8, -ry * 0.8), (rx, 0), (rx * 0.75, ry * 0.8), (0, ry), (-rx * 0.8, ry * 0.8)])
    c.soft(2, 5, rx, ry, 70)
    c.line(s, 1.3, (190, 90, 104), True)
    c.poly(s, (255, 236, 226))
    with c.clip([(p[0] * 0.88, p[1] * 0.86) for p in s], (250, 164, 172)) as k:
        k.soft(-rx * 0.3, -ry * 0.4, rx * 0.7, ry * 0.6, 170, (255, 200, 202))
        k.tex((228, 122, 134), 22, 0.56, 0.76, 3, 150)
        k.curve([(-rx * 0.6, ry * 0.3), (-rx * 0.1, ry * 0.05), (rx * 0.6, ry * 0.35)], 2.2, (232, 130, 144))
        k.curve([(-rx * 0.2, -ry * 0.55), (rx * 0.2, -ry * 0.4), (rx * 0.6, -ry * 0.5)], 2.2, (255, 226, 222))


def i_ham(c, st):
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


def i_pineapple(c, st):
    c = c.at(0, 0, 1, 0)
    for i, (r, ln) in enumerate(((-62, 22), (62, 22), (-40, 28), (40, 28), (-20, 33), (20, 33), (0, 36))):
        k = c.at(0, -13, 1, r)
        leaf = smooth([(-5, 2), (-6, -ln * 0.5), (0, -ln), (6, -ln * 0.5), (5, 2)])
        k.solid(leaf, (74, 158, 70) if i % 2 else (96, 180, 78), (44, 116, 56), 3, (30, 84, 44), 2)
        k.line([(0, -4), (0, -ln * 0.65)], 1.6, (156, 212, 104))
    body = smooth([(0, -17), (17, -13), (25, 4), (25, 22), (16, 38), (0, 42), (-16, 38), (-25, 22), (-25, 4), (-17, -13)])
    c.line(body, 1.3, (146, 82, 16), True)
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


def bun_top(c, w, h, y=0):
    """Flat, floury bun lid with sesame on the crown; flat side at y."""
    edge, lo, base = (146, 92, 46), (184, 124, 70), (230, 186, 134)
    dome = rough(smooth([(-w, y - h * 0.2), (-w * 0.95, y - h * 0.58), (-w * 0.62, y - h * 0.9), (0, y - h),
                         (w * 0.62, y - h * 0.9), (w * 0.95, y - h * 0.58), (w, y - h * 0.2), (w * 0.86, y + 1),
                         (0, y + 4), (-w * 0.86, y + 1)]), 0.3, 2)
    c.solid(dome, base, lo, h * 0.24, edge)
    with c.clip(dome, (0, 0, 0, 0)) as k:
        k.soft(w * 0.05, y - h * 0.86, w * 0.7, h * 0.34, 210, (212, 146, 82))
        k.tex((255, 240, 214), 9, 0.42, 0.75, 3, 200)
        k.tex((196, 134, 76), 30, 0.62, 0.78, 6, 130)
        k.soft(-w * 0.55, y - h * 0.56, w * 0.36, h * 0.24, 190, (255, 244, 222))
        for p in ([(-0.86, 0.42), (-0.7, 0.5), (-0.62, 0.36), (-0.5, 0.42)], [(0.62, 0.62), (0.7, 0.4), (0.66, 0.2)], [(-0.2, 0.3), (-0.12, 0.12)]):
            k.line([(a * w, y - b * h) for a, b in p], 0.7, (190, 134, 82))
        rnd = random.Random(5)
        for i in range(30):
            a, d = rnd.uniform(0, math.tau), math.sqrt(rnd.random())
            x, yy, r = w * 0.62 * d * math.cos(a), y - h * 0.79 + h * 0.19 * d * math.sin(a), rnd.uniform(0, 180)
            k.ell(x + 0.5, yy + 0.8, 2.3, 1.4, (166, 98, 44), r)
            k.ell(x, yy, 2.2, 1.35, (255, 236, 190), r)


def bun_base(c, y, w, h):
    low = smooth([(-w, y + 2), (0, y - 1), (w, y + 2), (w * 1.02, y + h * 0.5), (w * 0.82, y + h), (0, y + h + 1.5), (-w * 0.82, y + h), (-w * 1.02, y + h * 0.5)])
    c.solid(low, (226, 180, 126), (170, 110, 58), 6, (140, 86, 42))
    with c.clip(low, (0, 0, 0, 0)) as k:
        k.tex((255, 240, 214), 12, 0.5, 0.8, 3, 160)


def i_bun(c, st):
    bun_base(c, 14, 42, 20)
    c.ell(0, 14, 41, 7, (190, 124, 62))
    c.ell(0, 14, 39, 5.6, (255, 240, 204))
    bun_top(c, 45, 42, 7)


def toast_pts(s=1.0):
    return smooth([(-34 * s, 40 * s), (-37 * s, 10 * s), (-36 * s, -6 * s), (-44 * s, -19 * s), (-36 * s, -34 * s), (-16 * s, -39 * s), (0, -40 * s),
                   (16 * s, -39 * s), (36 * s, -34 * s), (44 * s, -19 * s), (36 * s, -6 * s), (37 * s, 10 * s), (34 * s, 40 * s), (0, 42 * s)], n=6)


def i_bread(c, st):
    crust = toast_pts()
    c.solid([(x + 3.5, y + 2.5) for x, y in crust], (156, 86, 32), (124, 62, 22), 1, (96, 48, 18))
    c.poly(crust, (190, 112, 44))
    face = [(x * 0.86, y * 0.86) for x, y in crust]
    with c.clip(face, (246, 206, 134)) as k:
        k.soft(6, 8, 42, 46, 210, (222, 152, 72))
        k.tex((190, 110, 42), 12, 0.46, 0.74, 5, 220)
        k.tex((255, 236, 186), 30, 0.6, 0.76, 8, 200)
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
        k.tex((216, 158, 92), 16, 0.52, 0.76, seed, 210)
        rnd = random.Random(seed)
        for _ in range(9):
            a, d = rnd.uniform(0, math.tau), rnd.uniform(0.2, 0.85)
            x, y = rx * d * math.cos(a), ry * d * math.sin(a)
            w = rnd.uniform(3, 6.5)
            k.ell(x, y, w, w * 0.62, (218, 160, 92))
            k.ell(x, y, w * 0.6, w * 0.36, (170, 104, 50))


def i_pita(c, st):
    pita_disc(c, 0, 14, 44, 20, 7)
    pita_disc(c, 1, 3, 44, 21, 8)
    pita_disc(c, -1, -9, 44, 22, 9)


def leaf(c, x, y, s, r=0, flip=False, dark=False):
    c = c.at(x, y, s, r, flip)
    a, lo, hi, edge = ((92, 172, 62), (56, 130, 48), (160, 214, 92), (36, 94, 40)) if dark else \
        ((126, 198, 72), (78, 154, 54), (190, 232, 120), (48, 112, 42))
    pts, low = [], coarse(c)
    for i in range(130):
        t = i * math.tau / 130
        k = 1 + (0.1 * math.sin(t * 9) if low else 0.07 * math.sin(t * 13) + 0.03 * math.sin(t * 23 + 1))
        ww = 34 - 9 * math.sin(t)
        pts.append((ww * k * math.cos(t), 42 * k * math.sin(t)))
    c.line(pts, 1.3, edge, True)
    with c.clip(pts, lo) as k:
        k.poly([(p[0] * 0.9 - 1, p[1] * 0.92 - 2) for p in pts], a)
        if not low:
            k.poly([(p[0] * 0.55 - 2, p[1] * 0.66 + 3) for p in pts], mix(a, hi, 0.65))
        k.bump(16, 5, hi, mix(a, lo, 0.8), 0.8)
        k.poly([(-4, 46), (-1.2, -28), (1.2, -28), (4, 46)], (236, 248, 200))
        for yy, d in ((22, 24), (2, 24), (-16, 16)) if low else ((22, 20), (8, 22), (-6, 20), (-18, 14)):
            for sgn in (-1, 1):
                k.curve([(0, yy), (sgn * d * 0.6, yy - 7), (sgn * d, yy - 15)], 4 if low else 2.2, hi if low else (224, 244, 176))


def i_lettuce(c, st):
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


def i_tomato(c, st):
    body = smooth([(-8, -23), (8, -27), (26, -23), (36, -5), (31, 18), (12, 30), (-12, 30), (-30, 18), (-34, -5), (-25, -22)])
    k = c.at(-9, -3, 1.0)
    k.line(body, 1.3, (140, 22, 22), True)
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


def i_cheese(c, st):
    edge = (184, 116, 14)
    top = [(-45, 0), (24, -29), (45, -10)]
    front = [(-45, 0), (45, -10), (45, 22), (-45, 30)]
    c.line(top, 1.3, edge, True)
    c.line(front, 1.3, edge, True)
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
    c.line(pts, 1.3, (190, 134, 10), True)
    with c.clip(pts, (255, 212, 40)) as k:
        k.ell(0, 0, 23.6, 23.6, (255, 250, 214))
        for i in range(8):
            q = k.at(0, 0, 1, i * 45 + 22.5)
            q.poly(smooth([(0, -3), (6.8, -16), (4.6, -20.6), (-4.6, -20.6), (-6.8, -16)], n=5), (255, 226, 74))
            q.line([(-1.6, -9), (-3, -17)], 1.6, (255, 244, 160))


def i_lemon(c, st):
    k = c.at(-6, -6, 1, -18)
    body = smooth([(-41, 0), (-34, -7), (-20, -23), (4, -27), (24, -18), (33, -6), (41, 0), (33, 7), (23, 19), (2, 27), (-21, 22), (-34, 8)])
    k.line(body, 1.3, (190, 134, 10), True)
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
        ((26, 10, 24), (44, 16, 38), (88, 38, 72), (214, 170, 200))
    c.line(b, 1.3, edge, True)
    with c.clip(b, lo) as k:
        dx, dy = c.screen(-3, -4)
        k.poly([(p[0] + dx, p[1] + dy) for p in b], base)
        hx, hy = c.screen(-6, -7)
        k.ell(hx, hy, 5.4, 2.6, hi, -r - 20)
    if hole and (green or not coarse(c)):
        c.ell(12.4, 0, 4.6, 6, edge)
        c.ell(12.9, 0.3, 3.2, 4.4, (232, 70, 44))


def i_olives(c, st):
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
        c.line(p, 1.3, edge, True)
    for p, col in zip((top, fr, sd), cols):
        c.poly(p, col)
    if pits:
        for a, b in ((-14, 0), (-6, 10), (-13, 7), (7, 5), (14, 0), (12, 9), (0, -10), (8, -12), (-5, -5)):
            c.ell(a, b, 1.5, 1.1, cols[2] if a < 0 or b < -4 else mix(cols[2], edge, 0.5))


def i_feta(c, st):
    cube(c, -5, -5, 1.75, 0)
    cube(c, 26, 18, 0.72, 0)
    cube(c, -29, 24, 0.56, 0)
    for x, y in () if coarse(c) else ((4, 35), (-13, 35), (40, 34)):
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


def i_tzatziki(c, st):
    steel_cup(c, smooth([(-43, -8), (-38, 14), (-22, 32), (0, 35), (22, 32), (38, 14), (43, -8)], False))
    c.ell(0, -8, 45, 17, (84, 88, 96))
    c.ell(0, -8, 44, 16, (242, 244, 247))
    c.ell(0, -7.4, 40.5, 13.4, (120, 124, 132))
    c.solid(rough(ell(0, -8, 39, 12.8), 0.3, 4), (253, 254, 247), (212, 222, 208), 3)
    c.curve([(-24, -8), (-8, -15), (12, -13), (14, -6), (0, -4)], 2.4, (214, 226, 206))
    for x, y, r in ((-26, -11, 20), (-14, -4, -30), (-4, -11, 60), (6, -8, 10), (-20, -16, 40), (4, -18, -10), (18, 0, 30)):
        c.ell(x, y, 3.4, 1.4, (74, 138, 58), r)
    c.soft(20, -14, 16, 10, 90)
    cucumber(c, 20, -20, 1.12, 10)


def i_cream(c, st):
    """Steel jug of cream sauce."""
    c.curve([(24, -14), (42, -14), (43, 8), (24, 20)], 7.6, (72, 76, 84))
    c.curve([(24, -14), (42, -14), (43, 8), (24, 20)], 5.4, (176, 181, 188))
    c.curve([(24, -15), (41, -15), (42, 6)], 1.5, (250, 251, 253))
    steel_cup(c, smooth([(-24, -28), (-26, -12), (-34, 8), (-32, 30), (-18, 41), (12, 41), (28, 30), (30, 8), (24, -12), (24, -28)]))
    rim = smooth([(-45, -31), (-24, -37), (0, -40), (22, -37), (27, -29), (20, -22), (0, -19), (-22, -21)])
    c.line(rim, 1.8, (72, 76, 84), True)
    c.poly(rim, (236, 239, 243))
    c.solid([(x * 0.88 - 1, (y + 30) * 0.78 - 30) for x, y in rim], (255, 246, 216), (232, 210, 160), 3)
    c.curve([(-22, -31), (-4, -34), (12, -32)], 2, WHITE)
    c.solid(smooth([(-42, -31), (-34, -27), (-28, -22), (-28, -6), (-31, 1), (-35, -5), (-36, -20)]),
            (255, 246, 216), (232, 206, 154), 3, (188, 152, 100))


# ---- coffee bar
def shot_glass(c, st):
    """Espresso with its crema in a little glass."""
    glass, line = pick(st, 0, ((226, 233, 238), (104, 112, 122)), (CHAR_HI, CHAR_LO))
    body = smooth([(-29, -33), (-27, 0), (-21, 33), (-12, 37), (12, 37), (21, 33), (27, 0), (29, -33)], False)
    c.line(body, 1.3, line, True)
    c.poly(body, glass)
    drink = smooth([(-24, -20), (-22, 4), (-17, 25), (-9, 28), (9, 28), (17, 25), (22, 4), (24, -20)], False)
    with c.clip(drink, pick(st, 0, (58, 28, 16), CHAR_LO)) as k:
        k.soft(-8, 8, 12, 24, 170, pick(st, 0, (118, 62, 32), CHAR))
        k.poly(rbox(-40, -34, 80, 22, 3), pick(st, 0, (196, 126, 62), CHAR))
        k.tex(pick(st, 0, (232, 176, 104), CHAR_HI), 14, 0.5, 0.7, 3, 230)
        if st == "burnt":
            cracks(k, 4, 18, 4)
    c.ell(0, -20, 24, 6, pick(st, 0, (226, 164, 92), CHAR))
    c.ell(0, -33, 29, 7, line)
    c.ell(0, -33, 27.5, 5.8, mix(glass, WHITE, 0.4))
    c.ell(0, -32, 23, 3.6, glass)
    c.line([(-21, -18), (-17, 18)], 3.4, pick(st, 0, WHITE, CHAR_HI))
    c.line([(20, -14), (17, 8)], 1.8, pick(st, 0, WHITE, CHAR_HI))


def i_coffee(c, st):
    if st != "raw":
        shot_glass(c, st)
        return
    # portafilter heaped with fresh grounds
    c.line([(16, 3), (45, 17)], 15, (22, 20, 24))
    c.line([(18, 2), (44, 15)], 10, (62, 58, 64))
    c.line([(22, 0), (40, 9)], 2.6, (132, 130, 138))
    c.line([(-14, 14), (-14, 30)], 9, (72, 76, 84))
    c.line([(-14, 14), (-14, 29)], 6, (190, 196, 204))
    steel_cup(c.at(-12, 0, 0.84), smooth([(-42, -8), (-39, 14), (-24, 26), (24, 26), (39, 14), (42, -8)], False))
    c.ell(-12, -7, 36, 13, (72, 76, 84))
    c.ell(-12, -7, 35, 12, (240, 243, 246))
    heap = rough(smooth([(-44, -7), (-34, -20), (-20, -31), (-4, -31), (10, -20), (20, -7), (6, 1), (-12, 3), (-30, 1)]), 0.8, 3)
    c.solid(heap, (112, 64, 36), (52, 26, 14), 9, (38, 18, 10))
    with c.clip(heap, (0, 0, 0, 0)) as k:
        k.bump(24, 6, (166, 104, 62), (44, 22, 12), 0.8)


def i_milk(c, st):
    if st == "raw":
        blue, blo, edge = (62, 124, 204), (34, 78, 146), (92, 104, 124)
        front, side = [(-26, -12), (8, -12), (8, 42), (-26, 42)], [(8, -12), (27, -16), (27, 37), (8, 42)]
        c.line([(-26, -12), (-20, -36), (15, -38), (27, -16), (27, 37), (8, 42), (-26, 42)], 1.4, edge, True)
        c.poly(front, WHITE)
        c.poly(side, (206, 211, 220))
        c.poly([(-26, -12), (-19, -33), (13, -33), (8, -12)], (240, 242, 246))
        c.poly([(8, -12), (13, -33), (27, -16)], (180, 187, 200))
        c.poly([(-20, -42), (14, -44), (14, -33), (-20, -32)], (250, 250, 252))
        c.line([(-20, -33), (14, -34)], 1.6, (150, 158, 174))
        c.poly([(-26, 2), (8, 2), (8, 30), (-26, 30)], blue)
        c.poly([(8, 2), (27, -2), (27, 25), (8, 30)], blo)
        c.poly(smooth([(-9, 6), (-2, 17), (-4, 24), (-9, 26), (-14, 24), (-16, 17)]), WHITE)      # milk drop
        c.line([(8, -10), (8, 40)], 1.2, (150, 158, 174))
        return
    burnt = st == "burnt"
    foam, flo = pick(st, 0, ((255, 253, 246), (222, 210, 190)), (CHAR, CHAR_LO))
    c.curve([(-22, -8), (-42, -8), (-42, 16), (-24, 24)], 8, (72, 76, 84))
    c.curve([(-22, -8), (-41, -8), (-41, 15), (-24, 23)], 5.4, CHAR_HI if burnt else (190, 196, 204))
    jug = smooth([(-22, -18), (-24, -4), (-30, 14), (-28, 34), (-14, 42), (16, 42), (32, 34), (34, 14), (27, -4), (26, -18)])
    steel_cup(c, jug)
    with c.clip(jug, (0, 0, 0, 0)) as k:
        if burnt:
            k.poly(rbox(-50, -40, 100, 90, 2), (*CHAR, 190))
            cracks(k, 5, 24, 5)
        else:
            k.poly([(-50, 9), (50, 9), (50, 20), (-50, 20)], (62, 124, 204))
            k.poly([(12, 9), (50, 9), (50, 20), (12, 20)], (34, 78, 146))
            k.poly([(-22, 9), (-14, 9), (-14, 20), (-22, 20)], (150, 192, 240))
    c.solid(smooth([(-25, -20), (0, -14), (24, -17), (45, -25), (30, -29), (0, -30), (-24, -28)]), (236, 239, 243), (150, 158, 168), 3, (72, 76, 84))
    dome = smooth([(-24, -22), (-23, -34), (-10, -44), (6, -45), (21, -38), (30, -25), (14, -18), (-8, -17)])
    c.solid(dome, foam, flo, 7, (40, 36, 36) if burnt else (168, 156, 140))
    with c.clip(dome, (0, 0, 0, 0)) as k:
        if burnt:
            cracks(k, 2, 20, 3)
            return
        for x, y, r in ((-12, -28, 3), (2, -24, 2.4), (13, -31, 3), (-2, -36, 2.2), (20, -25, 2)):
            k.ell(x, y, r, r * 0.8, (226, 214, 196))
            k.ell(x - 0.7, y - 0.7, r * 0.6, r * 0.45, WHITE)


def i_choc(c, st):
    """Glass shaker of chocolate powder with a steel lid."""
    edge = (44, 20, 12)
    jar = smooth([(-24, -12), (-27, 0), (-27, 34), (-20, 41), (20, 41), (27, 34), (27, 0), (24, -12)])
    c.solid(jar, (138, 78, 44), (74, 36, 20), 10, edge)
    with c.clip(jar, (0, 0, 0, 0)) as k:
        k.tex((178, 112, 66), 24, 0.55, 0.75, 4, 200)
        k.line([(-20, -6), (-20, 32)], 4, (226, 176, 134))
        k.poly(rbox(-13, 6, 30, 21, 3), (252, 243, 224))
        k.solid(smooth([(-6, 17), (-2, 11), (6, 11), (10, 17), (6, 22), (-2, 22)]), (112, 58, 32), (70, 34, 18), 3)
    lid = smooth([(-27, -12), (-26, -25), (-15, -38), (0, -42), (15, -38), (26, -25), (27, -12), (0, -8)])
    c.solid(lid, (206, 212, 220), (112, 118, 128), 9, (62, 66, 74))
    c.line([(-25, -16), (25, -16)], 2.4, (104, 110, 120))
    c.line([(-19, -27), (-10, -35)], 3, WHITE)
    for x, y in ((-10, -26), (0, -30), (10, -26), (1, -21), (-5, -35), (8, -35), (18, -22)):
        c.ell(x, y, 2.6, 2.2, (70, 34, 20))


def china(c, y, rx, ry, foot):
    """White cafe cup on its saucer; the opening is centred on (0, y)."""
    edge = (140, 134, 128)
    c.ell(0, foot + 3.4, 47.5, 12.6, edge)
    c.ell(0, foot + 2, 47, 12, WHITE)
    c.ell(0, foot + 3, 38, 8.6, (214, 208, 200))
    c.ell(0, foot + 3.8, 36, 7.6, (240, 237, 231))
    c.soft(4, foot + 2, 30, 7, 130, (84, 72, 62))
    hx, hy = rx * 0.88, y + (foot - y) * 0.3
    for w, col in ((9, edge), (6, (244, 242, 237))):
        c.curve([(hx, hy - 6), (48 - w * 0.5, hy - 5), (46 - w * 0.5, hy + 9), (hx * 0.8, hy + 13)], w, col)
    body = smooth([(-rx, y), (-rx * 0.95, y + (foot - y) * 0.42), (-rx * 0.62, foot - 3), (-rx * 0.34, foot + 3), (rx * 0.34, foot + 3),
                   (rx * 0.62, foot - 3), (rx * 0.95, y + (foot - y) * 0.42), (rx, y)], False)
    c.line(body, 1.3, edge, True)
    with c.clip(body, (252, 251, 248)) as k:
        k.soft(rx * 0.7, foot - 6, rx * 0.8, (foot - y) * 0.9, 210, (178, 170, 160))
        k.curve([(-rx * 0.84, y + ry), (-rx * 0.72, y + (foot - y) * 0.55), (-rx * 0.5, foot - 7)], 2.6, WHITE)
    c.ell(0, y, rx + 0.6, ry + 0.6, edge)
    c.ell(0, y, rx, ry, WHITE)


def i_cup(c, st):
    china(c, -17, 34, 13, 29)
    c.ell(0, -16, 30.5, 10.4, (170, 162, 152))
    with c.clip(ell(0, -16, 30, 10), (216, 210, 202)) as k:
        k.soft(6, -8, 24, 8, 220, WHITE)


ING_ART = {
    "fish": i_fish, "chips": i_chips, "patty": i_patty, "steak": i_steak, "lamb": i_lamb, "roast": i_roast,
    "pasta": i_pasta, "dough": i_dough, "gf_dough": lambda c, st: i_dough(c, st, True), "prawns": i_prawns,
    "chicken": i_chicken, "ham": i_ham, "pineapple": i_pineapple, "bun": i_bun, "bread": i_bread, "pita": i_pita,
    "lettuce": i_lettuce, "tomato": i_tomato, "cheese": i_cheese, "lemon": i_lemon, "olives": i_olives,
    "feta": i_feta, "tzatziki": i_tzatziki, "cream": i_cream,
    "coffee": i_coffee, "milk": i_milk, "choc": i_choc, "cup": i_cup,
}


# (x, y, scale) nudges that keep the wider shapes inside their box
FIT = {"fish": (0, 0, 0.97), "pineapple": (0, 0, 0.96), "cream": (0, 0, 0.95),
       "chips": (0, 1, 0.94), "roast": (-2, 0, 0.93), "pasta": (0, 0, 0.94), "prawns": (1, 1, 0.91),
       "lettuce": (0, -1, 0.91), "lamb": (0, 0, 0.97), "olives": (0, 1, 0.97), "cup": (0, 1, 0.98),
       "coffee": (0, 0, 0.94)}


# ======================================================================= pizza
def _burn(col, st):
    return mix(col, (34, 26, 24), 0.68) if st == "burnt" else col


def t_ham(c, st, i):
    s = rough(rbox(-8, -6.5, 16, 13, 2.4), 0.5, i)
    c.soft(1, 2, 10, 9, 110)
    c.solid(s, _burn((246, 164, 164), st), _burn((206, 96, 104), st), 3, _burn((160, 66, 70), st), 1)
    c.line([(-5, -3.4), (2, -3.8)], 1.8, _burn((255, 218, 212), st))
    if st != "raw":
        c.line([(-6, 5.4), (5, 5)], 1.8, _burn((168, 76, 48), st))


def t_pineapple(c, st, i):
    s = smooth([(-8, 5), (-5, -5), (0, -7), (5, -5), (8, 5), (0, 8)], n=5)
    c.soft(1, 2, 10, 9, 110)
    c.solid(s, _burn((255, 230, 92), st), _burn((228, 164, 26), st), 3, _burn((160, 100, 14), st), 1)
    for x in (-3, 0, 3):
        c.line([(x * 0.6, -3.6), (x, 3.4)], 0.9, _burn((214, 150, 24), st))
    c.line([(-4, -4), (-1, -5.4)], 1.3, _burn((255, 250, 200), st))
    if st != "raw":
        c.line([(-6, 5.6), (0, 7.2), (6, 5.6)], 1.5, _burn((176, 92, 28), st))


def t_chicken(c, st, i):
    s = rough(wob(0, 0, 10, 6.4, 0.16, 8, i + 3), 0.3, i)
    c.soft(1, 2, 11, 9, 110)
    c.solid(s, _burn((250, 226, 198), st), _burn((206, 150, 106), st), 3, _burn((140, 78, 42), st), 1)
    c.line([(-6, 1), (4, -2)], 1, _burn((222, 172, 132), st))
    c.line([(-3, 3.4), (6, 0.6)], 1, _burn((222, 172, 132), st))
    c.line([(-5, -2.6), (1, -4)], 1.2, _burn((255, 248, 234), st))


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


def pizza(c, toppings, st, cut=False):
    gf = "gf_dough" in toppings
    crust, lo, hi, edge = pick(
        st, ((250, 228, 184), (222, 184, 126), (255, 246, 220), (176, 130, 74)),
        ((222, 150, 76), (150, 78, 28), (252, 206, 134), (84, 38, 12)), (CHAR, CHAR_LO, CHAR_HI, (12, 9, 9)))
    if gf and st == "raw":
        crust, lo = (238, 208, 158), (204, 162, 104)
    raw = st == "raw"
    out = rough(wob(0, 0, 46.3, 45.8, 0.012 if raw else 0.022, 18, 5), 0.12 if raw else 0.4, 3)
    c.solid(out, crust, lo, 5, edge)
    rnd = random.Random(7)
    with c.clip(out, (0, 0, 0, 0)) as k:
        if raw:
            k.tex(lo, 26, 0.6, 0.8, 2, 120)
        else:
            k.tex(_burn((116, 54, 18), st), 11, 0.5, 0.74, 6, 235)     # uneven dark edge
            k.tex(_burn((246, 200, 132), st), 24, 0.6, 0.8, 9, 170)
            for i in range(9):
                a = i * 0.7 + rnd.uniform(-0.2, 0.2)
                k.ell(43.5 * math.cos(a), 43 * math.sin(a), rnd.uniform(2, 5), 1.6, _burn((84, 36, 14), st), math.degrees(a) + 90)
    c.curve([(-41, -9), (-34, -25), (-18, -38)], 1.8, hi)
    kinds = [t for t in dict.fromkeys(toppings) if t not in DOUGHS and t in ING_ART]
    sauce = _burn((196, 48, 26), st)
    area = rough(wob(0, 0, 39.5, 39, 0.025, 15, 8), 0.4, 6)

    def blisters(k, n, r0=37):
        for _ in range(n):
            a, d, w = rnd.uniform(0, math.tau), r0 * math.sqrt(rnd.random()), rnd.uniform(1.2, 3.1)
            x, y = d * math.cos(a), d * math.sin(a)
            k.ell(x, y, w * 1.45, w * 1.2, _burn((214, 120, 38), st))
            k.ell(x + 0.2, y + 0.2, w, w * 0.8, _burn((124, 52, 18), st))
            k.ell(x - w * 0.3, y - w * 0.35, w * 0.35, w * 0.25, _burn((240, 170, 92), st))
    with c.clip(area, sauce) as k:
        k.tex(mix(sauce, INK, 0.5), 14, 0.5, 0.8, 4, 170)
        k.tex(_burn((236, 92, 52), st), 22, 0.58, 0.8, 5, 170)
        if "cheese" in kinds and raw:
            for i in range(120):
                a, d = rnd.uniform(0, math.tau), 37 * math.sqrt(rnd.random())
                q = k.at(d * math.cos(a), d * math.sin(a), 1, rnd.uniform(0, 180))
                q.line([(-4, 0.9), (4, 0.9)], 2.4, (190, 120, 34))
                q.line([(-4, 0), (4, 0)], 2.2, (255, 238, 164) if i % 3 else (255, 220, 116))
        elif "cheese" in kinds:
            k.tex(_burn((244, 158, 44), st), 11, 0.36, 0.48, 11, 255)
            k.tex(_burn((255, 214, 104), st), 13, 0.45, 0.58, 12, 255)
            k.tex(_burn((255, 242, 190), st), 15, 0.60, 0.74, 13, 235)
            k.tex(_burn((198, 84, 22), st), 17, 0.55, 0.70, 14, 235)
            blisters(k, 34)
    tops = [t for t in kinds if t != "cheese"]
    if tops:
        spots = SPOTS if len(tops) > 1 else [(a * 45 - 80, 28) for a in range(8)] + [(a * 90 - 40, 12) for a in range(4)]
        for i, (a, d) in enumerate(spots):
            x, y = d * math.cos(math.radians(a)), d * math.sin(math.radians(a))
            t = tops[i % len(tops)]
            if len(tops) == 2 and t == "lemon" and i % 4 == 1:
                t = tops[0]             # mostly prawns, a few lemon slices
            TOP_ART.get(t, t_other(t))(c.at(x, y, 1.0 if t == "chicken" else 0.96, (i * 67) % 70 - 35), st, i)
    if not raw:
        with c.clip(area, (0, 0, 0, 0)) as k:
            if tops and "cheese" in kinds:
                blisters(k, 7, 33)
            if "chicken" in kinds:      # BBQ sauce squeezed across in streaks
                for i in range(6):
                    y, x = -31 + i * 12.4, -44 + i * 5 % 9
                    while x < 40:
                        ln = rnd.uniform(12, 26)
                        pts = rough([(x + j * ln / 6, y - (x + j * ln / 6) * 0.3 + rnd.uniform(-0.7, 0.7)) for j in range(7)], 0.4, i)
                        w = rnd.uniform(1.3, 2.9)
                        k.line(pts, w + 0.9, _burn((150, 62, 18), st))
                        k.line(pts, w, _burn((92, 28, 10), st))
                        k.line([(q - 0.3, r - w * 0.28) for q, r in pts[1:4]], 0.8, _burn((250, 188, 130), st))
                        x += ln + rnd.uniform(1, 7)
            if st == "cooked" and ("prawns" in kinds or cut):
                for i in range(12):     # chopped green capsicum
                    a, d = rnd.uniform(0, math.tau), 34 * math.sqrt(rnd.random())
                    q = k.at(d * math.cos(a), d * math.sin(a), 1, rnd.uniform(0, 180))
                    q.poly(rbox(-2.4, -1.5, 4.8, 3, 1), (38, 96, 30))
                    q.poly(rbox(-2.2, -1.5, 4, 2, 0.9), (112, 184, 62))
            if st == "burnt":
                cracks(k, 21, 38, 8)
    if cut:
        for a in (22, 67, 112, 157):
            x, y = 45 * math.cos(math.radians(a)), 45 * math.sin(math.radians(a))
            c.line([(-x, -y), (x, y)], 0.7, (92, 40, 12, 170))


# ================================================================ steel and bowls
def oval(rx, ry, cy=0, pw=1.0, n=72):
    """Ellipse, squarer when pw < 1."""
    out = []
    for i in range(n):
        x, y = math.cos(i * math.tau / n), math.sin(i * math.tau / n)
        out.append((math.copysign(abs(x) ** pw, x) * rx, cy + math.copysign(abs(y) ** pw, y) * ry))
    return out


def sheen(c, pts, cy, dark, light):
    """Reflections sweeping round a steel surface."""
    n = len(pts)
    for i in range(n):
        a = i * math.tau / n
        v = (0.32 + 0.68 * max(0, math.cos(a + 2.2)) ** 5 + 0.5 * max(0, math.cos(a - 0.75)) ** 7
             + 0.3 * max(0, math.cos(a + 0.6)) ** 16 - 0.22 * max(0, math.cos(a - 2.3)) ** 6)
        c.poly([(0, cy), pts[i], pts[(i + 1) % n]], mix(dark, light, min(1, max(0, v))))


def steel(c, rx, ry, cy=0, u=1.0, pw=1.0, lip=7.0):
    """Shiny stainless platter with a rolled rim; u is the size of one detail unit."""
    def ring(k, dy=0.0):
        return oval(rx - k * u, ry - k * u * 0.86, cy + dy * u, pw)
    c.poly(ring(0.4, 1.8), (58, 61, 68))
    c.poly(ring(0), (92, 96, 104))
    sheen(c, ring(0.8), cy, (128, 133, 142), (250, 251, 253))
    c.line(ring(1.5), 0.9 * u, (246, 248, 250), True)
    c.line(ring(2.6), 0.7 * u, (112, 117, 126), True)
    c.poly(ring(lip), (88, 92, 101))
    c.poly(ring(lip + 0.5, 1.0), (232, 235, 239))
    well = ring(lip + 1.3, 0.3)
    c.poly(well, (160, 165, 173))
    with c.clip(well, (160, 165, 173)) as k:
        sheen(k, ring(lip + 1.3, 0.3), cy, (138, 143, 152), (214, 218, 224))
        k.soft(0, cy, rx * 0.7, ry * 0.62, 190, (170, 175, 183))
        k.line(ring(lip + 2.2, 1.4), 1.5 * u, (104, 109, 118, 120), True)


def steel_cup(c, body):
    """Side of a small steel bowl or jug."""
    c.line(body, 1.5, (72, 76, 84), True)
    with c.clip(body, (158, 163, 171)) as k:
        for x, w, col in ((-34, 7, (96, 101, 110)), (-22, 5, (250, 251, 253)), (-8, 9, (196, 201, 208)), (12, 7, (118, 123, 132)),
                          (24, 4, (226, 230, 235)), (36, 6, (92, 97, 106))):
            k.soft(x, 12, w * 1.7, 60, 230, col)
        k.line([(-50, 6), (50, 6)], 0.9, (112, 117, 126, 130))


def newsprint(c, x, y, w, h, r, seed=1):
    """Sheet of printed paper under a burger or sandwich."""
    c = c.at(x, y, 1, r)
    c.soft(1, 2, w * 0.56, h * 0.62, 90)
    sheet = [(-w / 2, -h / 2 + 1), (w / 2 - 1, -h / 2), (w / 2, h / 2 - 1), (-w / 2 + 1.5, h / 2)]
    c.line(sheet, 0.8, (158, 154, 146), True)
    rnd = random.Random(seed)
    with c.clip(sheet, (246, 243, 234)) as k:
        yy = -h / 2 + 3
        while yy < h / 2:
            big = rnd.random() < 0.16
            xx = -w / 2 + 2
            while xx < w / 2:
                ln = rnd.uniform(2, 6) * (1.6 if big else 1)
                k.line([(xx, yy), (min(xx + ln, w / 2 - 2), yy)], 2 if big else 0.9, (64, 62, 62) if big else (134, 131, 128))
                xx += ln + 2.2
            yy += 4 if big else 2.7


def bowl(c, inside):
    """White round bowl; the opening is centred on (0, -4)."""
    body = smooth([(-48, -4), (-44, 14), (-30, 33), (-15, 40), (15, 40), (30, 33), (44, 14), (48, -4)], False)
    c.line(body, 1.3, (140, 134, 128), True)
    with c.clip(body, (250, 250, 248)) as k:
        k.soft(30, 24, 40, 34, 210, (176, 170, 162))
        k.soft(0, 42, 44, 12, 170, (186, 180, 172))
        k.curve([(-42, 6), (-37, 18), (-28, 28)], 2.4, WHITE)
    c.ell(0, -4, 48.6, 29, (140, 134, 128))
    c.ell(0, -4, 48, 28.4, WHITE)
    c.ell(0, -3, 44, 25, (184, 178, 170))
    c.ell(0, -1.8, 43.4, 24.4, inside)


# ====================================================================== dishes
def wedge(c, x, y, s, r=0):
    """Fat lemon wedge lying on its side."""
    c = c.at(x, y, s, r)
    c.soft(2, 13, 28, 13, 130)
    rind = smooth([(-30, -8), (-22, 8), (-6, 18), (10, 17), (24, 6), (31, -10), (16, -8), (0, -6), (-16, -7)])
    c.solid(rind, (250, 208, 40), (206, 146, 10), 5, (150, 100, 8))
    face = smooth([(-29, -9), (-14, -13), (2, -14), (18, -13), (30, -11), (20, 3), (6, 10), (-6, 10), (-19, 3)])
    c.poly(face, (255, 252, 226))
    pulp = [(p * 0.8 + 0.2, (q + 4) * 0.72 - 3.6) for p, q in face]
    with c.clip(pulp, (255, 230, 96)) as k:
        k.tex((255, 250, 190), 20, 0.5, 0.7, 3, 220)
        for p in (-14, -5, 5, 14):
            k.line([(p * 0.5, 9), (p * 1.5, -14)], 1, (255, 250, 214))
    c.line([(-14, -8.6), (-3, -9.8)], 1.8, WHITE)


def onion(c, x, y, s, r=0):
    """Sliver of red onion."""
    c = c.at(x, y, s, r)
    pts = [(-12, 4), (-7, -3), (0, -5.4), (7, -3), (12, 4)]
    c.curve(pts, 5, (112, 34, 92))
    c.curve([(p * 0.96, q + 1) for p, q in pts], 3.2, (244, 224, 240))
    c.curve([(p, q - 1) for p, q in pts], 1.5, (170, 64, 140))


def iceberg(c, x, y, s, r, seed):
    """Torn, crinkled piece of iceberg lettuce."""
    c = c.at(x, y, s, r)
    pts = rough(wob(0, 0, 17, 13, 0.16, 11, seed), 0.7, seed)
    c.soft(1, 4, 19, 15, 110, (30, 50, 14))
    c.solid(pts, (212, 230, 138), (138, 178, 66), 5, (92, 136, 44))
    with c.clip(pts, (0, 0, 0, 0)) as k:
        k.tex((246, 250, 214), 12, 0.46, 0.7, seed % 3 + 1, 240)
        k.tex((120, 172, 52), 16, 0.6, 0.76, seed % 3 + 4, 210)
        for p in ([(-15, 6), (-4, 1), (10, -6)], [(-6, 2), (-2, -9)], [(3, -2), (10, 6)]):
            k.curve(p, 1.4, (250, 253, 228))


def tomato_wedge(c, x, y, s, r=0):
    c = c.at(x, y, s, r)
    pts = [(-18, -2)] + [(18 * math.cos(math.radians(a)), 14 * math.sin(math.radians(a))) for a in range(180, -1, -15)] + [(0, -5)]
    c.soft(1, 9, 20, 13, 120)
    c.solid(pts, (226, 44, 32), (160, 18, 18), 5, (120, 14, 14))
    c.poly(smooth([(-15, -1), (0, -4), (15, -1), (8, 4), (-8, 4)]), (252, 124, 92))
    for p in (-7, 0, 7):
        c.ell(p, 1, 1.8, 1.2, (255, 214, 130))
    c.curve([(-13, 6), (-7, 10), (0, 11)], 1.6, (255, 188, 168))


def d_fish_chips(c, gf, px):
    steel(c, 49.4, 38, 6)
    c.soft(0, 5, 42, 13, 130)
    fillet(c.at(0, -11, 0.99, 2), "cooked")
    c.soft(-3, 24, 38, 13, 150)
    pile(c.at(-4, 0), 27, 43, 6, 34, 36, 6.0, "cooked", 5)
    wedge(c, 29, 9, 0.64, -16)


def ruffle(c, x0, x1, y, h, seed=1):
    """Leafy lettuce edge hanging out of a bun or sandwich."""
    n = 64
    low = [(x1 + (x0 - x1) * i / n, y + h * (0.62 + 0.3 * math.sin(i * 0.62 + seed) + 0.16 * math.sin(i * 1.7)
                                             + 0.35 * math.sin(i / n * math.pi))) for i in range(n + 1)]
    pts = [(x0 + 3, y - h * 0.4), (x1 - 3, y - h * 0.4)] + low
    c.line(pts, 1.2, (34, 84, 24), True)
    with c.clip(pts, (104, 176, 50)) as k:
        k.tex((58, 126, 32), 13, 0.46, 0.68, seed, 230)
        k.tex((186, 224, 108), 18, 0.56, 0.74, seed + 3, 230)
        for i in range(4, n, 8):
            k.line([(low[i][0] * 0.9, y - h * 0.4), (low[i][0], low[i][1] - 1)], 1.1, (206, 234, 142))
        k.line([(p, q - 0.6) for p, q in low], 1.1, (150, 206, 80))


def d_burger(c, gf, px):
    steel(c, 49.4, 28, 20)
    newsprint(c, 0, 24, 84, 32, -6)
    c = c.at(0, 3, 0.91)
    c.soft(0, 36, 38, 8, 160)
    bun_base(c, 23, 33, 13)
    ruffle(c, -43, 43, 17, 12)
    patty = rough(rbox(-39, 6, 78, 14, 6), 0.5, 3)
    c.line(patty, 1.4, (32, 12, 6), True)
    with c.clip(patty, (104, 54, 30)) as k:
        k.poly([(-50, 14), (50, 14), (50, 30), (-50, 30)], (74, 34, 18))
        k.bump(28, 4, (170, 100, 58), (38, 16, 8), 0.8)
        k.line([(-34, 9), (-22, 8.6)], 1.4, (240, 190, 140))
    c.solid([(-40, 1), (40, 1), (39, 7), (27, 8), (19, 18), (12, 8), (-7, 8), (-15, 14), (-24, 8), (-38, 7)],
            (255, 206, 72), (232, 156, 26), 3, (170, 100, 12), 1)
    c.line([(-34, 3), (24, 3)], 1.2, (255, 244, 180))
    for x in (-21, 11):
        c.solid(rbox(x - 15, -5, 30, 6.4, 3), (218, 46, 36), (156, 20, 20), 2, (116, 14, 14), 1)
        c.line([(x - 10, -2.8), (x + 6, -2.8)], 1.2, (255, 150, 124))
    onion(c, -4, 0, 0.7, 6)
    onion(c, 30, -1, 0.6, -4)
    c.soft(0, -4, 42, 5, 120)
    bun_top(c, 43, 35, -6)
    skewer(c, 3, -34, 15)


def skewer(c, x, y, h):
    c.ell(x, y, 2.6, 1.2, (122, 74, 32))
    c.line([(x, y), (x + 1, y - h)], 3.2, (134, 92, 44))
    c.line([(x - 0.3, y), (x + 0.7, y - h)], 2.2, (244, 218, 164))


def d_souvlaki(c, gf, px):
    steel(c, 49.4, 37, 8)
    c.soft(3, 26, 38, 13, 140)
    c = c.at(-1, 1, 0.98, 28)
    leaf(c, -13, -26, 0.44, -22)
    leaf(c, 14, -27, 0.44, 24)
    onion(c, -20, -24, 0.7, -60)
    lamb_cube(c, -14, -21, 18, "cooked", 3, 10)
    lamb_cube(c, 0, -29, 20, "cooked", 5, -10)
    lamb_cube(c, 15, -20, 18, "cooked", 8, 24)
    tomato_slice(c, -7, -16, 0.36)
    tomato_slice(c, 10, -14, 0.38, 30)
    cone = smooth([(-29, -16), (-12, -8), (10, -8), (29, -17), (25, 6), (14, 34), (4, 43), (-6, 42), (-15, 32), (-26, 4)])
    c.solid(cone, (242, 208, 150), (184, 126, 68), 7, (130, 78, 34))
    with c.clip(cone, (0, 0, 0, 0)) as k:
        k.tex((184, 112, 50), 14, 0.55, 0.74, 3, 230)
        k.tex((112, 58, 24), 16, 0.68, 0.8, 3, 220)
        k.soft(-13, 2, 9, 16, 150, (255, 242, 212))
    sauce = smooth([(-22, -15), (-8, -19), (4, -15), (16, -19), (24, -14), (15, -8), (13, 1), (9, -5), (-2, -6), (-6, 4), (-10, -6), (-18, -9)])
    c.solid(sauce, (254, 254, 248), (212, 218, 204), 3, (150, 156, 138), 1)
    for x, y in ((-14, -13), (0, -11), (14, -13)):
        c.ell(x, y, 2, 1, (82, 146, 60), 30)
    paper = smooth([(-24, 14), (-8, 20), (12, 14), (24, 9), (15, 35), (5, 46), (-7, 45), (-17, 33)], n=6)
    c.line(paper, 1.2, (134, 130, 122), True)
    with c.clip(paper, (246, 243, 234)) as k:
        newsprint(k, 0, 30, 70, 50, -14, 4)
        k.soft(18, 32, 13, 26, 130, (90, 84, 78))
        k.line([(-13, 18), (-6, 44)], 1.2, WHITE)


def d_greek_salad(c, gf, px):
    c = c.at(0, 0, 0.98)
    bowl(c, (74, 104, 40))
    for i, (x, y, r, s) in enumerate(((-29, -6, 10, .92), (-17, -19, -30, .92), (3, -23, 15, .92), (21, -18, 40, .92), (31, -5, -10, .9),
                                      (-20, 9, -20, .92), (20, 10, 25, .92), (0, 13, 0, .92), (-4, -6, 60, .95), (13, -4, -40, .9))):
        if i in (1, 4, 6):
            leaf(c, x * 1.05, y - 2, 0.32, r * 2, dark=True)
        iceberg(c, x, y, s, r, i + 2)
    for x, y, r in ((-24, 2, 24), (25, -13, 200), (8, 11, -18), (-9, -19, 170)):
        tomato_wedge(c, x, y, 0.62, r)
    for x, y, s in ((-9, -8, .62), (9, -13, .56), (18, 0, .54), (-3, 6, .44), (-21, -12, .42), (31, 2, .36)):
        c.soft(x, y + 5, 13 * s / .5, 8 * s / .5, 100)
        cube(c, x, y, s, 0, edge=(172, 168, 154))
    for x, y, r in ((21, 7, 10), (-31, -8, 200), (-14, 12, -10), (1, -24, 60), (3, -2, 20)):
        olive(c, x, y, 0.42, r, False)
    for x, y, r in ((-14, -1, -30), (14, -22, 20), (29, -6, 70), (-1, 15, 8)):
        onion(c, x, y, 0.72, r)


def d_steak_sanga(c, gf, px):
    steel(c, 49.4, 27, 21)
    newsprint(c, 0, 24, 84, 32, 5, 2)
    c = c.at(0, 4, 0.88)
    c.soft(0, 38, 41, 8, 160)
    edge = (92, 44, 14)

    def slab(y, top=True):
        c.solid(rbox(-39, y, 78, 10, 3), (246, 214, 152), (212, 160, 92), 3, edge)
        c.line([(-37, y + 9), (37, y + 9)], 1.6, (168, 94, 36))
        if top:
            face = smooth([(-39, y + 2), (-32, y - 16), (-27, y - 20), (27, y - 20), (32, y - 16), (39, y + 2)], n=4)
            c.line(face, 1.3, edge, True)
            with c.clip(face, (176, 100, 38)) as k:
                inner = [(p[0] * 0.91, (p[1] - y + 8) * 0.84 + y - 8) for p in face]
                k.poly(inner, (238, 190, 112))
                k.tex((186, 108, 42), 12, 0.42, 0.7, 5, 230)
                for x in (-22, -7, 8, 23):
                    k.line([(x - 5, y + 4), (x + 1, y - 21)], 3, (112, 54, 18))
                k.tex((255, 234, 184), 26, 0.6, 0.78, 8, 200)
                k.line([(-26, y - 16), (-8, y - 17)], 1.4, (255, 242, 206))
    slab(27, False)
    st = rough(rbox(-44, 13, 88, 15, 7), 0.5, 5)
    c.line(st, 1.4, (38, 14, 8), True)
    with c.clip(st, (120, 60, 36)) as k:
        k.poly([(-50, 18), (50, 18), (50, 23.4), (-50, 23.4)], (204, 82, 78))
        k.poly([(-50, 23.4), (50, 23.4), (50, 30), (-50, 30)], (74, 34, 20))
        k.bump(26, 6, (212, 130, 96), (62, 24, 14), 0.6)
        k.line([(-36, 15.4), (-18, 15)], 1.4, (244, 196, 152))
    for x in (-25, 0, 25):
        c.solid(rbox(x - 15, 6, 30, 7, 3), (222, 48, 38), (160, 22, 22), 3, (118, 14, 14), 1)
        c.line([(x - 9, 8.4), (x + 5, 8.4)], 1.4, (255, 158, 132))
    ruffle(c, -45, 45, 0, 9, 2)
    c.soft(0, -2, 40, 4, 110)
    slab(-13)
    skewer(c, 0, -23, 24)


def d_pasta(c, gf, px):
    c = c.at(0, 0, 0.98)
    bowl(c, (214, 176, 110))
    noodles(c, "cooked", 39, 23, 5, -5)
    c.soft(2, -6, 26, 14, 90)
    sauce = smooth([(-27, -8), (-19, -20), (0, -25), (19, -21), (28, -9), (21, -1), (14, 8), (6, 1), (-6, 4), (-13, 11), (-19, 1)])
    c.solid(sauce, (255, 246, 218), (230, 200, 140), 5, (190, 150, 90), 1)
    with c.clip(sauce, (0, 0, 0, 0)) as k:
        k.tex((240, 214, 156), 14, 0.55, 0.75, 4, 200)
        k.curve([(-17, -13), (-6, -20), (6, -20)], 2, WHITE)
        k.line([(12, -4), (18, -7)], 1.6, WHITE)
        k.tex((70, 56, 40), 46, 0.72, 0.8, 9, 200)      # cracked pepper
    for x, y, r in ((-12, -5, 20), (6, -2, -30), (14, -13, 70), (-15, -13, -60), (-2, -9, 10)):
        q = c.at(x, y, 1, r)
        q.line([(-5, 0.9), (5, 0.9)], 2.6, (180, 118, 34))
        q.line([(-5, 0), (5, 0)], 2.4, (255, 222, 116))
    for x, y, r in ((-10, -10, 30), (13, -7, 10), (-3, 0, 80), (20, -13, 50)):
        c.ell(x, y, 2.8, 1.4, (66, 132, 46), r)
    c.soft(0, -24, 14, 8, 100)
    for r in (-60, 50, -5):
        k = c.at(0, -23, 0.9, r)
        k.solid(smooth([(0, 2), (-7, -6), (0, -18), (7, -6)]), (92, 168, 58), (40, 104, 36), 4, (28, 76, 28))
        k.line([(0, 0), (0, -12)], 1, (186, 224, 130))


def d_roast_chicken(c, gf, px):
    steel(c, 49.4, 38, 6)
    c.soft(2, 22, 42, 16, 140)
    for i, (x, y, r) in enumerate(((36, -2, 20), (34, 11, -20), (-34, 13, 10), (-20, 21, -30), (22, 21, 30), (-4, 26, 5), (10, 28, -15))):
        if i in (1, 3, 4):
            leaf(c, x * 1.04, y + 1, 0.3, r * 3 + 90, dark=True)
        iceberg(c, x, y, 0.74, r, i + 1)
    for x, y, s, r in ((-28, 20, 0.52, -12), (3, 26, 0.56, 8), (32, 12, 0.5, 30)):
        tomato_wedge(c, x, y, s, r)
    for x, y, r in ((-12, 27, 20), (19, 22, -20)):
        onion(c, x, y, 0.62, r)
    c.soft(1, 3, 40, 17, 170)
    quarter(c.at(-2, -8, 1.06))


def d_bowl_chips(c, gf, px):
    steel(c, 49.4, 36, 9)
    c.soft(0, 14, 42, 26, 160)
    pile(c, 40, 49, -17, 31, 37, 6.8, "cooked", 9)


def d_seafood_basket(c, gf, px):
    steel(c, 49.4, 38, 6)
    c.soft(0, 2, 42, 14, 130)
    fillet(c.at(-5, -15, 0.86, 3), "cooked")
    c.soft(-14, 20, 32, 16, 150)
    pile(c.at(-17, 0), 21, 31, 0, 29, 30, 6.0, "cooked", 6)
    wedge(c, 34, -10, 0.46, -24)
    c.soft(22, 18, 26, 15, 90)
    for x, y, s, r in ((31, 7, 0.62, 14), (15, 16, 0.7, -8), (-9, 27, 0.56, -28)):
        prawn(c, x, y, s, r)


def d_chicken_salad(c, gf, px):
    c = c.at(0, 0, 0.98)
    bowl(c, (74, 104, 40))
    for i, (x, y, r) in enumerate(((-29, -6, 10), (-17, -19, -30), (3, -23, 15), (21, -18, 40), (31, -5, -10), (-20, 9, -20), (20, 10, 25),
                                   (0, 13, 0), (-4, -6, 60), (13, -4, -40))):
        if i in (1, 4, 5, 6):
            leaf(c, x * 1.05, y - 2, 0.34, r * 2, dark=True)
        iceberg(c, x, y, 0.9, r, i + 2)
    for x, y, r in ((-29, -4, 24), (27, -14, 200), (19, 12, -18), (-7, -22, 170)):
        tomato_wedge(c, x, y, 0.62, r)
    # sliced BBQ chicken: glazed edge, pale meat
    for i, (x, y, r) in enumerate(((-13, -11, -34), (1, -13, -24), (15, -9, -14), (-15, 6, -40), (0, 4, -28), (28, 2, 8))):
        q = c.at(x, y, 1, r)
        q.soft(1, 5, 12, 8, 130)
        strip = rough(smooth([(-12, 0), (-8, -6), (4, -6.5), (12, -2), (10, 5), (-4, 7), (-11, 5)]), 0.3, i)
        q.solid(strip, (246, 212, 172), (214, 158, 108), 3, (92, 36, 14))
        with q.clip(strip, (0, 0, 0, 0)) as k:
            k.line(smooth([(-13, -1), (-8, -6), (4, -7), (13, -2)], False), 5.4, (150, 62, 24))
            k.line([(-6, -5.4), (3, -6)], 1.7, (246, 176, 108))
            k.line([(-7, 3), (6, 2)], 1, (220, 168, 122))


def dip_tub(c, x, y, s, inside):
    """Little steel bowl, centred on its opening."""
    c = c.at(x, y, s)
    c.soft(2, 15, 42, 20, 150)
    steel_cup(c, smooth([(-40, 0), (-34, 20), (-18, 32), (18, 32), (34, 20), (40, 0)], False))
    c.ell(0, 0, 42, 23, (72, 76, 84))
    c.ell(0, 0, 40.6, 21.6, (242, 244, 247))
    c.ell(0, 1, 36, 18, inside)
    return c


def d_dips(c, gf, px):
    steel(c, 49.4, 38, 6)
    k = dip_tub(c, -22, -10, 0.58, (122, 128, 136))
    k.solid(rough(ell(0, 0, 35, 17), 0.4, 4), (254, 254, 248), (214, 224, 208), 4)
    k.curve([(-22, 1), (-6, -9), (14, -6), (13, 3), (-2, 5)], 3, (212, 224, 204))
    for x, y, r in ((-20, -5, 20), (-3, 1, -30), (12, -10, 60), (20, 4, 10), (-10, 10, 40)):
        k.ell(x, y, 4.6, 2, (74, 138, 58), r)
    k = dip_tub(c, 24, -10, 0.58, (60, 44, 40))
    for x, y, r in ((-20, 3, 10), (18, 4, -20), (-10, -9, 30), (10, -9, -10), (-1, 6, 5), (0, -18, 15)):
        olive(k, x, y, 0.82, r, True, x == 10 or x == -20)
    for x, y, r in ((-28, 17, -30), (28, 17, 30), (0, 22, 0)):
        q = c.at(x, y, 1.12, r)
        q.soft(1, 6, 17, 13, 130)
        tri = smooth([(0, -17), (6, -6), (16, 9), (9, 13), (0, 14), (-9, 13), (-16, 9), (-6, -6)])
        q.solid([(a, b + 2.4) for a, b in tri], (206, 150, 86), (166, 108, 54), 2, (120, 74, 34))
        q.poly(tri, (246, 212, 154))
        with q.clip(tri, (0, 0, 0, 0)) as g:
            g.tex((222, 168, 102), 14, 0.54, 0.76, 3, 200)
            for a, b in ((-6, 7), (5, 3), (0, -7)):
                g.ell(a, b, 2.6, 1.7, (150, 88, 40))


def d_flat_white(c, gf, px):
    y = -11
    china(c, y, 39, 23, 29)
    c.ell(0, y + 0.6, 35.6, 20, (122, 66, 34))
    top = ell(0, y + 0.9, 35, 19.4)
    with c.clip(top, (186, 112, 58)) as k:
        k.soft(0, y, 35, 20, 170, (214, 146, 84))
        k.line(top, 3, (146, 82, 42), True)
        q = k.at(0, y + 1, 1, -16, sy=0.66)         # fern poured in the foam
        cream, gap = (255, 247, 230), (186, 112, 58)
        q.poly(smooth([(0, -25), (11, -17), (20, -2), (17, 14), (6, 22), (0, 27), (-6, 22), (-17, 14), (-20, -2), (-11, -17)]), cream)
        for v in (-13, -2, 9) if not coarse(c) else (-6, 9):
            w = 21 - abs(v) * 0.35
            for sgn in (-1, 1):
                q.curve([(sgn * 2, v + 6), (sgn * w * 0.6, v), (sgn * w, v - 9)], 3.4, gap)
        q.line([(0, -24), (0, 28)], 2.4, cream)
    c.curve([(-27, y - 12), (-14, y - 18), (4, y - 19)], 1.4, (255, 236, 206))


def d_cappuccino(c, gf, px):
    y = -7
    china(c, y, 34, 12, 31)
    c.ell(0, y + 1, 31.4, 9.8, (142, 80, 42))
    dome = smooth([(-31, y + 1), (-32, y - 11), (-23, y - 26), (-4, y - 35), (12, y - 33), (27, y - 21), (32, y - 8), (30, y + 2),
                   (12, y + 9), (-12, y + 9)])
    c.solid(dome, (255, 251, 240), (220, 200, 172), 10, (160, 138, 112))
    with c.clip([(p * 0.88, (q - y + 12) * 0.84 + y - 14) for p, q in dome], (0, 0, 0, 0)) as k:
        k.soft(0, y - 17, 27, 17, 200, (176, 110, 66))
        k.tex((106, 54, 28), 20, 0.46, 0.62, 5, 235)
        k.tex((255, 251, 240), 24, 0.62, 0.74, 7, 230)
    c.curve([(-27, y - 13), (-20, y - 24), (-8, y - 30)], 2.2, WHITE)


def d_hot_choc(c, gf, px):
    edge, glass = (92, 100, 110), (214, 224, 231)
    c.ell(-4, 40, 40, 8.6, (72, 76, 84))
    c.ell(-4, 38.8, 39.4, 8, (206, 211, 218))
    c.ell(-4, 39.4, 31, 5.4, (150, 156, 165))
    for w, col in ((10, edge), (6.6, glass)):
        c.curve([(20, -12), (42, -14), (43, 14), (19, 20)], w, col)
    c.curve([(24, -13), (40, -13), (41, 6)], 1.8, WHITE)
    mug = smooth([(-34, -22), (-33, 6), (-28, 34), (-20, 40), (12, 40), (20, 34), (25, 6), (26, -22)], False)
    c.line(mug, 1.4, edge, True)
    c.poly(mug, glass)
    drink = smooth([(-29.5, -18), (-28.5, 6), (-24, 29), (-17, 33), (9, 33), (16, 29), (20.5, 6), (21.5, -18)], False)
    with c.clip(drink, (92, 44, 24)) as k:
        k.soft(-14, 8, 14, 30, 190, (142, 76, 42))
        k.soft(20, 20, 16, 34, 190, (50, 22, 12))
        k.poly(rbox(-60, -30, 120, 20, 2), (176, 112, 70))
    c.ell(-4, -20, 30, 8.4, edge)
    c.ell(-4, -20, 29, 7.6, (236, 241, 245))
    c.ell(-4, -19, 26, 6.2, (126, 68, 38))
    pinks = ((250, 178, 186), (214, 116, 136), (150, 70, 92))
    whites = ((255, 252, 246), (222, 210, 196), (146, 130, 116))
    for x, y, r, (col, lo, line) in ((-19, -25, -14, whites), (12, -25, 12, whites), (-4, -23, 4, pinks), (-11, -36, 10, pinks), (5, -36, -12, whites)):
        q = c.at(x, y, 1, r)
        q.solid(rbox(-8.6, -7, 17.2, 14.4, 4), col, lo, 4, line)
        q.ell(0, -5, 6.6, 2.2, mix(col, WHITE, 0.6))
    c.line([(-28, -10), (-24, 24)], 3.4, WHITE)
    c.line([(19, -8), (16, 14)], 1.7, (232, 214, 200))


def d_pizza(rid):
    def fn(c, gf, px):
        steel(c, 49.4, 48, 0, lip=4.6)
        pizza(c.at(0, 0.4, 0.93), components_for(rid, gf), "cooked", True)
    return fn


DISH_ART = {
    "fish_chips": d_fish_chips, "burger": d_burger, "souvlaki": d_souvlaki, "greek_salad": d_greek_salad,
    "steak_sanga": d_steak_sanga, "pasta": d_pasta, "roast_chicken": d_roast_chicken,
    "hawaiian": d_pizza("hawaiian"), "bbq_pizza": d_pizza("bbq_pizza"), "seafood_pizza": d_pizza("seafood_pizza"),
    "bowl_chips": d_bowl_chips, "seafood_basket": d_seafood_basket, "chicken_salad": d_chicken_salad, "dips": d_dips,
    "flat_white": d_flat_white, "cappuccino": d_cappuccino, "hot_choc": d_hot_choc,
}


# =============================================================== tiny sprites
# Hand-set pixels for the smallest icons: ingredients at 12 art pixels (order bubbles)
# and dishes at 18, both counting the outline that is added afterwards.
INKS = {
    "k": (33, 19, 14), "w": (255, 254, 250), "W": (222, 217, 208), "g": (174, 168, 160),
    "s": (238, 243, 247), "S": (172, 179, 188), "d": (110, 117, 127),
    "x": (255, 240, 206), "X": (228, 190, 128), "b": (246, 208, 146), "B": (205, 150, 92),
    "y": (252, 226, 142), "Y": (231, 178, 92), "o": (204, 124, 36), "O": (139, 79, 26),
    "r": (222, 60, 40), "R": (150, 28, 24), "q": (252, 142, 104), "p": (248, 186, 192), "P": (214, 128, 146),
    "h": (255, 214, 160), "m": (188, 104, 56), "n": (126, 62, 34), "N": (66, 32, 22),
    "f": (252, 218, 190), "F": (222, 164, 136),
    "l": (180, 206, 98), "e": (92, 148, 58), "E": (42, 84, 38),
    "L": (255, 236, 110), "G": (236, 190, 56), "M": (190, 130, 24),
    "u": (104, 56, 100), "U": (54, 28, 58), "v": (214, 166, 206),
    "a": (74, 142, 224), "A": (32, 74, 140), "c": (170, 212, 244), "j": (112, 104, 102), "J": (62, 56, 58), "z": (236, 96, 40), "i": (34, 116, 60),
}
_FAN = "..y....Yo. .yYo.yoYo. ..yoyyoyo. yY.yoyYo.y YyYoyoyoyY .oyYyYyYo. yyyoyYoyyY oooyyYYooo ..yYooyYo."
_STEAK = ".wwwwww... wrrrrrwww. wrqrrrrrww wrrrqrrxxw wrrrrrqrrw .wrqrrrrw. ..wrrrrw.. ...wwww..."
_SKEWER = ".......pbb ......pPPb .....pPPPR ...pR.PRR. ..pPPRR... .pPPPR.... pRPPR..... PPRR...... bPR....... bb........"
_CHOOK = "...fff..ww .fhhffffFw fhhffffF.. fhffFfffF. ffffFFffFw fffFffFFww FfffffFF.. .FFFFFF..."
_DISC = "..XxxxxX.. .XxwxxxxX. XxwxxxxxxX xwxxxxXxxX xxxXxxxxxX xxxxxxxxxX xxxxxxXxxX XxxXxxxxXX .XxxxxxXX. ..XXXXXX.."
TINY = {
    "fish": "..AA...... .Aaaaa..Aa Aaaaaaa.aA akaccccaaA wwwwcccc.a .wwwwww..A ...ww.....",
    "chips": _FAN,
    "patty": "..qqrrrr.. .qrrprrrr. qrprrrprrr rrrrprrrpR RrrrrrrrRR RRRRRRRRRR .RRRRRRRR.",
    "steak": _STEAK, "lamb": _SKEWER, "roast": _CHOOK,
    "pasta": ".yYyoyYy.. .yYyoyYy.. ..YyoyY... ..yYoYy... ..AaaaA... ..AaaaA... ..yYoYy... ..YyoyY... .yYyoyYy.. .yYyoyYy..",
    "dough": _DISC, "gf_dough": _DISC,
    "prawns": "...qqqqq.. ..qrqqrqq. .qqrqqqkq. .rqq...qq. .qqr...... .rqq...... ..qqrq.... ...qqqqrr. .....qrrRr",
    "chicken": "..mmm..... .mhnnn.... mhnnnnn... mhnnNnn... nnnNnnnN.. nnNnnnNN.. .nnnnNNx.. ..NNNN.xx. .......xxx ........x.",
    "ham": "..wwwwww.. .wppppppw. wppPPppppw wpppppPPpw .wppppppww RwwwwwwwPR wPwppppppP wpwppppPPP wwwPPPPPP.",
    "pineapple": "..e.ee.e.. ...eEe.e.. ..eEeEe... ...LLL.... ..LMLGM... .LMLGLMG.. .MLGLMGM.. .LGLMGMG.. .MLMGMGM.. ..GMGMG...",
    "bun": "..xbxbbb.. .bxbbxbxb. bbbbxbbbbB bbbbbbbbBB OBBBBBBBBO wwwwwwwwww bbbbbbbbbB .BBBBBBBB.",
    "bread": ".oooooooo. oYyyyyyyYo oyyyyyYyyo .oyyLLyyo. .oyyLLoYo. .oyYyyyyo. .oyyyyYyo. .oYyyyyYo. .oooooooo.",
    "pita": "...bbbb... .bbbObbbb. bbObbbbObb bbbbbObbbB BBbbbbbbBB bbOOOOOObb BBbbbbbbBB bbOOOOOObb BBBbbbbBBB ..BBBBBB..",
    "lettuce": "..ee.ee... .ellellee. elelxlelle ellexellee eelexlelle EllexellEe eeelxeleeE .EelxlleE. ..EexeEE.. ...Exx....",
    "tomato": "...e.e.... ..eEEee... .rrrEErrr. rqqrrrrrrr rqrrrrrrrR rrrrrrrrrR rrrrrrrrRR .rrrrrrRR. ..RRRRRR..",
    "cheese": ".......LL. .....LLLLL ...LLLLLLL .LLLLLLMMM LMMMMMMGGG GGGMMGGGGG GGGMMGGMMG GGGGGGGMMG GMGGGGGGGG MMMMMMMMMM",
    "lemon": "...LLLLL.. ..LwLLLLL. .LwLLLLLLG LLwLLLLLGG LLLLLLLGGM GLLLLLGGG. .GGGGGGM.. ..MMMM....",
    "olives": ".......E.. .uu..EE... uvuu.uuu.. uuuUuvuuU. uuUUuuuuU. .UUleeUUU. ..lLeeee.. ..eeeerE.. ..EeeeE...",
    "feta": "....ww.... ..wwwwww.. wwwwwwwwww WwwwwwwwWg WWWwwwWggg WWgWWWgggg WWWWWWgWgg WWWgWWgggg .WWWWWggg. ...WWWg...",
    "tzatziki": "......EEE. ..wwwElwE. .wwewElxE. wwwwwwEEEw dwwewwwwwd SsSSSSSSSd .SsSSSSdd. .SssSSSdd. ..SSSddd..",
    "cream": "xx........ xxxxxxx... .sxxxxS.dd .xsSSSSS.d .xssSSdS.d .xsSSSdSd. SssSSSSdd. SssSSSSdd. SssSSSSdd. .SSSSSdd..",
    "coffee": "..NnNN.... .NnNNnN... NNnNNNNn.. sSSSSSSd.. sSSSSSdJJJ SsSSSddJJJ .SSSddd... ..dddd.... ...NN.....",
    "milk": "...ssss... ...wwWW... ..wwwWWW.. .wwwwwWWW. .aaaaaAAA. .awwaaAAA. .awwaaAAA. .aaaaaAAA. .wwwwwWWW. .wwwwwWWW.",
    "choc": "...ssSS... ..sNsNSd.. .sSNSNSNd. .dddddddd. .mnnnnnnN. .mnwwwwnN. .mnwnnwnN. .mnwwwwnN. .mnnnnnnN. ..NNNNNN..",
    "cup": "..wwwwww.. .wggWWWgw. .wwwwwwwWw .wwwwwwW.w .wwwwwwWww ..wwwwWg.. ..gwwWgg.. wwwWggWwWW .WWwwwwWg.",
}
TINY_COOKED = {
    "fish": "...YYY.... .YyyYYYY.o YyyyyYYYoY YyYYYYoooY oYYYYoooYo .ooooooo.O",
    "chips": _FAN,
    "patty": "..mmnnnn.. .mnnNnnNn. mnnNnnNnnn nnNnnNnnNn nNnnNnnNnn NnnnnnnnnN NNNNNNNNNN .NNNNNNNN.",
    "steak": ".BBBBBB... BnNnnNBBB. BNnnNnnnBB BnnNnnNxxB BnNnnNnnNB .BnnNnnNB. ..BnnNnB.. ...BBBB...",
    "lamb": _SKEWER.translate(str.maketrans("pPRh", "mnNh")),
    "roast": _CHOOK.translate(str.maketrans("fFhw", "omyw")),
    "pasta": "...yyyy... .yyYYYyyY. yYyyyyYyyY yyYYYyyYyo YyYoYyYyYo yYyyyYyyoY YyYYYyyYoo .ooyyYooo. ...oooo...",
    "coffee": ".ssssssss. .sBBhBBBS. .smBBmBmS. .snnnnnnS. .snNNNNnS. .sNNNNNNS. ..sNNNNS.. ..sSSSSS.. ..ssSSSd..",
    "milk": "...www.... .wwwwwww.. wwWwwwwWw. sSSSSSSSd. .sSSSSSdSS .sSSSSSd.S .caaaaAA.S sSSSSSSdS. sSSSSSSdd. .SSSSSdd..",
}
_BOWL = " .gwwwwwwwwwwwwg. .WwwwwwwwwwwWWg. ..WwwwwwwwWWWg.. ...WWwwwwWWgg... ....gggggggg...."
SMALL = {
    "fish_chips": "............o.oo ..oYYYoo....oooo .oYyYYYYooooooO. oYYYYoYYYooooOo. ooYoooooooooOSOo sOooooooooOOSSoO "
                  "SSOOOOOOOSSSSSSs SyyOSyyOyySSLLLs SOyyOyyOyyOLwwLG yyOyyOyyOyyLwLLG OyyOyyyOyyOyLLGS yOyyOyyyOyyyOSSd "
                  ".yyOyyOyyOOyydd. ..yyOyyOyySddd.. ....SSSSSddd....",
    "burger": ".......XX....... ....xbxbXbx..... ..bbxbbxbbbxbb.. .bbbbbbbbbbbbbb. .bbbbbbbbbbbbBB. .OBBBBBBBBBBBBO. "
              "..rrrrrvwvrrrr.. .LLLLLLLLLLLLLL. .nLLnnLLLnnnLnn. .nnnnnGnnnnnnnN. .NNNNNNNNNNNNNN. eleelleeleelleel "
              ".EEeeEeeeEeeEEe. SwbbbbbbbbbbbBwS sSwBBBBBBBBBBwSd .SSSSSSSSddddd..",
    "souvlaki": ".......ll.ee.... .....ellnnmlle.. ....lenmnrnnel.. ....enmrrnmrne.. ...bwwwrwwwnwb.. ...bbwwwwwwwbb.. "
                "...bbbwwbwwbbB.. ss.xbObbwbbbB.dd sSSbbbbbbbObBSSd SSSSbbObbbbBSSSd SsSdwwwbbwwgSSSd SSSdwgwwwgwgSSSd "
                ".SsSdwwgwwgdSSd. .SSsdwgwwwgdSdd. ...SSdwwwgddd... ......SSSdd.....",
    "greek_salad": "......ll........ ...lelluUle..... ..ellwwuurrle... .lrrwwwwlrrlel.. leruUwwlwwlleel. wluulvlwwwwruUlw "
                   "wellrrvlwwluuelw wwlerrlvlelrllww gwwllellrrlelwwg" + _BOWL,
    "steak_sanga": ".......XX....... .......XB....... ..oooooXBoooo... .oYYnYYYnYYYnYo. .oYnYYYnYYYnYYo. oYnYYYnYYYnYYYYo "
                   "xxxxxxxxxxxxxxxX OOOOOOOOOOOOOOOO eleelleeleelleel .rrrrRrrrrRrrrr. mnnnnnnnnnnnnnnN nPPPPPPPPPPPPPPN "
                   "NNNNNNNNNNNNNNNN SxxxxxxxxxxxxxXd sSXXXXXXXXXXXXdd ..SSSSSSSSdddd..",
    "pasta": "......eEe....... ....yyEeEyy..... ..yyYwwewwyYy... .yYywwwwwwwyYyy. wyYwwewwwwewyYyw wyyYwwwwewwwYyyw "
             "wwyYywwwwwwyYyww gwwyyYYyyYYyywwg" + _BOWL,
    "roast_chicken": "..............ww ....mnnnn....www ..mhhnnnnnn.NBw. .mhnnnnNnnnnNB.. .nnnnNnnnnnnN... .nnnnnnnNnnNNS.. "
                     ".NnnnnNnnnNNSSs. lNNnnnnnnNNllSSs elNNNNNNNllexlSS lellerrlellexleS ellerrrrlelrrleS Slexlrrllexrrlld "
                     ".SlellexllelelSd ..SSlleelleddd.. ....SSSSSddd....",
    "bowl_chips": ".....yy..yO..... ...y.yyOyyO.yy.. ...yyOyyOyyOyyO. ..OyyOyyOyOyyOy. .yyOyyOyyOyyOyyO .OyyOyyyOyyOyyOy "
                  "yyOyyOyyOyyOyyOy SyyOyyOyyOyyyOyS sSOyyOyyOyyOyySd SsSyyOyyOyyOySSd .SsSSyyOyySSSdd. ..SSSSSSSSSddd..",
    "seafood_basket": "..oooo....LL.... .oYYYoooo.LwL... oYYooooooOLLLoo. ooooYYooooOooOO. SOooooooOOSSOOSs syyOyyOyyOSSSSSS "
                      "OyyOyyOySqqqqqSs yyOyyOySqrqqrqqd yOyqqqqSqqSSSqkd OyqrqrqqqrSSSSSd yyqqSSqqqqqSSSSd .yqrSSSqkSqqrrd. "
                      "..qqqSSSSSSSRRd. ..SSqqrrSSddd... ....SSSRRdd.....",
    "chicken_salad": "......ll........ ...lellmmmle.... ..ellmhhnnmrrl.. .lrrmhnnmlerrel. lerrlmnmlmmmleel wlelmmllmhhnnmlw "
                     "wemhhnmemhnnmelw wwlmnnmrrlmmelww gwwlleerrrlelwwg" + _BOWL,
    "dips": "...ww......uu... .sswwwws.duuvud. swwewwwsdUuvuUud swwwwewSduvuUuUd dswewwSddUuUuuUd .dSSSSd..dUuUdd. "
            "SsdddddbbdddddSs sbbbbbBbbbBbbbbd SObbbbBObbbBbObS SSbbObBbbbbBbbOd SSSbbbBbObBbbbSd .SSSbbBbbbBbbSd. "
            "..SSSBBBbBBBdd.. ....SSSSSddd....",
    "flat_white": "....wwwwwww..... ..wwmmmmmmmww... .wmmmwwmwwmmmw.. .wmmwwwwwwwmmwww wmmmwwwwwwwmmwWw WwmmmmwwwmmmwwWw "
                  ".wwmmmmwmmmwwgWg .WwwwwwwwwwwWgg. ..WwwwwwwwwWg... wwwWwwwwwwWgwww. wwwwgggggggwwwwW .WwwwwwwwwwwwWW. "
                  "...ggggggggggg..",
    "cappuccino": ".....wwwww...... ...wwmwwnwww.... ..wmwnwmwwnmw... ..wwnwmnwmwnw... .wnwmwnwnmwwmw.. .WwwnwmwwnwmwW.. "
                  ".gBWwwwwwwwWBg.. .wwgggggggggwwww .wwwwwwwwwwwWwgw .wwwwwwwwwwWWg.w .wwwwwwwwwwWWgww ..wwwwwwwwWWgw.. "
                  "..gWwwwwwwWgg... wwwwwggggggwwwwW .WwwwwwwwwwwwWW. ...gggggggggg...",
    "hot_choc": "....ww.pp....... ...wwwWpppww.... ..swwWWpPPwWs... ..snWWnpPnWWS... ..snnnnnnnnnS... ..smnnnnnnnNSsss "
                "..smnnnnnnnNS..S ..smnnnnnnnNS..S ..smnnnnnnnNS..S ..smnnnnnnNNS.sS ..smnnnnnnNNSsS. ..ssnnnnnNNSS... "
                "...sSNNNNNSS.... .SsssSSSSSSSSd.. ..SSSSSSSddd....",
}
# topping stamps for the 18 pixel pizzas, and where they go
STAMPS = {"ham": "pp pP", "pineapple": "LL LM", "chicken": "xxx .xW", "prawns": "qq. .rq qq.", "lemon": "LLL LwL LLL"}
STAMP_AT = [(7, 7), (4, 4), (10, 4), (4, 10), (10, 10), (7, 2), (2, 7), (12, 7), (7, 12)]
GF_BADGE = "iiiiiiiii iwwwiwwwi iwiiiwiii iwiwiwwii iwiwiwiii iwwwiwiii iiiiiiiii"


def _sprite(art, inks=INKS):
    rows = art.split()
    out = pygame.Surface((len(rows[0]), len(rows)), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                out.set_at((x, y), inks[ch])
    return out


def _framed(img, n):
    """Centre a sprite in an n x n box and outline it."""
    out = pygame.Surface((n, n), pygame.SRCALPHA)
    img = pixel.outline(img, OUTLINE)
    out.blit(img, ((n - img.get_width()) // 2, (n - img.get_height()) // 2))
    return out


def _tiny_item(kind, state):
    art = TINY_COOKED[kind] if kind in TINY_COOKED and state != "raw" else TINY[kind]
    if state != "burnt":
        inks = INKS if state == "cooked" or kind != "chips" else {**INKS, "y": (255, 246, 216), "Y": (238, 220, 168), "o": (196, 172, 116)}
        return _sprite(art, inks)
    inks = {ch: INKS["j"] if sum(c) > 560 else INKS["J"] if sum(c) > 300 else (40, 34, 36) for ch, c in INKS.items()}
    img = _sprite(art, inks)
    for x, y in ((3, 3), (4, 4), (6, 2)):
        img.set_at((x, min(y, img.get_height() - 1)), INKS["z"])
    return img


def _small_pizza(recipe_id):
    """16 pixel pizza on its pan: browned cheese with big readable toppings."""
    out = _sprite(" ".join(["." * 16] * 16))
    for y in range(16):
        for x in range(16):
            dx, dy = x - 7.5, y - 7.5
            r = math.hypot(dx, dy)
            if r > 8.1:
                continue
            if r > 7.0:
                ch = "s" if dx + dy < -4 else "d" if dx + dy > 6 else "S"
            elif r > 5.7:
                ch = "O" if (x * 5 + y * 3) % 7 == 0 else "o" if dx + dy > 0 else "Y"
            else:
                ch = "YoYyYYrYoYY"[(x * 7 + y * 4 + x * y) % 11]
            out.set_at((x, y), INKS[ch])
    tops = [t for t in RECIPES[recipe_id][2] if t in STAMPS]
    for i, (x, y) in enumerate(STAMP_AT):
        out.blit(_sprite(STAMPS[tops[i % len(tops)] if i % 4 != 3 else tops[0]]), (x, y))
    for x, y in ((6, 5), (9, 9), (5, 11), (11, 7)):
        if "chicken" not in tops:
            out.set_at((x, y), INKS["e"])
    if "chicken" in tops:
        for x in range(2, 14):
            for y0 in (5, 9, 13):
                y = y0 - x // 4
                if math.hypot(x - 7.5, y - 7.5) < 5.8 and x % 6 != 5:
                    out.set_at((x, y), INKS["N"])
    return out


def _add_badge(img, centre=False):
    tag = pixel.outline(_sprite(GF_BADGE), WHITE)
    if img.get_width() >= 56:
        tag = pygame.transform.scale(_sprite(GF_BADGE), (18, 14))
        tag = pixel.outline(tag, WHITE)
    w, h = img.get_width() - tag.get_width(), img.get_height() - tag.get_height()
    img.blit(tag, (w // 2, h // 2) if centre else (w, h))
    return img


# ====================================================================== output
_BAYER = [(b - 7.5) / 7.5 for b in (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)]


def _paint(n, m, draw, dither=0):
    """n x m art pixels painted by draw(canvas), whose units are art pixels centred on 0, 0."""
    ap = 6 if max(n, m) <= 32 else 4
    big = pygame.Surface((n * ap, m * ap), pygame.SRCALPHA)
    draw(Canvas(big, (ap, 0, 0, ap), (n * ap / 2, m * ap / 2), ap))
    lo = pygame.image.tostring(pygame.transform.smoothscale(big.premul_alpha(), (n, m)), "RGBA")
    nudge = [round(b * dither) for b in _BAYER]
    out = []
    for i, (r, g, b, a) in enumerate(zip(lo[::4], lo[1::4], lo[2::4], lo[3::4])):
        if a < 120:
            out.append(b"\0\0\0\0")
            continue
        d = nudge[i // n % 4 * 4 + i % n % 4]
        out.append(pixel.nearest(*(min(255, max(0, v * 255 // a + d)) for v in (r, g, b))))
    return pygame.image.frombuffer(b"".join(out), (n, m), "RGBA").copy()


def _cached(key, make):
    img = _cache.get(key)
    if img is None:
        img = _cache[key] = make()
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    else:
        _cache.move_to_end(key)
    return img


def _blit(surf, img, cx, cy):
    surf.blit(img, (pixel.snap(cx - img.get_width() / 2), pixel.snap(cy - img.get_height() / 2)))


def _key(item):
    return (item.kind, item.state, tuple(getattr(item, "toppings", None) or ()))


def _food(kind, state, toppings, n):
    """Outlined, un-enlarged sprite of an item in an n x n box."""
    if n <= 14 and kind in TINY:
        img = _framed(_tiny_item(kind, state), n)
        return _add_badge(img, True) if kind == "gf_dough" else img

    def draw(c):
        c = c.at(0, 0, (n - 2) / 100)
        if kind == "pizza":
            pizza(c, toppings, state)
        elif kind in ING_ART:
            ING_ART[kind](c.at(*FIT.get(kind, (0, 0, 1))), state)
    img = pixel.outline(_paint(n - 2, n - 2, draw, 5 if n > 30 else 0), OUTLINE)
    if kind == "gf_dough" or "gf_dough" in toppings:
        _add_badge(img, kind == "gf_dough")
    return img


def _dish(recipe_id, gf, n):
    if n <= 22:
        img = _framed(_sprite(SMALL[recipe_id]) if recipe_id in SMALL else _small_pizza(recipe_id), n)
    else:
        img = pixel.outline(_paint(n - 2, n - 2, lambda c: DISH_ART[recipe_id](c.at(0, 0, (n - 2) / 100), gf, n),
                                   5 if n > 30 else 0), OUTLINE)
    return _add_badge(img) if gf else img


def _art_size(size):
    return max(8, int(round(size / PX)))


def _draw_kind(surf, kind, state, toppings, cx, cy, size):
    n = _art_size(size)
    _blit(surf, _cached((kind, state, toppings, n), lambda: pixel.enlarge(_food(kind, state, toppings, n))), cx, cy)


def draw_item(surf, item, cx, cy, size):
    _draw_kind(surf, *_key(item), cx, cy, size)


def draw_ingredient(surf, ing_id, state, cx, cy, size):
    _draw_kind(surf, ing_id, state, (), cx, cy, size)


def draw_dish(surf, recipe_id, gf, cx, cy, size):
    n, gf = _art_size(size), bool(gf)
    _blit(surf, _cached(("dish", recipe_id, gf, n), lambda: pixel.enlarge(_dish(recipe_id, gf, n))), cx, cy)


def _finished(keys):
    """Recipe id when these are exactly the cooked parts of a non-pizza dish."""
    kinds = sorted(k[0] for k in keys)
    for rid, rec in RECIPES.items():
        if not rec[4] and kinds == sorted(rec[2]):
            if all(st == "cooked" or not INGREDIENTS[k][1] for k, st, _ in keys):
                return rid
    return None


def _platter(w, h, lip=5):
    return pixel.outline(_paint(w - 2, h - 2, lambda c: steel(c, w / 2 - 1, h / 2 - 1.4, 0, h / 46, 0.74 if w > h else 1, lip), 5),
                         OUTLINE)


def _part(make, *args):
    """Un-enlarged sprites are cached too, so adding one item to a board redraws only that item."""
    return _cached((make.__name__, *args), lambda: make(*args))


def _board(keys, w, h):
    """Board contents in art pixels."""
    out = pygame.Surface((w, h), pygame.SRCALPHA)

    def put(img, cx, cy=0.0):
        out.blit(img, (round(w / 2 + cx - img.get_width() / 2), round(h / 2 + cy - img.get_height() / 2)))
    done = _finished(keys)
    if done:
        put(_part(_dish, done, False, h), 0)
        return out
    base = next((i for i, k in enumerate(keys) if k[0] in DOUGHS), None)
    n = len(keys)
    if base is not None:
        # pizza being built: the pizza itself, then a steel saucer for each topping on it
        rest = keys[:base] + keys[base + 1:]
        size = h - 2
        tops = tuple(k[0] for k in rest if k[0] in ING_ART and not INGREDIENTS[k[0]][1] and k[0] not in DOUGHS)
        step = min(24.0 * h / 45, (w - size - 6) / (n - 1)) if rest else 0
        x = -(size + (n - 1) * step + (3 if rest else 0)) / 2 + size / 2
        put(_part(_food, "pizza", "raw", (keys[base][0],) + tops, size) if tops else _food(keys[base][0], "raw", (), size), x)
        x += size / 2 + 3 + step / 2
        d = max(8, int(min(step - 1, h * 0.52)))
        for kind, st, tp in rest:
            put(_part(_platter, d, d, 3), x)
            put(_part(_food, kind, st, tp, max(8, int(d * 0.8))), x)
            x += step
        return out
    size = min(h * 0.86, (w - 12) / n * 1.1)
    step = min(size * 1.02, (w - 12 - size) / (n - 1)) if n > 1 else 0
    need = step * (n - 1) + size + 12
    put(_part(_platter, next(int(v) for v in (h * 1.9, h * 2.5, w) if v >= min(need, w) or v == w), h), 0)
    for i, (kind, st, tp) in enumerate(keys):
        put(_part(_food, kind, st, tp, int(min(h - 2, size * 1.1) if kind == "pizza" else size)), (i - (n - 1) / 2) * step)
    return out


def draw_board_items(surf, items, rect):
    if not items:
        return
    x, y, w, h = (int(v) for v in rect)
    keys = tuple(_key(it) for it in items)
    img = _cached(("board", keys, w, h), lambda: pixel.enlarge(_board(keys, w // PX, h // PX)))
    _blit(surf, img, x + w / 2, y + h / 2)
