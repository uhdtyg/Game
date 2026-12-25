"""Scene art: dining room, foreshore view, staff, customers, kitchen and the title street.

The look follows George's as it stands on the Great Ocean Road: charcoal gabled front with a
tartan valance and pine tables behind a glass rail; inside, the black pizza counter with its
menu boards and price discs, the moustached chef statue, white brick and black bi-folds.

Everything is painted from code on supersampled canvases with real light and perspective,
turned into pixel art once (see pixel.py), touched up by hand at pixel level and cached.
A frame is then only plain blits on the pixel grid.
"""
import math
import os
import random
from collections import OrderedDict
from types import SimpleNamespace

import pygame

from . import data
from .pixel import PX, Tiled, enlarge, nearest, outline, pixelate, snap

W, H = data.W, data.H
PM = pygame.BLEND_PREMULTIPLIED
ADD = pygame.BLEND_RGB_ADD
TAU = math.tau

CREAM = (250, 240, 218)
INK = (46, 42, 52)
STEEL = (196, 206, 210)
STEEL_L = (228, 234, 236)


# ------------------------------------------------------------------ helpers
def mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def dark(c, k=0.18):
    return mix(c, (30, 22, 50), k)


def light(c, k=0.25):
    return mix(c, (255, 252, 240), k)


def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def _conv(s, alpha=True):
    if pygame.display.get_init() and pygame.display.get_surface():
        return s.convert_alpha() if alpha else s.convert()
    return s


def smooth(pts, closed=True, n=8):
    """Catmull-Rom curve through pts."""
    m, out = len(pts), []
    for i in range(m if closed else m - 1):
        if closed:
            p = [pts[(i + k) % m] for k in (-1, 0, 1, 2)]
        else:
            p = [pts[min(m - 1, max(0, i + k))] for k in (-1, 0, 1, 2)]
        for j in range(n):
            t = j / n
            out.append(tuple(0.5 * (2 * p[1][a] + (p[2][a] - p[0][a]) * t
                       + (2 * p[0][a] - 5 * p[1][a] + 4 * p[2][a] - p[3][a]) * t * t
                       + (3 * p[1][a] - p[0][a] - 3 * p[2][a] + p[3][a]) * t ** 3) for a in (0, 1)))
    if not closed:
        out.append(pts[-1])
    return out


class Canvas:
    """Supersampled canvas in design coordinates; (ox, oy) is its top-left corner."""

    def __init__(self, w, h, ox=0, oy=0, s=2, bg=None):
        self.w, self.h, self.ox, self.oy, self.s, self.bg = w, h, ox, oy, s, bg
        self.surf = pygame.Surface((int(w * s), int(h * s)), pygame.SRCALPHA)
        if bg:
            self.surf.fill(bg)

    def _pt(self, p):
        return ((p[0] - self.ox) * self.s, (p[1] - self.oy) * self.s)

    def _go(self, c, x0, y0, x1, y1, fn):
        """fn(surface, dx, dy, colour); translucent colours are blended properly."""
        if len(c) < 4 or c[3] >= 255:
            fn(self.surf, 0, 0, c[:3])
            return
        r = pygame.Rect(int(x0) - 2, int(y0) - 2, int(x1 - x0) + 5, int(y1 - y0) + 5)
        r = r.clip(self.surf.get_rect())
        if r.w < 1 or r.h < 1:
            return
        tmp = pygame.Surface(r.size, pygame.SRCALPHA)
        fn(tmp, -r.x, -r.y, c[:3])
        tmp.set_alpha(c[3])
        self.surf.blit(tmp, r.topleft)

    def rect(self, x, y, w, h, c, r=0, tl=None, tr=None, bl=None, br=None):
        (X, Y), s = self._pt((x, y)), self.s
        ww, hh = max(1, round(w * s)), max(1, round(h * s))
        rad = [int((r if v is None else v) * s) for v in (tl, tr, bl, br)]
        self._go(c, X, Y, X + ww, Y + hh, lambda f, dx, dy, k: pygame.draw.rect(
            f, k, (round(X) + dx, round(Y) + dy, ww, hh), 0, -1, *rad))

    def frame(self, x, y, w, h, c, t=2, r=0):
        (X, Y), s = self._pt((x, y)), self.s
        self._go(c, X, Y, X + w * s, Y + h * s, lambda f, dx, dy, k: pygame.draw.rect(
            f, k, (round(X) + dx, round(Y) + dy, round(w * s), round(h * s)), max(1, round(t * s)), int(r * s)))

    def ell(self, cx, cy, rx, ry, c, t=0):
        (X, Y), s = self._pt((cx - rx, cy - ry)), self.s
        ww, hh = max(1, round(rx * 2 * s)), max(1, round(ry * 2 * s))
        self._go(c, X, Y, X + ww, Y + hh, lambda f, dx, dy, k: pygame.draw.ellipse(
            f, k, (round(X) + dx, round(Y) + dy, ww, hh), round(t * s)))

    def circ(self, cx, cy, r, c, t=0):
        self.ell(cx, cy, r, r, c, t)

    def poly(self, pts, c, curve=False):
        p = [self._pt(q) for q in (smooth(pts) if curve else pts)]
        xs, ys = [q[0] for q in p], [q[1] for q in p]
        self._go(c, min(xs), min(ys), max(xs), max(ys), lambda f, dx, dy, k: pygame.draw.polygon(
            f, k, [(a + dx, b + dy) for a, b in p]))

    def line(self, pts, c, w=2, curve=False):
        """Round-capped, round-jointed stroke."""
        p = [self._pt(q) for q in (smooth(pts, False) if curve else pts)]
        r = w * self.s / 2
        xs, ys = [q[0] for q in p], [q[1] for q in p]

        def fn(f, dx, dy, k):
            for a, b in zip(p, p[1:]):
                d = math.hypot(b[0] - a[0], b[1] - a[1])
                if d > 0:
                    nx, ny = -(b[1] - a[1]) / d * r, (b[0] - a[0]) / d * r
                    pygame.draw.polygon(f, k, [(a[0] + nx + dx, a[1] + ny + dy), (b[0] + nx + dx, b[1] + ny + dy),
                                               (b[0] - nx + dx, b[1] - ny + dy), (a[0] - nx + dx, a[1] - ny + dy)])
            for a in p:
                pygame.draw.circle(f, k, (a[0] + dx, a[1] + dy), r)
        self._go(c, min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r, fn)

    def arc(self, cx, cy, rx, ry, a0, a1, c, w=2):
        """Angles in degrees, clockwise on screen from the right."""
        n = 14
        self.line([(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                    cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)], c, w)

    def grad(self, x, y, w, h, top, bot, r=0):
        g = pygame.Surface((1, 2), pygame.SRCALPHA)
        g.set_at((0, 0), top)
        g.set_at((0, 1), bot)
        size = (round(w * self.s), round(h * self.s))
        big = pygame.transform.smoothscale(g, size)
        if r:
            m = pygame.Surface(size, pygame.SRCALPHA)
            pygame.draw.rect(m, (255,) * 4, m.get_rect(), 0, int(r * self.s))
            big.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.surf.blit(big, [round(v) for v in self._pt((x, y))])

    def shadow(self, x, y, w, h, alpha=70, blur=8, r=8, col=(24, 18, 40)):
        """Soft drop shadow of a rounded rect."""
        pw, ph = int(w + blur * 4), int(h + blur * 4)
        q = max(1.0, blur / 2)
        t = pygame.Surface((pw, ph), pygame.SRCALPHA)
        t.fill((*col, 0))
        pygame.draw.rect(t, (*col, alpha), (blur * 2, blur * 2, int(w), int(h)), 0, int(r))
        t = pygame.transform.smoothscale(t, (max(2, int(pw / q)), max(2, int(ph / q))))
        t = pygame.transform.smoothscale(t, (int(pw * self.s), int(ph * self.s)))
        self.surf.blit(t, self._pt((x - blur * 2, y - blur * 2)))

    def masked(self, shape, paint):
        """Run paint(canvas) but keep it only where shape(canvas) drew."""
        a, b = (Canvas(self.w, self.h, self.ox, self.oy, self.s) for _ in range(2))
        shape(a)
        paint(b)
        a.surf.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        b.surf.blit(a.surf, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.surf.blit(b.surf, (0, 0))

    def done(self, k=1):
        """Finished picture, k times design size: opaque, or with premultiplied alpha."""
        size = (int(self.w * k), int(self.h * k))
        if self.bg:
            return _conv(pygame.transform.smoothscale(self.surf, size), False)
        return _conv(pygame.transform.smoothscale(self.surf.premul_alpha(), size))


class Zoom(Canvas):
    """Canvas over the same pixels as `cv`, scaled by k about the design point (px, py)."""

    def __init__(self, cv, k, px, py):
        self.surf, self.w, self.h, self.bg, self.s = cv.surf, cv.w, cv.h, None, cv.s * k
        self.ox = px - (px - cv.ox) / k
        self.oy = py - (py - cv.oy) / k


_fonts = {}
_cache = {}


def cached(key, fn):
    s = _cache.get(key)
    if s is None:
        s = _cache[key] = fn()
    return s


def blit(dst, src, pos):
    dst.blit(src, pos, special_flags=PM)


# ----------------------------------------------------------------- pixel art
def _pix(s, dither=0, cutoff=110):
    """Un-enlarged pixel art from a finished canvas (opaque, or premultiplied alpha)."""
    if not s.get_flags() & pygame.SRCALPHA:
        return pixelate(s, dither, small=True)
    w, h = (s.get_width() + 1) // PX, (s.get_height() + 1) // PX
    lo = pygame.transform.smoothscale(s, (w, h))
    back = pygame.Surface((w, h), 0, 32)
    for k in (6, 2.5):              # bleed colours outwards so soft edges do not go dark
        b = _blur(lo, k)
        for _ in range(7):
            blit(back, b, (0, 0))
    blit(back, lo, (0, 0))
    out = _conv(pixelate(enlarge(back), dither, small=True))
    out.blit(_stencil(lo, cutoff), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def _stencil(s, cutoff=110):
    """White where s is solid, clear elsewhere."""
    return pygame.mask.from_surface(s, cutoff).to_surface(setcolor=(255,) * 4, unsetcolor=(0, 0, 0, 0))


def dots(s, col, pts):
    """Deliberate single art pixels."""
    for x, y in pts:
        s.set_at((int(x), int(y)), col)


def letters(s, txt, cx, cy, col, face="tiny5", size=8, gap=0):
    """Aliased lettering on an un-enlarged surface, centred on its capitals."""
    key = (face, size)
    if key not in _fonts:
        if not pygame.font.get_init():
            pygame.font.init()
        _fonts[key] = pygame.font.Font(face and os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", face + ".ttf"), size)
    imgs = [_fonts[key].render(c, False, col) for c in txt]
    cap = pygame.mask.from_surface(_fonts[key].render("H", False, col)).get_bounding_rects()[0]
    x = round(cx - (sum(i.get_width() for i in imgs) + gap * (len(txt) - 1)) / 2)
    for img in imgs:
        s.blit(img, (x, round(cy - cap.h / 2) - cap.y))
        x += img.get_width() + gap


def art(key, fn):
    """Cached, enlarged picture; fn returns un-enlarged pixel art."""
    return cached(key, lambda: _conv(enlarge(fn())))


def show(surf, img, x, y):
    surf.blit(img, (snap(x), snap(y)))


# ----------------------------------------------------- textures and lighting
def _grey(buf, w, h):
    """Surface from one byte per pixel."""
    b = bytearray(w * h * 3)
    b[0::3] = b[1::3] = b[2::3] = buf
    return pygame.image.frombuffer(bytes(b), (w, h), "RGB")


def _bytes(s):
    return pygame.image.tobytes(s, "RGB")[::3]


def _lut(f):
    return bytes(int(max(0, min(255, f(i)))) for i in range(256))


def _noise(w, h, cx, cy, seed):
    """Smooth grey noise with cells of cx by cy pixels."""
    a, b = max(2, int(w / cx) + 2), max(2, int(h / cy) + 2)
    return pygame.transform.smoothscale(_grey(random.Random(seed).randbytes(a * b), a, b), (w, h))


def _fractal(w, h, cell, seed, octaves=5):
    out = _noise(w, h, cell * 1.6, cell, seed)
    for i in range(1, octaves):
        n = _noise(w, h, max(1, cell * 1.6 / 2 ** i), max(1, cell / 2 ** i), seed + i)
        n.set_alpha(96)
        out.blit(n, (0, 0))
    return out


def _blur(s, k):
    w, h = s.get_size()
    t = pygame.transform.smoothscale(s, (max(2, int(w / k)), max(2, int(h / k))))
    return pygame.transform.smoothscale(t, (w, h))


def _volume(s, off=(-7, -5), blur=9, shade=(172, 164, 168), glow=(30, 26, 20)):
    """Shade a premultiplied sprite as if lit from the upper left, so flat shapes read as solid."""
    sil = s.copy()
    sil.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    sil = sil.premul_alpha()
    soft = _blur(sil, blur)
    m = pygame.Surface(s.get_size())
    m.fill(shade)
    blit(m, soft, off)
    s.blit(m, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    rim = pygame.Surface(s.get_size())
    rim.fill(glow)
    black = soft.copy()
    black.fill((0, 0, 0), special_flags=pygame.BLEND_RGB_MULT)
    blit(rim, black, (4, 4))
    rim.blit(sil, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    s.blit(rim, (0, 0), special_flags=ADD)
    # Keep colour <= alpha: later premultiplied blits wrap round in the browser build otherwise.
    s.blit(sil, (0, 0), special_flags=pygame.BLEND_RGB_MIN)
    return s


def grain(cv, x, y, w, h, amt=26, cx=2, cy=2, seed=1, base=255):
    """Multiply a noise texture (cells in design pixels) into a region of a canvas."""
    r = pygame.Rect(int((x - cv.ox) * cv.s), int((y - cv.oy) * cv.s), int(w * cv.s), int(h * cv.s)).clip(cv.surf.get_rect())
    if r.w < 2 or r.h < 2:
        return
    n = _noise(r.w, r.h, max(1, cx * cv.s), max(1, cy * cv.s), seed)
    n = _grey(_bytes(n).translate(_lut(lambda i: base - amt * (1 - i / 255))), r.w, r.h)
    cv.surf.blit(n, r.topleft, special_flags=pygame.BLEND_RGB_MULT)


def soft(cv, blur, paint):
    """Paint on a separate layer, blur it by `blur` design pixels and lay it on the canvas."""
    c = Canvas(cv.w, cv.h, cv.ox, cv.oy, cv.s / 4)
    paint(c)
    s = _blur(c.surf.premul_alpha(), max(1.01, blur * c.s))
    # laid over a straight-alpha canvas, so it has to be opaque underneath
    cv.surf.blit(pygame.transform.smoothscale(s, cv.surf.get_size()), (0, 0), special_flags=PM)


def _glow(r, col):
    """Additive radial glow."""
    def make():
        s = pygame.Surface((r * 2, r * 2))
        for i in range(r, 0, -1):
            pygame.draw.circle(s, mix((0, 0, 0), col, (1 - i / r) ** 2), (r, r), i)
        return _conv(s, False)
    return cached(("glow", r, col), make)


def glow(dst, x, y, r, col):
    dst.blit(_glow(r, tuple(int(v) for v in col)), (x - r, y - r), special_flags=ADD)


def _clouds(w, h, blobs, seed, cell=60, lit=(255, 255, 255), shade=(176, 190, 212), full=1.0):
    """Cumulus bank: blurred blobs broken up by fractal noise, bright on top and grey beneath."""
    den = pygame.Surface((w, h))
    for x, y, rx, ry, v in blobs:
        b = pygame.Surface((int(rx * 2), int(ry * 2)))
        pygame.draw.ellipse(b, (v, v, v), b.get_rect().inflate(-int(rx * 0.5), -int(ry * 0.5)))
        den.blit(_blur(b, max(3, min(rx, ry) / 3.2)), (x - rx, y - ry), special_flags=ADD)
    n = _bytes(_fractal(w, h, cell, seed, 4)).translate(_lut(lambda i: (i - 74) * 0.95))
    n = _grey(n, w, h)
    den.blit(n, (0, 0), special_flags=ADD)
    a = _bytes(den).translate(_lut(lambda i: 250 * full * _ease((i - 122) / 46)))
    thick = pygame.Surface((w, h))
    thick.blit(_blur(den, 3), (3, max(5, cell // 6)))
    sh = _bytes(thick)
    out = bytearray(w * h * 4)
    for c in range(3):
        out[c::4] = sh.translate(_lut(lambda i, c=c: lit[c] + (shade[c] - lit[c]) * _ease((i - 150) / 105)))
    out[3::4] = a
    return _conv(pygame.image.frombuffer(bytes(out), (w, h), "RGBA").premul_alpha())


def _ease(k):
    k = clamp(k)
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------- shared set pieces
def _bricks(cv, x, y, w, h, bw=19, bh=6.4, seed=3, base=(232, 231, 227)):
    """White-painted brickwork."""
    rnd = random.Random(seed)
    cv.rect(x, y, w, h, mix(base, (150, 150, 152), 0.34))
    row, yy = 0, y
    while yy < y + h:
        xx = x - (bw / 2 if row % 2 else 0)
        while xx < x + w:
            a, b = max(x, xx + 0.5), min(x + w, xx + bw - 0.6)
            hh = min(bh - 1, y + h - yy)
            if b - a > 1 and hh > 0.5:
                c = mix(base, rnd.choice([(255, 255, 253), (206, 204, 200), (222, 218, 210)]), rnd.random() * 0.6)
                cv.rect(a, yy, b - a, hh, c, 0.8)
                cv.rect(a, yy, b - a, 0.8, light(c, 0.5))
            xx += bw
        yy += bh
        row += 1


def _framed(cv, x, y, w, h, seed):
    """Small framed black-and-white photograph."""
    rnd = random.Random(seed)
    cv.rect(x + 1.2, y + 1.8, w, h, (40, 40, 46, 70), 1)
    cv.rect(x, y, w, h, (28, 28, 31))
    cv.rect(x + 1.4, y + 1.4, w - 2.8, h - 2.8, (244, 243, 240))
    a, b, c, d = x + 3.2, y + 3.2, w - 6.4, h - 6.4
    cv.grad(a, b, c, d, (206, 206, 206, 255), (142, 142, 144, 255))
    k = rnd.randrange(3)
    cv.rect(a, b + d * 0.62, c, d * 0.38, (92, 92, 95))
    if k == 0:              # fishing boat
        cv.poly([(a + c * 0.2, b + d * 0.55), (a + c * 0.85, b + d * 0.55), (a + c * 0.72, b + d * 0.76), (a + c * 0.3, b + d * 0.76)], (48, 48, 51))
        cv.line([(a + c * 0.5, b + d * 0.55), (a + c * 0.5, b + d * 0.15)], (48, 48, 51), 0.8)
    elif k == 1:            # people outside the shop
        for i in range(3):
            q = a + c * (0.25 + 0.25 * i)
            cv.circ(q, b + d * 0.36, c * 0.07, (70, 70, 72))
            cv.rect(q - c * 0.08, b + d * 0.44, c * 0.16, d * 0.42, (54, 54, 58), 1)
    else:                   # hills over the bay
        cv.poly([(a, b + d * 0.62), (a, b + d * 0.35), (a + c * 0.4, b + d * 0.28), (a + c, b + d * 0.62)], (104, 104, 108))


def _brush(cv, strokes, x, y, k, col, w=1.0, slant=0.28):
    """Script lettering: strokes in letter units, thick on the way down and thin on the way up."""
    for st in strokes:
        pts = smooth(st, False, 26)
        for a, b in zip(pts, pts[1:]):
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
            down = clamp((b[1] - a[1]) / d * 0.75 + 0.25)
            for q in (0, 0.5):
                px, py = a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q
                cv.circ(x + (px - py * slant) * k, y + py * k, (0.55 + 1.05 * down) * k * w, col)


GEORGE_SCRIPT = [
    [(15, -17), (13, -21), (7, -21), (1.5, -14), (1, -6), (4, -1), (9, -2), (13, -7), (14.5, -11)],
    [(8, -11), (14.5, -11), (17, -11)], [(14.5, -11), (13, -2), (10, 6), (5, 9), (1, 7), (4, 3), (12, 0), (19, -4)],
    [(19, -4), (23, -6.5), (24.5, -9.5), (22.5, -11), (20, -7.5), (20, -2.5), (23, 0), (27, -2), (30, -6)],
    [(35, -10.5), (31, -9), (29.8, -4), (31.5, -0.3), (35, -1), (37.2, -6), (35, -10.5), (38, -8.5), (42, -9.5)],
    [(42, -11), (43.5, -9), (42.5, 0)], [(42.8, -4), (45, -9), (48, -11), (50, -9)],
    [(59, -9.5), (55.5, -11), (51.5, -7), (51.5, -1.5), (55, -0.5), (58.5, -6), (59.5, -11)],
    [(59.5, -11), (58.5, -2), (56.5, 6), (52.5, 9), (49.5, 7), (53, 3), (60, 0), (65, -4)],
    [(65, -4), (69, -6.5), (70.5, -9.5), (68.5, -11), (66, -7.5), (66, -2.5), (69.5, 0), (74, -2), (79, -7)],
]


def _emblem(cv, x, y, k, a=(248, 248, 246), b=(150, 152, 156)):
    """The curly lower-case g etched on the balustrade: two bowls and an ear, half white, half grey."""
    out = Canvas(cv.w, cv.h, cv.ox, cv.oy, cv.s)
    upper = [(-15, -10), (-13, -19), (-5, -21), (1, -14), (0, -5), (-6, 0), (-12, -2)]
    out.poly([(x + p * k, y + q * k) for p, q in upper], a, True)
    out.poly([(x + p * k, y + q * k) for p, q in ((-10, -11), (-8, -16), (-4, -16), (-3, -10), (-6, -5), (-9, -6))], (30, 32, 36), True)
    ear = [(1, -13), (5, -21), (13, -21), (15, -13), (9, -9), (11, -13), (8, -16), (4, -12), (4, -2), (0, 5), (-3, 1)]
    out.poly([(x + p * k, y + q * k) for p, q in ear], b, True)
    out.poly([(x + p * k, y + q * k) for p, q in ((-6, 0), (0, 4), (9, 5), (11, 12), (4, 20), (-7, 20), (-13, 14), (-10, 8), (-5, 6))], a, True)
    out.poly([(x + p * k, y + q * k) for p, q in ((-5, 9), (3, 9), (6, 12), (1, 16.5), (-6, 16), (-8, 12.5))], (30, 32, 36), True)
    out.poly([(x + p * k, y + q * k) for p, q in ((11, 8), (11.6, 13), (4, 20.6), (-6, 20.8), (3, 18.4), (8.4, 13))], b, True)
    cv.surf.blit(out.surf, (0, 0))


def _cypress(cv, cx, base, w, h, seed, n=300):
    """Wide round Monterey cypress: forked trunk under a dome of lit leaf clumps."""
    rnd = random.Random(seed)
    trunk = (78, 64, 52)
    cv.line([(cx, base), (cx - w * 0.01, base - h * 0.3)], trunk, max(1.5, w * 0.05))
    for d in (-0.26, -0.12, 0.1, 0.25):
        cv.line([(cx, base - h * 0.14), (cx + d * w, base - h * 0.42)], trunk, max(1, w * 0.024))
    top, mid = base - h, base - h * 0.55
    clumps = []
    for _ in range(n):
        a, r = rnd.uniform(0, TAU), math.sqrt(rnd.random())
        x, y = math.cos(a) * r, math.sin(a) * r
        if y > 0.45 - 0.35 * abs(x):
            y *= 0.55
        clumps.append((x, y, rnd.random()))
    clumps.sort(key=lambda p: -p[1] + p[2] * 0.35)
    cv.ell(cx, mid - h * 0.02, w * 0.46, h * 0.36, (44, 60, 34))
    for x, y, q in clumps:
        lit = clamp(0.42 - 0.42 * y - 0.26 * x + (q - 0.5) * 0.5)
        c = mix((52, 72, 38), (164, 172, 84), lit)
        px, py, r = cx + x * w * 0.47, mid + y * (mid - top) * 0.92, w * (0.035 + 0.03 * q)
        cv.ell(px, py, r * 1.2, r * 0.85, dark(c, 0.3))
        cv.ell(px - r * 0.2, py - r * 0.25, r, r * 0.66, c)
        cv.ell(px - r * 0.45, py - r * 0.45, r * 0.42, r * 0.28, light(c, 0.18))


CARS = {        # body outline, glasshouse and wheels on a 176 x 66 grid
    "ute": ([(6, 36), (62, 35), (64, 32), (76, 12), (86, 9), (108, 9), (118, 13), (132, 30), (158, 34), (168, 40), (170, 54), (6, 54)],
            [[(74, 30), (83, 14), (95, 13), (95, 30)], [(99, 30), (99, 13), (109, 14), (122, 30)]], (36, 140)),
    "hatch": ([(8, 34), (16, 26), (34, 12), (54, 6), (92, 6), (110, 11), (132, 28), (158, 32), (168, 40), (170, 54), (8, 54), (6, 44)],
              [[(24, 28), (38, 15), (54, 10), (70, 10), (70, 28)], [(75, 28), (75, 10), (92, 10), (106, 14), (122, 28)]], (38, 138)),
    "van": ([(6, 14), (12, 2), (118, 1), (134, 7), (152, 28), (168, 35), (171, 54), (6, 54)],
            [[(16, 24), (16, 8), (50, 7), (50, 24)], [(55, 24), (55, 7), (92, 7), (92, 24)], [(98, 25), (98, 8), (120, 8), (138, 25)]], (36, 138)),
}


def _paint_car(kind, c, w):
    """Side view of a car, w design pixels long, facing right."""
    k = w / 176
    body, glass, wheels = CARS[kind]
    cv = Canvas(w, int(68 * k))

    def q(pts):
        return [(x * k, y * k) for x, y in pts]
    cv.ell(88 * k, 62.5 * k, 84 * k, 3.6 * k, (20, 20, 26, 190))

    def paint(p):
        p.grad(0, 0, w, 36 * k, (*light(c, 0.35), 255), (*c, 255))
        p.grad(0, 35 * k, w, 22 * k, (*light(c, 0.12), 255), (*dark(c, 0.42), 255))
        p.rect(0, 33 * k, w, 2 * k, light(c, 0.55))
        p.rect(0, 49 * k, w, 8 * k, dark(c, 0.62))
    cv.masked(lambda m: m.poly(smooth(q(body), True, 4), (255, 255, 255)), paint)
    for g in glass:
        cv.masked(lambda m, g=g: m.poly(q(g), (255, 255, 255)), lambda p: (
            p.grad(0, 0, w, 32 * k, (128, 152, 168, 255), (38, 46, 54, 255)),
            p.poly(q([(30, 32), (50, 0), (60, 0), (40, 32)]), (255, 255, 255, 60)),
            p.poly(q([(96, 32), (112, 0), (120, 0), (104, 32)]), (255, 255, 255, 60))))
    for x in {"ute": (68, 97), "hatch": (72, 112), "van": (52, 95)}[kind]:
        cv.line(q([(x, 30), (x, 48)]), dark(c, 0.35), max(1.2, 0.8 * k))
        cv.rect((x + 4) * k, 35.4 * k, 7 * k, max(1.6, 1.5 * k), dark(c, 0.5), 0.5)
    cv.rect(162 * k, 37 * k, 7 * k, 6 * k, (250, 248, 232), 2 * k)
    cv.rect(6.4 * k, 37 * k, 4.6 * k, 8 * k, (176, 36, 34), 1.4 * k)
    for x in wheels:
        cv.circ(x * k, 53 * k, 11.4 * k, (22, 22, 26))
        cv.circ(x * k, 53.6 * k, 9.6 * k, (38, 38, 42))
        cv.circ(x * k, 53.6 * k, 6.2 * k, (178, 182, 186))
        for a in range(5):
            cv.line([(x * k, 53.6 * k), ((x + 5.4 * math.cos(a * TAU / 5)) * k, (53.6 + 5.4 * math.sin(a * TAU / 5)) * k)],
                    (98, 102, 108), max(0.8, 1.5 * k))
    return cv


def _car(kind, c, w, lamps=False):
    def make():
        s = _pix(_paint_car(kind, c, w).done())
        if lamps:
            pygame.draw.rect(s, (255, 244, 200), (s.get_width() - 4, int(w * 0.114), 4, 3))
        return s
    return art(("car", kind, c, w, lamps), make)


def stamp(cv, other, x, y, flip=False):
    """Lay another canvas of the same scale on this one."""
    s = pygame.transform.flip(other.surf, True, False) if flip else other.surf
    cv.surf.blit(s, cv._pt((x, y)))


_GULLS = (      # wing beats, un-mirrored half: (column from the body, row)
    ((0, 4), (1, 3), (2, 2), (3, 1), (4, 0), (5, 0)), ((0, 4), (1, 3), (2, 3), (3, 3), (4, 2), (5, 2)),
    ((0, 4), (1, 4), (2, 4), (3, 5), (4, 5), (5, 6)))


def _gull(surf, x, y, t, col=(250, 250, 248), far=False):
    f = (0, 1, 2, 1)[int(t * 5) % 4] if math.sin(t * 0.9) > -0.2 else 1

    def make():
        s = pygame.Surface((13, 8), pygame.SRCALPHA)
        for d in (-1, 1):
            pts = _GULLS[f][:4] if far else _GULLS[f]
            dots(s, mix(col, (110, 116, 128), 0.4), [(6 + d * a, b + 1) for a, b in pts[1:3]])
            dots(s, col, [(6 + d * a, b) for a, b in pts])
            dots(s, (52, 54, 62), [(6 + d * pts[-1][0], pts[-1][1])])
        dots(s, col, [(6, 5), (5, 5), (7, 5)])
        return s
    show(surf, art(("gull", f, col, far), make), x - 13, y - 8)


def _pine_box(cv, x, y, w, h, c=(206, 158, 96), seed=1, r=1.0):
    """Block of varnished pine with visible grain."""
    cv.rect(x, y, w, h, c, r)
    rnd = random.Random(seed + int(x) * 3)
    across = w > h
    for i in range(int(4 + (h if across else w) / 3)):
        k = mix(c, rnd.choice([(150, 100, 52), (232, 194, 132)]), 0.5)
        if across:
            yy = y + rnd.random() * h
            cv.line([(x + rnd.random() * w * 0.4, yy), (x + w * (0.6 + rnd.random() * 0.4), yy)], (*k, 150), 0.6)
        else:
            xx = x + rnd.random() * w
            cv.line([(xx, y + rnd.random() * h * 0.3), (xx + rnd.uniform(-1, 1), y + h * (0.7 + rnd.random() * 0.3))], (*k, 150), 0.7)


# ---------------------------------------------------------------- the outlook
# One-point perspective looking from behind the counter to the street: a point X metres
# right of centre, `up` metres above the floor and Z metres away.  The shopfront is at Z = 6.
HORIZON, EYE, FOCAL = 124, 1.6, 458
VX, VY, VW, VH = 172, 80, 936, 166          # everything seen through the windows
GLASS = ((174, 142, 2), (482, 144, 2), (712, 392, 3))       # x, width and panels of the bi-fold sets


def _p(X, up, Z):
    k = FOCAL / Z
    return 640 + X * k, HORIZON + (EYE - up) * k


_KEYS = [  # progress, sky top, sky low, land tint, footpath tint, room tint
    (0.00, (44, 112, 196), (160, 204, 238), (255, 255, 255), (255, 255, 255), (255, 255, 255)),
    (0.40, (64, 120, 192), (204, 214, 222), (255, 246, 226), (255, 248, 234), (255, 252, 246)),
    (0.66, (92, 104, 160), (255, 184, 116), (236, 182, 142), (236, 200, 170), (250, 238, 224)),
    (0.84, (44, 50, 96), (206, 112, 104), (112, 94, 122), (190, 162, 140), (246, 236, 220)),
    (1.00, (12, 16, 36), (38, 42, 76), (40, 46, 72), (196, 166, 134), (248, 236, 216)),
]


def _key(p):
    for a, b in zip(_KEYS, _KEYS[1:]):
        if p <= b[0]:
            k = clamp((p - a[0]) / (b[0] - a[0]))
            return [mix(a[i], b[i], k) for i in range(1, 6)]


def _make_land():
    """Bay, Otway hills, foreshore lawn with its cypress trees, and the Great Ocean Road."""
    cv = Canvas(VW, VH, VX, VY)
    x1 = VX + VW

    def ridge(pts, base, c):
        cv.poly(smooth(pts, False) + [(pts[-1][0], base), (pts[0][0], base)], c)
    cv.grad(VX, HORIZON, VW, 9, (62, 118, 156, 255), (118, 176, 190, 255))
    ridge([(150, 97), (230, 95), (330, 101), (420, 110), (500, 119), (560, 125)], 126, (126, 152, 170))
    ridge([(150, 103), (240, 105), (320, 112), (390, 120), (440, 126)], 127, (84, 122, 108))
    ridge([(730, 126), (800, 119), (880, 113), (960, 108), (1040, 101), (1120, 96)], 126, (126, 152, 170))
    ridge([(940, 126), (985, 119), (1040, 112), (1120, 103)], 127, (84, 122, 108))
    cv.rect(VX, 131.4, VW, 2.2, (232, 214, 174))
    cv.rect(VX, 133, VW, 33, (118, 156, 74))
    cv.grad(VX, 133, VW, 26, (150, 176, 96, 255), (104, 146, 66, 255))
    grain(cv, VX, 133, VW, 27, 46, 9, 0.8, 5)
    # low scrub along the dune, lamp posts and a picnic table far off
    rnd = random.Random(8)
    for i in range(110):
        x = rnd.uniform(VX, x1)
        cv.ell(x, 133.6 + rnd.random() * 1.4, rnd.uniform(3, 8), rnd.uniform(1.4, 2.6), mix((58, 88, 52), (124, 146, 78), rnd.random()))
    for x in (330, 1012):
        cv.line([(x, 140), (x, 104)], (70, 74, 80), 1.1)
        cv.line([(x - 4, 104), (x + 4, 104)], (70, 74, 80), 1.4)
    for x, y in ((398, 141), (1050, 143)):
        cv.rect(x - 9, y - 5, 18, 1.6, (146, 110, 74))
        cv.rect(x - 6, y - 4, 1.6, 6, (96, 74, 54))
        cv.rect(x + 4, y - 4, 1.6, 6, (96, 74, 54))
        cv.rect(x - 13, y - 2, 26, 1.1, (146, 110, 74))
    for x, y, w, h, sd in ((748, 143, 56, 34, 6), (212, 149, 112, 60, 2), (292, 145, 66, 42, 3), (520, 147, 74, 46, 8), (588, 149, 100, 58, 4), (872, 149, 124, 62, 5), (1100, 145, 70, 44, 7)):
        cv.ell(x + 10, y + 1, w * 0.46, 4, (40, 66, 34, 120))
        _cypress(cv, x, y, w, h, sd, 230)
    # kerb, bitumen and centre line
    cv.rect(VX, 158, VW, 2, (206, 202, 192))
    cv.grad(VX, 160, VW, 46, (128, 130, 134, 255), (104, 106, 112, 255))
    grain(cv, VX, 160, VW, 46, 34, 3, 0.8, 6)
    for x in range(VX - 20, x1, 92):
        cv.rect(x, 171.5, 46, 1.2, (232, 230, 220))
    return cv.done(0.5)


def _make_porch():
    """Under the verandah: parked cars, glass balustrade and pine tables, nearest last."""
    cv = Canvas(VW, VH, VX, VY)
    x1 = VX + VW
    for kind, c, x, w, flip in (("van", (236, 239, 240), 176, 176, False), ("ute", (236, 239, 240), 716, 178, False), ("hatch", (150, 40, 42), 962, 168, True)):
        stamp(cv, _paint_car(kind, c, w), x, 191 - 62 * w / 176, flip)
    cv.rect(VX, 196, VW, 3, (190, 184, 172))
    cv.grad(VX, 199, VW, 50, (196, 184, 162, 255), (150, 138, 120, 255))
    grain(cv, VX, 199, VW, 50, 40, 1.2, 0.8, 9)
    # balustrade: clear glass, black band with the g, stainless rails
    top, foot = _p(0, 1.0, 9)[1], _p(0, 0, 9)[1]
    cv.rect(VX, top, VW, foot - top, (206, 226, 230, 34))
    cv.rect(VX, top + 6, VW, 17, (20, 22, 26, 225))
    cv.rect(VX, top + 6, VW, 1, (92, 98, 106))
    for X in (-7.6, -4.3, -1.4, 1.5, 4.4, 7.4):
        x = _p(X, 0, 9)[0]
        _emblem(cv, x + 60, top + 14, 0.5)
        cv.rect(x - 1.2, top, 2.4, foot - top + 1, (186, 190, 194))
        cv.rect(x - 1.2, top, 0.9, foot - top + 1, (240, 243, 245))
    for y, h in ((top - 1.5, 3.4), (top + 31, 2.4)):
        cv.rect(VX, y, VW, h, (150, 154, 160), 1)
        cv.rect(VX, y + 0.4, VW, h * 0.32, (250, 252, 253))
    # verandah posts and the tartan valance hanging from its edge
    for X in (-7.0, -2.75, 1.75, 6.6):
        x = _p(X, 0, 8.6)[0]
        cv.rect(x - 4, 70, 8, 142, (214, 212, 206))
        cv.rect(x - 4, 70, 3, 142, (246, 245, 241))
    _valance(cv, VX - 10, 80, VW + 20, 9, 12.5, 6)
    # pine tables with benches, end on
    for X in (-6.7, -3.6, -0.55, 2.5, 5.6):
        _pine_table(cv, X, 7.5)
    return cv.done(0.5)


def _valance(cv, x, y, w, h, pitch, scallop):
    """Red and charcoal tartan with a small scalloped hem."""
    def shape(m):
        m.rect(x, y, w, h, (255, 255, 255))
        n = int(w / scallop) + 1
        for i in range(n):
            m.ell(x + (i + 0.5) * scallop, y + h, scallop / 2, scallop * 0.42, (255, 255, 255))

    def paint(p):
        p.rect(x, y, w, h + scallop, (58, 58, 72))
        for i in range(int(w / pitch) + 1):
            q = x + i * pitch
            p.rect(q, y, pitch * 0.36, h + scallop, (158, 44, 52))
            p.rect(q + pitch * 0.13, y, pitch * 0.09, h + scallop, (92, 34, 46))
            p.rect(q + pitch * 0.66, y, pitch * 0.06, h + scallop, (150, 152, 166))
        for a, b, c in ((0.2, 0.2, (150, 44, 52, 90)), (0.62, 0.26, (30, 30, 42, 120)), (0.48, 0.05, (190, 190, 200, 120))):
            p.rect(x, y + h * a, w, h * b, c)
        p.grad(x, y, w, h * 0.5, (0, 0, 0, 90), (0, 0, 0, 0))
    cv.masked(shape, paint)


def _pine_table(cv, X, Z):
    """Chunky slab-legged pine table with a bench either side, drawn in perspective."""
    def slab(x0, x1, z0, z1, up, thick, c, seed):
        a, b = _p(x0, up, z1), _p(x1, up, z1)
        d, e = _p(x1, up, z0), _p(x0, up, z0)
        cv.poly([a, b, d, e], light(c, 0.22))
        cv.line([mix2(a, e, 0.5), mix2(b, d, 0.5)], (*dark(c, 0.1), 120), 0.7)
        _pine_box(cv, e[0], e[1], d[0] - e[0], thick * FOCAL / z0, c, seed)

    def leg(x, z, up, w):
        a, b = _p(x - w / 2, up, z), _p(x + w / 2, 0, z)
        _pine_box(cv, a[0], a[1], b[0] - a[0], b[1] - a[1], (188, 138, 80), 4)
    pine = (212, 164, 100)
    a, b = _p(X - 1.1, 0, Z + 0.6), _p(X + 1.1, 0, Z - 0.75)
    cv.ell((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 1, (b[0] - a[0]) / 2, (b[1] - a[1]) / 2, (50, 38, 30, 110))
    slab(X - 0.9, X + 0.9, Z + 0.5, Z + 0.75, 0.45, 0.06, pine, 1)
    for d in (-0.6, 0.6):
        leg(X + d, Z, 0.72, 0.42)
    slab(X - 1.0, X + 1.0, Z - 0.36, Z + 0.36, 0.76, 0.08, pine, 2)
    for d in (-0.62, 0.62):
        leg(X + d, Z - 0.62, 0.42, 0.24)
    slab(X - 0.9, X + 0.9, Z - 0.75, Z - 0.5, 0.45, 0.06, pine, 3)


def mix2(a, b, k):
    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k


# --------------------------------------------------------------- dining room
def _make_room():
    """Everything indoors above the counter, with clear holes for the windows."""
    cv = Canvas(W, 350)
    top, floor = 72, 246
    corner = 1204                       # where the back wall meets the right-hand wall
    # ceiling
    cv.rect(0, 0, W, 350, (222, 224, 226))
    cv.rect(0, 0, W, 47, (34, 35, 39))
    cv.grad(0, 46, W, top - 46, (252, 252, 250, 255), (222, 222, 220, 255))
    for x in range(-600, 1900, 200):    # panel joints running to the vanishing point
        cv.line([(640 + (x - 640) * 1.5, 46), (640 + (x - 640) * 1.0, top)], (198, 198, 196), 1)
    # floor: pale polished concrete that catches the light of the windows
    cv.grad(0, floor, W, 104, (176, 172, 164, 255), (112, 110, 106, 255))
    grain(cv, 0, floor, W, 104, 34, 22, 3, 3)

    def sheen(c):
        for gx, gw, n in GLASS:
            for i in range(n):
                a, b = gx + gw * i / n + 8, gx + gw * (i + 1) / n - 8
                c.poly([(a, floor), (b, floor), (640 + (b - 640) * 1.12, 318), (640 + (a - 640) * 1.12, 318)], (250, 250, 246, 110))
    soft(cv, 7, sheen)
    _bricks(cv, 1104, top, corner - 1104, floor - top, 20, 8)
    _pizza_corner(cv, top)
    # black feature panel for the name, with lit drinks fridges under it
    cv.rect(318, top, 158, floor - top, (24, 25, 29))
    soft(cv, 12, lambda c: c.ell(396, 100, 70, 26, (110, 112, 122, 90)))
    _brush(cv, GEORGE_SCRIPT, 334, 110, 1.6, (250, 250, 248), 1.0)
    for x in (324, 398):
        _drinks_fridge(cv, x, 142, 72, 104)
    _bench(cv, 318, 476, 230)
    _side_wall(cv, corner, top, floor)
    # window sets
    holes = []
    for gx, gw, n in GLASS:
        cv.rect(gx - 6, VY - 6, gw + 12, VH + 6, (22, 23, 27))
        cv.rect(gx - 6, VY - 6, gw + 12, 2, (92, 96, 106))
        pw = gw / n
        for i in range(n):
            holes.append((gx + i * pw + 5, VY + 4, pw - 10, VH - 14))
    for x, y, w, h in holes:
        cv.surf.fill((0, 0, 0, 0), (int(x * 2), int(y * 2), int(w * 2), int(h * 2)))
        cv.rect(x - 2, y, 2, h, (92, 96, 106))
        cv.rect(x, y + h, w, 2, (112, 116, 124))
        for k in (0.16, 0.5, 0.84):     # stainless hinges
            cv.rect(x + w + 3, y + h * k - 4, 4, 9, (206, 210, 214))
    # white brick pillar
    _bricks(cv, 632, top, 72, floor - top + 10, 18, 8, 5, (240, 239, 235))
    soft(cv, 3, lambda c: (c.rect(694, top, 10, floor - top + 10, (50, 50, 60, 110)), c.rect(626, top, 6, floor - top, (40, 40, 46, 100))))
    cv.rect(632, floor + 4, 72, 6, (62, 64, 68))
    for i, (x, y) in enumerate(((638, 176), (670, 176), (638, 200), (670, 200))):
        _framed(cv, x, y, 28, 20, i * 5 + 1)
    # hanging plant
    rnd = random.Random(4)
    cv.line([(668, 104), (668, 122)], (60, 62, 66), 1.4)
    cv.poly([(656, 126), (680, 126), (676, 140), (660, 140)], (236, 236, 232))
    for i in range(46):
        a = rnd.uniform(0, TAU)
        q = rnd.random()
        cv.ell(668 + math.cos(a) * 20 * q, 126 + math.sin(a) * 9 * q + (14 * rnd.random() if i % 3 == 0 else 0), 4, 2.4,
               mix((44, 78, 38), (132, 168, 76), rnd.random()))
    # shade where walls meet the ceiling and the floor
    for a, b in ((0, 168), (318, 476), (632, 704), (1110, 1204)):
        cv.grad(a, top, b - a, 9, (30, 30, 40, 90), (30, 30, 40, 0))
    cv.grad(0, floor, corner, 10, (20, 20, 26, 120), (20, 20, 26, 0))
    # recessed downlights
    for X in (-4.5, -1.5, 1.5, 4.5):
        for Z, y in ((4.35, 52), (5.5, 66)):
            x, r = 640 + X * FOCAL / Z, 42 / Z
            cv.ell(x, y, r * 1.3, r * 0.42, (190, 190, 188))
            cv.ell(x, y, r, r * 0.32, (255, 255, 250))
    sets = [((sx - 640) / 93.5, 4.9) for sx in (232, 582, 897, 1206)]
    soft(cv, 6, lambda c: [c.poly([_p(X + a, 0, Z + b) for a, b in ((-0.95, 0.75), (0.95, 0.75), (1.0, -0.8), (-1.0, -0.8))],
                                  (16, 16, 20, 140)) for X, Z in sets])
    for X, Z in sets:
        _dining_set(cv, X, Z)
    s = _pix(cv.done(), 0)
    _room_ink(s)
    return s


DISCS = ((20, "$12"), (58, "$15"), (98, "$18"), (138, "$22"))


def _bench(cv, x0, x1, y):
    """Black servery with a stone top, standing in the middle distance."""
    cv.rect(x0, y, x1 - x0, 6, (92, 94, 100))
    grain(cv, x0, y, x1 - x0, 6, 90, 2, 1.4, 3)
    cv.rect(x0, y, x1 - x0, 1.6, (168, 172, 178))
    cv.grad(x0, y + 6, x1 - x0, 66, (40, 41, 47, 255), (18, 18, 22, 255))
    for x in range(int(x0) + 38, int(x1) - 10, 40):
        cv.rect(x, y + 8, 1.6, 60, (12, 12, 15))
    cv.rect(x0, y + 70, x1 - x0, 5, (10, 10, 13))


def _pizza_corner(cv, top):
    """Pale grey wall, shelves of pizza boxes, stainless conveyor oven and the servery."""
    cv.grad(0, top, 168, 180, (206, 210, 212, 255), (172, 177, 181, 255))
    cv.rect(44, top, 80, 170, (24, 25, 29))
    for r in range(16):                 # black brick behind the oven
        for c in range(5):
            cv.rect(44 + c * 20 - (8 if r % 2 else 0) + 1, top + r * 9, 17, 7, mix((38, 39, 45), (58, 60, 68), ((r * 5 + c * 3) % 4) / 4))
    cv.rect(120, top, 48, 170, (184, 188, 192))
    rnd = random.Random(7)
    for c in range(2):                  # stacks of flat boxes, edge on
        for r in range(26):
            y = 122 + r * 4
            q = rnd.choice([(238, 236, 230), (206, 206, 204), (166, 168, 172), (222, 218, 208)])
            cv.rect(123 + c * 22 + rnd.uniform(-1, 1), y, 20, 3, q)
            cv.rect(123 + c * 22, y + 3, 20, 1, (96, 98, 104))
    # conveyor oven
    _steel(cv, 42, 144, 78, 84, (226, 232, 236), (128, 136, 146), 2)
    cv.rect(42, 144, 78, 2, (250, 252, 253))
    cv.rect(50, 166, 62, 26, (36, 38, 44))
    cv.grad(54, 170, 54, 18, (92, 40, 22, 255), (226, 118, 48, 255))
    cv.rect(50, 180, 62, 2, (150, 156, 164))
    cv.rect(48, 160, 66, 4, (120, 128, 138))
    cv.rect(30, 194, 102, 6, (150, 156, 164))
    cv.rect(30, 194, 102, 2, (232, 238, 242))
    for x in (56, 64):
        cv.rect(x, 150, 4, 4, (176, 40, 46) if x < 60 else (70, 118, 52))
    cv.rect(98, 206, 14, 14, (44, 46, 53))
    # shelf of jars on the left
    cv.rect(0, 178, 40, 3, (52, 54, 62))
    for x, c in ((4, (176, 40, 46)), (14, (204, 150, 60)), (24, (112, 60, 32))):
        cv.rect(x, 162, 8, 16, c, 2)
        cv.rect(x, 160, 8, 4, (226, 230, 232))
        cv.rect(x + 1, 165, 2, 10, light(c, 0.5))
    # menu screens hung from the ceiling
    cv.shadow(4, 50, 160, 50, 120, 5, 2)
    cv.rect(2, 48, 164, 50, (14, 14, 18), 1)
    for x, w in ((6, 64), (74, 42), (120, 42)):
        cv.grad(x, 52, w, 42, (44, 47, 54, 255), (28, 30, 35, 255))
    for x, _ in DISCS:
        cv.line([(x + 8, 98), (x + 8, 104)], (14, 14, 18), 1.6)
        cv.circ(x + 8, 116, 17, (14, 14, 18))
        cv.circ(x + 8, 115, 15.6, (40, 42, 49))
    _bench(cv, 0, 168, 230)


def _room_ink(s):
    """Lettering and neon, put down pixel by pixel over the finished room."""
    white, grey = (255, 254, 250), (150, 158, 168)
    letters(s, "PIZZAS", 19, 30, white)
    for r in range(4):
        y = 36 + r * 3
        pygame.draw.line(s, grey, (6, y), (6 + (9, 13, 10, 13)[r], y))
        pygame.draw.line(s, white, (26, y), (31, y))
    rnd = random.Random(3)
    for x in (39, 62):
        for r in range(9):
            y = 28 + r * 2
            if r % 3 == 0:
                pygame.draw.line(s, white, (x, y), (x + 6 + rnd.randrange(5), y))
            elif r % 3 == 1:
                pygame.draw.line(s, grey, (x, y), (x + 9 + rnd.randrange(8), y))
    for x, price in DISCS:
        letters(s, price, x // 2 + 4, 59, white)
        pygame.draw.line(s, grey, (x // 2 + 1, 54), (x // 2 + 7, 54))
    # neon pizza sign on the pillar
    pygame.draw.ellipse(s, (22, 22, 26), (317, 37, 34, 15))
    pygame.draw.ellipse(s, (255, 236, 110), (317, 37, 34, 15), 1)
    letters(s, "PIZZA", 334, 44, (238, 98, 84))


def _side_wall(cv, x0, top, floor):
    def q(u, v):                        # u: 0 at the corner to 1 at the screen edge
        x = x0 + (W - x0) * u
        k = (x - 640) / (x0 - 640)
        return x, HORIZON + (top + (floor - top) * v - HORIZON) * k
    base = (218, 217, 213)
    cv.poly([q(0, 0), q(1, 0), q(1, 1), q(0, 1)], mix(base, (140, 140, 144), 0.4))
    rnd = random.Random(12)
    rows, cols = 28, 5
    for r in range(rows):
        for c in range(-1, cols):
            a = (c + (0.5 if r % 2 else 0)) / cols
            b = a + 1 / cols - 0.03
            a, b = max(0, a), min(1, b)
            if b > a:
                col = mix(base, rnd.choice([(246, 246, 243), (194, 192, 188)]), rnd.random() * 0.6)
                cv.poly([q(a, r / rows + 0.004), q(b, r / rows + 0.004), q(b, (r + 0.84) / rows), q(a, (r + 0.84) / rows)], col)
    for i, (u, v) in enumerate(((0.12, 0.08), (0.55, 0.08), (0.12, 0.25), (0.55, 0.25), (0.12, 0.42), (0.55, 0.42))):
        cv.poly([q(u, v), q(u + 0.33, v), q(u + 0.33, v + 0.135), q(u, v + 0.135)], (30, 30, 33))
        cv.poly([q(u + 0.03, v + 0.012), q(u + 0.3, v + 0.012), q(u + 0.3, v + 0.123), q(u + 0.03, v + 0.123)], (242, 241, 238))
        cv.poly([q(u + 0.07, v + 0.03), q(u + 0.26, v + 0.03), q(u + 0.26, v + 0.105), q(u + 0.07, v + 0.105)], (158, 158, 160))
        cv.poly([q(u + 0.07, v + 0.075), q(u + 0.16, v + 0.05), q(u + 0.26, v + 0.08), q(u + 0.26, v + 0.105), q(u + 0.07, v + 0.105)], (82, 82, 86))
    cv.poly([q(0, 0), (x0 + 5, q(0, 0)[1]), (x0 + 5, q(0.06, 1)[1]), q(0, 1)], (40, 40, 48, 50))
    cv.poly([q(0, 0.975), q(1, 0.975), q(1, 1.0), q(0, 1.0)], (62, 64, 68))


def _drinks_fridge(cv, x, y, w, h):
    """Glass-door drinks fridge glowing against the black wall."""
    cv.rect(x - 2, y - 2, w + 4, h + 4, (14, 14, 18), 1)
    cv.grad(x, y, w, h - 8, (236, 243, 247, 255), (176, 188, 198, 255))
    rnd = random.Random(x)
    cols = [(172, 34, 36), (36, 88, 150), (214, 134, 44), (62, 110, 52), (238, 222, 150), (44, 30, 28), (190, 214, 224)]
    for r in range(4):
        yy = y + 21 + r * 21
        for i in range(int(w / 8)):
            if i % 3 == 0:
                c = rnd.choice(cols)
            bx = x + 5 + i * 8
            cv.rect(bx, yy - 13, 6, 13, c, 1)
            cv.rect(bx + 2, yy - 17, 2, 4, c)
            cv.rect(bx, yy - 9, 6, 4, light(c, 0.7))
        cv.rect(x, yy, w, 2, (110, 118, 128))
    cv.frame(x, y, w, h - 6, (14, 14, 18), 3)
    cv.rect(x + w - 10, y + 36, 3, 26, (206, 212, 216))
    cv.poly([(x + 28, y + 3), (x + 42, y + 3), (x + 20, y + h - 9), (x + 6, y + h - 9)], (255, 255, 255, 60))


def _dining_set(cv, X, Z):
    """Timber-topped table with four black metal chairs."""
    blk = (26, 27, 31)

    def bar(a, b, w, c=blk):
        k = FOCAL / Z
        cv.line([_p(*a), _p(*b)], c, max(1.8, w * k))
        if a[1] == b[1]:                # light catches the slats
            p, q = _p(*a), _p(*b)
            cv.line([(p[0], p[1] - 1), (q[0], q[1] - 1)], light(c, 0.45), 1)

    def chair(x, z, d, c=blk):          # d: +1 back towards us, -1 back towards the street
        w, zb, zf = 0.2, z - 0.2 * d, z + 0.2 * d
        for s in (-w, w):
            bar((x + s, 0, zf), (x + s, 0.45, zf), 0.026, c)
            bar((x + s * 1.08, 0, zb), (x + s, 0.86, zb), 0.028, c)
        cv.poly([_p(x - w, 0.46, zf), _p(x + w, 0.46, zf), _p(x + w, 0.46, zb), _p(x - w, 0.46, zb)], light(c, 0.12))
        cv.line([_p(x - w, 0.44, min(zb, zf)), _p(x + w, 0.44, min(zb, zf))], c, 3)
        for up in (0.84, 0.75, 0.66, 0.57):
            bar((x - w, up, zb), (x + w, up, zb), 0.034, c)
    for d in (-0.34, 0.34):
        chair(X + d, Z + 0.55, -1)
    for a in (-0.58, 0.58):             # table frame
        for b in (0.3, -0.3):
            bar((X + a, 0, Z + b), (X + a, 0.72, Z + b), 0.04)
    a, b, c, d = _p(X - 0.68, 0.75, Z + 0.38), _p(X + 0.68, 0.75, Z + 0.38), _p(X + 0.7, 0.75, Z - 0.38), _p(X - 0.7, 0.75, Z - 0.38)
    wood = (188, 138, 88)
    cv.poly([a, b, c, d], wood)
    rnd = random.Random(int(X * 10))
    for i in range(9):
        k = (i + rnd.random()) / 9
        p, q = mix2(a, d, k), mix2(b, c, k)
        cv.line([mix2(p, q, rnd.random() * 0.4), mix2(p, q, 0.6 + rnd.random() * 0.4)], rnd.choice([(158, 110, 66), (212, 166, 114), (170, 120, 74)]), 0.8)
    cv.poly([mix2(a, b, 0.3), mix2(a, b, 0.6), mix2(d, c, 0.52), mix2(d, c, 0.2)], (255, 250, 238, 50))
    _pine_box(cv, d[0], d[1], c[0] - d[0], 4.4, (142, 96, 56), 3, 0.6)
    # napkins, salt and pepper
    x, y = _p(X + 0.08, 0.75, Z)
    cv.rect(x - 7, y - 11, 13, 12, (42, 43, 47), 1.5)
    cv.rect(x - 5, y - 13.5, 9, 6, (252, 252, 250), 1)
    for k, col in ((10, (244, 244, 242)), (15.5, (74, 72, 72))):
        cv.rect(x + k, y - 7, 4, 8, col, 1.4)
        cv.rect(x + k, y - 8.4, 4, 2.6, (176, 180, 184), 1)
    for d, c in ((-0.34, blk), (0.34, (226, 228, 230) if int(X) % 2 else blk)):
        chair(X + d, Z - 0.55, 1, c)


def _make_kitchen():
    """Black brick splashback above stainless benches."""
    cv = Canvas(W, H - 346, 0, 346, s=1, bg=(16, 16, 20))
    rnd = random.Random(9)
    for r in range(10):
        for c in range(-1, 26):
            x, y = c * 52 + (26 if r % 2 else 0), 348 + r * 16
            k = mix((34, 35, 41), (54, 56, 64), rnd.random())
            cv.rect(x, y, 50, 14, k)
            cv.rect(x, y, 50, 2, light(k, 0.12))
    cv.grad(0, 346, W, 20, (6, 6, 8, 200), (6, 6, 8, 0))
    _steel(cv, 0, 502, W, 98, (150, 158, 168), (100, 107, 117))
    cv.rect(0, 502, W, 2, (238, 243, 247))
    cv.rect(0, 504, W, 2, (80, 86, 96))
    cv.rect(0, 598, W, 130, (24, 25, 30))
    cv.rect(0, 598, W, 2, (150, 158, 168))
    return _pix(cv.done(), 0)


def _steel(cv, x, y, w, h, a, b, r=0, seed=2):
    """Brushed stainless panel, shaded from colour a at the top to b."""
    cv.grad(x, y, w, h, (*a, 255), (*b, 255), r)
    grain(cv, x, y, w, h, 16, 60, 2, seed)


STEPS = 5                       # changes of light in a day
_views = {}


def _tinted(key, make, c):
    s = cached(key, make).copy()
    s.fill(c, special_flags=pygame.BLEND_RGB_MULT)
    return s


def _lit(p):
    """(outlook with porch, porch alone, room, tint, night) for one of a few times of day."""
    k = int(clamp(p) * STEPS + 0.5) / STEPS
    if k in _views:
        return _views[k]
    sky_t, sky_b, land_c, porch_c, room_c = _key(k)
    night = clamp((k - 0.62) / 0.3)
    w, h, hz = VW // 2, VH // 2, (HORIZON - VY) // 2 + 1        # art pixels throughout
    pic = pygame.Surface((w, h), 0, 32)
    g = pygame.Surface((1, 2))
    g.set_at((0, 0), sky_t)
    g.set_at((0, 1), sky_b)
    pic.blit(pygame.transform.smoothscale(g, (w, hz)), (0, 0))
    blit(pic, _tinted("bay_clouds", _make_bay_clouds, mix(land_c, sky_b, 0.35)), (int(k * 30) - 50, -3))
    if 0.4 < k < 0.9:                   # last sun behind the Otways
        glow(pic, 420, hz - 6, 60, mix((0, 0, 0), (200, 110, 50), 1 - abs(k - 0.65) / 0.25))
    blit(pic, _tinted("land", _make_land, land_c), (0, 0))
    if night > 0:
        for x in (330, 1012):
            glow(pic, (x - VX) // 2, 12, 13, mix((0, 0, 0), (250, 210, 140), night))
        for x in range(960, 1100, 14):  # house lights round the bay
            pic.set_at(((x - VX) // 2, 19 + (x * 7) % 4), mix(land_c, (255, 220, 158), night))
    porch = _tinted("porch", _make_porch, porch_c)
    blit(pic, porch, (0, 0))
    if night > 0:                       # verandah lamps, and ours mirrored in the dark glass
        for x in (240, 560, 800, 1060):
            glow(pic, (x - VX) // 2, 79, 35, mix((0, 0, 0), (70, 50, 26), night))
        for x, y in ((214, 96), (300, 108), (510, 98), (590, 112), (752, 98), (800, 110), (884, 96), (960, 106), (1064, 98)):
            pygame.draw.ellipse(pic, mix((60, 60, 70), (222, 217, 208), night), ((x - VX) // 2, (y - VY) // 2, 5, 2))
    pic = pixelate(enlarge(pic), 3, small=True)
    near = _conv(pic).convert_alpha()
    near.blit(_stencil(porch), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    room = art("room", _make_room).copy()
    room.fill(room_c, special_flags=pygame.BLEND_RGB_MULT)
    _views[k] = (_conv(enlarge(pic), False), Tiled(enlarge(near)), Tiled(room), tuple(v // 32 * 32 + 31 for v in land_c), night)
    return _views[k]


def _make_bay_clouds():
    return _clouds(600, 35, [(60, 22, 75, 11, 120), (210, 15, 45, 8, 116), (320, 23, 85, 10, 122), (465, 13, 65, 10, 122), (560, 22, 55, 9, 116)],
                   21, 13, shade=(190, 204, 222))


_TRAFFIC = (("hatch", (62, 98, 140)), ("van", (236, 238, 238)), ("ute", (196, 164, 40)), ("hatch", (206, 208, 210)), ("ute", (70, 76, 82)))


def draw_background(surf, t, day_progress):
    view, near, room, land_c, night = _lit(day_progress)
    old = surf.get_clip()
    surf.set_clip(pygame.Rect(VX, VY, VW, VH).clip(old))
    surf.blit(view, (VX, VY))
    c = mix((214, 234, 250), land_c, 0.5)
    for i in range(9):                  # light winking on the strip of sea
        if math.sin(t * 1.9 + i * 2.3) > 0.2:
            pygame.draw.rect(surf, c, (712 + (i * 62) % 270, 126 + i % 3 * 2, 4, 2))
    for i in range(3):
        x = (t * (15 + i * 5) + i * 370) % (VW + 80) + VX - 40
        _gull(surf, x, 94 + i * 7 + 4 * math.sin(t * 0.6 + i * 2), t + i * 1.7, mix((255, 255, 252), land_c, 0.6), True)
    # one car at a time drives by on the far side of the parked ones
    trip = 1500
    d = t * 88 + 500
    kind, col = _TRAFFIC[int(d // trip) % len(_TRAFFIC)]
    if d % trip < VW + 170:
        col = tuple(col[i] * land_c[i] // 255 for i in range(3))
        show(surf, _car(kind, col, 122, night > 0.4), VX - 140 + d % trip, 125)
        near.draw(surf, (VX, VY))
    surf.set_clip(old)
    room.draw(surf)
    cached("kitchen_tiles", lambda: Tiled(art("kitchen", _make_kitchen))).draw(surf, (0, 346))


# ------------------------------------------------------------------- counter
def _make_counter():
    y0, top = data.COUNTER_Y, 184
    cv = Canvas(W, 168, 0, top)
    # black speckled stone, stainless edge, dark front
    cv.grad(0, y0, W, 26, (74, 77, 86, 255), (44, 46, 53, 255))
    rnd = random.Random(2)
    for i in range(1500):
        cv.rect(rnd.randrange(0, W, 2), y0 + 2 + rnd.randrange(0, 22, 2), 2, 2, rnd.choice([(28, 29, 34), (28, 29, 34), (92, 96, 106), (128, 134, 144)]))
    for x, w, a in ((40, 150, 40), (300, 60, 50), (520, 190, 36), (850, 110, 50), (1090, 90, 34)):
        cv.poly([(x + 20, y0), (x + w + 20, y0), (x + w, y0 + 24), (x, y0 + 24)], (255, 255, 255, a))
    cv.rect(0, y0, W, 2, (186, 192, 198))
    _steel(cv, 0, y0 + 24, W, 6, (238, 243, 247), (120, 128, 138), 0, 5)
    cv.rect(0, y0 + 30, W, 6, (14, 14, 18))

    def sh(x, w, y=329):
        cv.ell(x, y, w, 4.5, (12, 12, 16, 190))
    # steel platters and tubs of cutlery
    sh(24, 26)
    for i in range(9):
        cv.ell(24, 326 - i * 3.4, 23, 5, (92, 100, 110))
        cv.ell(24, 325 - i * 3.4, 23, 4, (206, 213, 219))
    cv.ell(24, 297, 17, 2.6, (150, 158, 168))
    _chef(cv, 206, 328)
    # stack of black cafeteria trays
    sh(296, 40)
    for i in range(8):
        y = 324 - i * 4
        d = math.sin(i * 2.3) * 2
        cv.rect(260 + d, y, 72, 4, (22, 23, 27), 1)
        cv.rect(261 + d, y, 70, 1.4, (104, 108, 118))
    cv.poly([(268, 291), (324, 291), (332, 297), (260, 297)], (52, 54, 62))
    for x, w in ((502, 20), (528, 20)):
        sh(x, 13)
        for k in range(6):
            c = ((238, 243, 247), (150, 158, 168), (206, 212, 218))[k % 3]
            a = (k - 2.5) * 2.6
            cv.line([(x + a * 0.8, 310), (x + a * 1.7, 286 + (k * 7) % 5)], c, 2)
            cv.ell(x + a * 1.7, 285 + (k * 7) % 5, 2.6, 4, c)
        _steel(cv, x - w / 2, 304, w, 24, (222, 228, 232), (120, 128, 138), 2)
        cv.rect(x - w / 2, 304, w, 2, (250, 252, 253))
    # touch-screen register seen from our side, card reader, red-lidded tub
    sh(586, 30)
    cv.rect(564, 320, 44, 9, (28, 29, 34), 2)
    cv.poly([(577, 322), (595, 322), (592, 300), (582, 300)], (52, 54, 62))
    cv.rect(554, 264, 64, 44, (14, 14, 18), 2)
    cv.rect(558, 268, 56, 36, (30, 42, 62))
    for r in range(3):
        for c in range(3):
            cv.rect(560 + c * 12, 270 + r * 11, 10, 9, ((176, 40, 46), (214, 150, 52), (70, 118, 52), (66, 96, 144))[(r * 3 + c) % 4])
    cv.rect(598, 270, 14, 22, (250, 250, 247))
    for k in range(4):
        cv.rect(600, 272 + k * 5, 10 - k % 3 * 3, 2, (120, 126, 134))
    cv.rect(598, 294, 14, 8, (92, 150, 66))
    sh(636, 10)
    cv.rect(626, 306, 18, 22, (52, 54, 62), 2)
    cv.rect(629, 309, 12, 6, (156, 214, 214))
    for k in range(6):
        cv.rect(629 + k % 3 * 4, 318 + k // 3 * 4, 2.4, 2, (186, 192, 198))
    sh(664, 13)
    cv.rect(653, 306, 22, 22, (246, 246, 243), 2)
    cv.rect(669, 308, 6, 20, (190, 190, 188), 2)
    cv.rect(651, 299, 26, 9, (190, 36, 40), 2)
    cv.rect(653, 300, 20, 2, (238, 98, 84))
    # squeeze bottles in a stainless caddy, then a cold can
    sh(888, 38)
    for x, c in ((862, (176, 34, 36)), (875, (238, 186, 52)), (888, (92, 48, 32)), (901, (246, 238, 214)), (914, (176, 34, 36))):
        cv.poly([(x - 1.4, 280), (x + 1.4, 280), (x + 4, 293), (x - 4, 293)], light(c, 0.3))
        cv.rect(x - 5.4, 292, 11, 32, c, 2)
        cv.rect(x + 2, 294, 3.6, 28, dark(c, 0.35))
        cv.rect(x - 4, 294, 2, 22, light(c, 0.6))
    _steel(cv, 853, 310, 72, 18, (226, 232, 236), (120, 128, 138), 1, 6)
    cv.rect(853, 310, 72, 2, (250, 252, 253))
    sh(952, 11)
    cv.rect(942, 298, 20, 30, (24, 25, 30), 3)
    cv.rect(945, 300, 3, 26, (92, 96, 106))
    cv.ell(952, 299, 9, 3, (222, 228, 232))
    cv.ell(953, 312, 6, 6, (238, 243, 247))
    cv.rect(947, 312, 12, 6, (66, 96, 144))
    # takeaway boxes and a wire rack of pizza trays at the right end
    sh(1168, 28)
    for i in range(6):
        cv.rect(1144 + i % 2 * 2, 320 - i * 8, 48, 7, (238, 236, 230))
        cv.rect(1144 + i % 2 * 2, 326 - i * 8, 48, 2, (150, 146, 140))
        cv.rect(1184 + i % 2 * 2, 320 - i * 8, 8, 6, (206, 204, 198))
    _pizza_rack(cv, 1237, 190, 326, 34)
    s = _pix(cv.done(), 0)
    # the statue's eyes and moustache
    dots(s, (14, 14, 18), [(103 + a, 43) for a in (-3, -2, 1, 2)] + [(103 + a, 47) for a in range(-4, 4)] + [(98, 46), (107, 46)])
    return s


def _chef(cv, x, y):
    """Plaster chef holding a pizza in each hand, the mascot of the pizza counter."""
    cv.ell(x, y, 26, 5, (12, 12, 16, 190))
    white, sh = (246, 244, 238), (196, 192, 186)
    cv.rect(x - 16, y - 8, 32, 8, (92, 50, 30), 2)
    cv.poly([(x - 14, y - 6), (x - 18, y - 34), (x - 12, y - 46), (x + 12, y - 46), (x + 18, y - 34), (x + 14, y - 6)], white, True)
    cv.poly([(x + 6, y - 6), (x + 10, y - 42), (x + 17, y - 34), (x + 13, y - 6)], sh)
    for d in (-1, 1):
        cv.line([(x + d * 13, y - 40), (x + d * 25, y - 44), (x + d * 27, y - 60)], sh if d > 0 else white, 8)
        cv.circ(x + d * 27, y - 63, 4.4, (226, 170, 128))
        px, py = x + d * 27, y - 72
        cv.ell(px, py, 18, 9, (150, 88, 40))
        cv.ell(px, py - 1.4, 17, 7.6, (226, 164, 84))
        cv.ell(px, py - 2, 14, 5.6, (190, 58, 38))
        for i, (a, b) in enumerate(((-9, 0), (-4, -3), (0, 1), (5, -3), (9, 0), (-6, 2.4), (5, 2), (1, -4))):
            cv.ell(px + a, py - 2 + b, 2.4, 1.5, ((246, 214, 130), (92, 34, 24), (246, 214, 130), (70, 118, 52))[i % 4])
        cv.circ(x + d * 4, y - 26, 1.6, (52, 54, 62))
        cv.circ(x + d * 4, y - 16, 1.6, (52, 54, 62))
    cv.poly([(x - 9, y - 47), (x + 9, y - 47), (x + 3, y - 39), (x, y - 33), (x - 3, y - 39)], (190, 36, 40))
    cv.ell(x, y - 55, 10, 11, (232, 180, 138))
    cv.ell(x + 6, y - 54, 4, 8, (200, 140, 104))
    cv.rect(x - 11, y - 72, 22, 10, white, 2)
    cv.ell(x - 7, y - 76, 7, 7, white)
    cv.ell(x + 7, y - 76, 7, 7, sh)
    cv.ell(x, y - 79, 8, 8, white)


def _pizza_rack(cv, x, y0, y1, r):
    """Tall wire stand, most levels holding a black pizza tray."""
    cv.ell(x, y1 + 2, r + 4, 5, (12, 12, 16, 190))
    for i in range(9):
        y = y0 + 12 + i * 14
        if i % 4 != 2:
            cv.ell(x, y, r - 1, 4.4, (14, 14, 18))
            cv.ell(x, y - 1, r - 4, 2.6, (60, 63, 72))
        cv.rect(x - r, y + 4, r * 2, 2, (186, 193, 200))
    for d in (-1, 1):
        cv.rect(x + d * r - 2, y0, 4, y1 - y0, (110, 118, 128))
        cv.rect(x + d * r - 2, y0, 2, y1 - y0, (238, 243, 247))
    cv.rect(x - r, y0, r * 2, 3, (206, 212, 218))
    cv.rect(x - r - 4, y1 - 2, r * 2 + 8, 4, (150, 158, 168))


def draw_counter(surf):
    cached("counter_tiles", lambda: Tiled(art("counter", _make_counter))).draw(surf, (0, 184))


# ----------------------------------------------------------------- customers
SKINS = [(255, 220, 188), (246, 200, 160), (226, 172, 128), (196, 138, 96), (152, 102, 70), (112, 74, 54)]
HAIRS = [(58, 42, 42), (96, 62, 44), (150, 96, 54), (222, 178, 96), (190, 90, 52), (40, 36, 46)]
TOPS = [(176, 40, 46), (66, 96, 144), (214, 160, 96), (70, 118, 52), (124, 70, 126), (226, 104, 84), (40, 56, 92), (236, 232, 224)]

# archetypes: (outfit, hair, hat, extra) options
PEOPLE = [
    ("surfer", ["wetsuit"], ["shaggy"], [None], ["board"]),
    ("grandma", ["cardigan"], ["bun"], [None], ["glasses pearls"]),
    ("tourist", ["hawaiian"], ["short"], ["straw"], ["camera"]),
    ("kid", ["stripes"], ["short", "shaggy"], ["cap"], [""]),
    ("tradie", ["hivis"], ["short"], ["cap", None], ["beard", ""]),
    ("local", ["dress", "stripes"], ["long", "pony"], [None], ["earrings"]),
    ("grandpa", ["cardigan"], ["bald"], [None, "flat"], ["glasses moustache"]),
    ("hiker", ["flannel"], ["short", "pony"], ["beanie"], ["pack"]),
    ("girl", ["plain", "dress"], ["pigtails"], [None], [""]),
    ("tourist", ["dress"], ["long", "bob"], ["straw"], ["sunnies"]),
    ("local", ["hoodie"], ["curly", "bob"], [None], ["phones", ""]),
    ("fisher", ["raincoat"], ["short"], ["bucket"], ["beard"]),
    ("local", ["hoodie", "cardigan"], ["hijab"], [None], [""]),
    ("surfer", ["hoodie"], ["long", "shaggy"], ["beanie", None], ["board"]),
    ("local", ["flannel", "plain"], ["curly", "short"], [None], ["beard glasses", "glasses"]),
]


def _person(look):
    r = random.Random(look * 7919 + 13)
    kind, outfits, hairs, hats, extras = PEOPLE[look % len(PEOPLE)]
    p = dict(kind=kind, outfit=r.choice(outfits), hair=r.choice(hairs), hat=r.choice(hats), extra=r.choice(extras) or "",
             skin=r.choice(SKINS), top=r.choice(TOPS), top2=r.choice(TOPS), hatc=r.choice(TOPS[:7]), kid=kind in ("kid", "girl"),
             id=look, seed=look, low=7 if look % 3 == 1 and kind not in ("kid", "girl") else 0)
    p["hairc"] = r.choice(HAIRS if p["skin"] in SKINS[:3] else [HAIRS[0], HAIRS[1], HAIRS[5]])
    if kind == "surfer":
        p["hairc"] = (228, 186, 104) if p["skin"] in SKINS[:3] else HAIRS[1]
    if kind in ("grandma", "grandpa"):
        p["hairc"] = r.choice([(236, 234, 232), (206, 206, 212)])
        p["top"] = r.choice([TOPS[1], TOPS[3], TOPS[4], (190, 112, 104)])
    if p["top2"] == p["top"]:
        p["top2"] = CREAM
    if kind == "fisher":
        p["top"], p["hatc"] = (244, 194, 70), (94, 128, 112)
    if p["outfit"] == "wetsuit":
        p["top"] = (50, 58, 74)
    if p["outfit"] == "hivis":
        p["top"] = r.choice([(250, 140, 60), (214, 224, 74)])
        p["hatc"] = TOPS[6]
    return p


def _expr(mood, state):
    if state == "happy":
        return "joy"
    if state == "angry":
        return "rage"
    return "happy" if mood > 0.62 else "neutral" if mood > 0.36 else "impatient" if mood > 0.16 else "angry"


def _paint_person(p, pose):
    """Someone from the thighs up, 132 x 200, all but the face (that is done in pixels)."""
    cv = body = Canvas(132, 200, 0, 0)
    X = 66
    kid = p["kid"]
    hy, sh, hw = (96, 130, 27) if kid else (57 + p["low"], 95 + p["low"], 39)
    heads = Zoom(body, _HEAD_K[kid], X, hy + 30)      # the head is laid out a little large
    skin = p["skin"]
    skin_d = mix(skin, (150, 60, 50), 0.22)
    top, top_d = p["top"], dark(p["top"], 0.16)
    hc, hc_d = p["hairc"], dark(p["hairc"], 0.22)
    hair, hat, ex, outfit = p["hair"], p["hat"], p["extra"], p["outfit"]
    rx, ry = 26, 28

    # ---- behind the body
    if "board" in ex:
        c = p["hatc"]
        pts = [(20, 14), (34, 40), (38, 90), (36, 200), (6, 200), (3, 90), (8, 40)]
        cv.poly(pts, light(c, 0.72), True)
        cv.poly([(20, 16), (25, 40), (26, 200), (15, 200), (15, 40)], c)
        cv.line([(20.5, 20), (20.5, 200)], CREAM, 1.4)
    if "pack" in ex:
        cv.rect(X - 43, sh - 10, 86, 92, dark(p["top2"], 0.2), 16)
        cv.rect(X - 40, sh - 22, 80, 18, p["hatc"], 9)
    cv = heads
    if hair == "long":
        cv.poly([(X - 28, hy - 8), (X - 33, hy + 26), (X - 32, sh + 26), (X, sh + 30), (X + 32, sh + 26), (X + 33, hy + 26), (X + 28, hy - 8), (X, hy - 30)], hc_d, True)
    elif hair == "bob":
        cv.poly([(X - 28, hy - 10), (X - 34, hy + 20), (X - 24, hy + 30), (X + 24, hy + 30), (X + 34, hy + 20), (X + 28, hy - 10), (X, hy - 30)], hc_d, True)
    elif hair == "pony":
        cv.poly([(X + 16, hy - 22), (X + 38, hy - 10), (X + 42, hy + 20), (X + 34, hy + 44), (X + 27, hy + 18), (X + 20, hy)], hc_d, True)
    elif hair == "curly":
        for a in range(0, 360, 30):
            r = 12.5
            cv.circ(X + 24 * math.cos(math.radians(a)), hy - 7 + 24 * math.sin(math.radians(a)) * (1 if a > 180 else 0.75), r, hc_d)
    elif hair == "pigtails":
        for d in (-1, 1):
            cv.poly([(X + d * 22, hy - 4), (X + d * 38, hy - 4), (X + d * 41, hy + 16), (X + d * 34, hy + 32), (X + d * 28, hy + 14)], hc, True)
            cv.circ(X + d * 27, hy + 1, 4, p["hatc"])
    elif hair == "bun":
        cv.circ(X, hy - 32, 12, hc_d)
        cv.circ(X - 1, hy - 34, 10, hc)
    elif hair == "hijab":
        cv.poly([(X - 32, hy), (X - 34, sh + 8), (X, sh + 18), (X + 34, sh + 8), (X + 32, hy), (X, hy - 34)], dark(p["hatc"], 0.12), True)

    # ---- torso
    cv = body
    def torso(c, col=(255, 255, 255)):
        c.rect(X - hw, sh, hw * 2, 120, col, tl=22, tr=22, bl=0, br=0)
        c.poly([(X - 13, sh - 5), (X + 13, sh - 5), (X + hw - 6, sh + 8), (X - hw + 6, sh + 8)], col)

    def paint(c):
        c.rect(0, 0, 132, 200, top)
        if outfit == "stripes":
            for k in range(0, 9):
                c.rect(0, sh + 6 + k * 13, 132, 6, light(p["top2"], 0.1))
        elif outfit == "hawaiian":
            r = random.Random(p["seed"])
            for k in range(26):
                x, y = 24 + (k % 5) * 20 + r.uniform(-3, 3) + (k // 5 % 2) * 8, sh + 6 + (k // 5) * 17
                f = (CREAM, light(p["top2"], 0.3))[k % 2]
                for a in range(5):
                    c.circ(x + 3.4 * math.cos(a * TAU / 5), y + 3.4 * math.sin(a * TAU / 5), 2.6, f)
                c.circ(x, y, 1.7, (246, 190, 80))
            c.line([(X, sh), (X, 200)], top_d, 1.6)
        elif outfit == "flannel":
            for k in range(8):
                c.rect(20 + k * 14, 0, 5, 200, (*dark(top, 0.4), 120))
                c.rect(0, sh + 3 + k * 14, 132, 5, (*dark(top, 0.4), 120))
                c.rect(28 + k * 14, 0, 1.5, 200, (255, 246, 220, 130))
            c.rect(X - 3.5, 0, 7, 200, top_d)
            for k in range(5):
                c.circ(X, sh + 16 + k * 16, 1.8, CREAM)
        elif outfit == "cardigan":
            c.poly([(X - 13, 0), (X + 13, 0), (X + 7, 200), (X - 7, 200)], CREAM)
            c.line([(X - 14, sh - 6), (X - 7, 200)], top_d, 3)
            c.line([(X + 14, sh - 6), (X + 7, 200)], top_d, 3)
            for k in range(4):
                c.circ(X + 13 - k, sh + 34 + k * 15, 2.1, light(top, 0.6))
        elif outfit == "wetsuit":
            c.rect(X - hw, sh, 15, 120, p["hatc"])
            c.rect(X + hw - 15, sh, 15, 120, p["hatc"])
            c.line([(X, sh), (X, sh + 44)], STEEL, 2)
            c.rect(X - 2, sh + 42, 4, 8, STEEL_L, 1.5)
        elif outfit == "hivis":
            c.rect(0, sh + 40, 132, 60, TOPS[6])
            for y in (sh + 28, sh + 46):
                c.rect(0, y, 132, 7, (232, 236, 230))
            for d in (-1, 1):
                c.rect(X + d * 22 - 3.5, 0, 7, sh + 30, (232, 236, 230))
        elif outfit == "raincoat":
            c.line([(X, sh), (X, 200)], top_d, 2.5)
            for k in range(4):
                c.rect(X - 6, sh + 18 + k * 18, 12, 4, (120, 88, 58), 2)
        elif outfit == "dress":
            c.poly([(X - 18, 0), (X + 18, 0), (X + 13, sh + 14), (X, sh + 20), (X - 13, sh + 14)], skin)
            for k in range(30):
                c.circ(28 + (k % 6) * 15 + (k // 6 % 2) * 7, sh + 27 + (k // 6) * 14, 1.9, light(top, 0.65))
        elif outfit == "hoodie":
            c.rect(X - 21, sh + 50, 42, 40, top_d, 8)
        elif outfit == "plain":
            c.circ(X, sh + 36, 11, light(p["top2"], 0.2))
            c.line([(X - 6, sh + 38), (X - 2, sh + 33), (X + 2, sh + 38), (X + 6, sh + 33)], top, 2, True)
        elif outfit == "polo":
            c.line([(X, sh), (X, sh + 30)], light(top, 0.2), 2)
        elif outfit == "whites":
            for d in (-9, 9):
                for k in range(5):
                    c.circ(X + d, sh + 18 + k * 15, 2, (110, 112, 120))
        elif outfit == "vest":
            for d in (-1, 1):
                c.poly([(X + d * 12, 0), (X + d * hw, 0), (X + d * hw, 200), (X + d * 2, 200), (X + d * 2, sh + 46)], (32, 33, 39))
        for d in (-1, 1):               # creases running in from the arms
            c.line([(X + d * (hw - 6), sh + 42), (X + d * (hw - 20), sh + 50), (X + d * (hw - 27), sh + 62)], (*dark(top, 0.5), 90), 2.6, True)
            c.line([(X + d * (hw - 9), sh + 24), (X + d * (hw - 17), sh + 33)], (*dark(top, 0.5), 80), 2.4, True)
    cv.masked(torso, paint)
    if "apron" in ex:
        cv.rect(X - 25, sh + 34, 50, 90, (24, 25, 30), 4)
        cv.rect(X - 25, sh + 34, 50, 3, (72, 75, 84), 1)
        for d in (-1, 1):
            cv.line([(X + d * 22, sh + 36), (X + d * 12, sh - 4)], (24, 25, 30), 4)
    # neck and collar
    cv.rect(X - 9, hy + 16, 18, sh - hy - 8, skin_d, 7)
    if outfit in ("plain", "stripes"):
        cv.arc(X, sh - 5, 13, 9, 0, 180, top_d, 3)
    elif outfit in ("hawaiian", "flannel", "hivis", "polo", "vest"):
        for d in (-1, 1):
            cv.poly([(X + d * 8, sh - 9), (X + d * 19, sh - 3), (X + d * 12, sh + 11), (X, sh + 4)], light(top, 0.14))
    elif outfit == "hoodie":
        cv.poly([(X - 22, sh - 4), (X - 10, sh + 11), (X + 10, sh + 11), (X + 22, sh - 4), (X + 12, sh + 2), (X - 12, sh + 2)], top_d, True)
        for d in (-1, 1):
            cv.line([(X + d * 7, sh + 9), (X + d * 8, sh + 28)], CREAM, 1.8)
    elif outfit in ("wetsuit", "raincoat", "whites"):
        cv.rect(X - 13, sh - 9, 26, 10, top_d, 4)
    if "pack" in ex:
        for d in (-1, 1):
            cv.line([(X + d * 21, sh - 1), (X + d * 24, sh + 46)], dark(p["top2"], 0.35), 6)
    if "pearls" in ex:
        for k in range(9):
            a = math.pi * k / 8
            cv.circ(X + 13 * math.cos(a), sh - 3 + 10 * math.sin(a), 2.2, (255, 252, 244))
    if "camera" in ex:
        for d in (-1, 1):
            cv.line([(X + d * 13, sh - 1), (X + d * 12, sh + 38)], (92, 66, 56), 2.4)
        cv.rect(X - 15, sh + 35, 30, 20, INK, 4)
        cv.rect(X - 6, sh + 31, 12, 6, INK, 2)
        cv.circ(X, sh + 45, 7.5, STEEL)
        cv.circ(X, sh + 45, 5, (70, 110, 140))
        cv.circ(X - 1.6, sh + 43.4, 1.5, (240, 250, 255))
    if "phones" in ex:
        cv.arc(X, sh - 7, 19, 13, 0, 180, INK, 4)
        for d in (-1, 1):
            cv.ell(X + d * 18, sh, 6, 7.5, p["hatc"])

    # ---- arms
    bare = outfit in ("dress", "hawaiian", "plain", "stripes", "hivis", "polo")
    sleeve = skin if outfit == "dress" else (p["hatc"] if outfit == "wetsuit" else top)
    sw = 13 if kid else 17

    def arm(pts):
        s, e, h = pts
        cv.line([s, e, h], dark(skin if bare else sleeve, 0.42), sw - 1.6)
        cv.line([s, e, h], skin if bare else sleeve, sw - 4)
        if bare and outfit != "dress":
            m = (s[0] + (e[0] - s[0]) * 0.62, s[1] + (e[1] - s[1]) * 0.62)
            cv.line([s, m], dark(sleeve, 0.2), sw + 1.5)
            cv.line([s, m], sleeve, sw - 0.8)
        cv.circ(*h, sw * 0.5, skin_d)
        cv.circ(h[0], h[1] - 0.6, sw * 0.5 - 1, skin)
    ax = hw - 5
    if pose == "up":
        for d in (-1, 1):
            arm(((X + d * ax, sh + 13), (X + d * (hw + 13), sh - 3), (X + d * (hw + 12), sh - 32)))
    elif pose in ("work", "work2"):
        q = 5 if pose == "work2" else 0
        arm(((X - ax, sh + 13), (X - hw - 5, sh + 48), (X - 18 + q, sh + 66 - q)))
        arm(((X + ax, sh + 13), (X + hw + 5, sh + 48), (X + 12 + q, sh + 62 + q)))
    elif pose == "crossed":
        y = sh + (40 if kid else 50)
        arm(((X - ax, sh + 13), (X - hw - 4, y), (X + 13, y - 1)))
        arm(((X + ax, sh + 13), (X + hw + 4, y + 2), (X - 11, y - 8)))
    else:
        for d in (-1, 1):
            arm(((X + d * ax, sh + 13), (X + d * (hw + 6), min(168, sh + 48)), (X + d * 19, 183)))

    # ---- head
    cv = heads
    neck = Canvas(132, 200)
    neck.ell(X + 3, hy + 31, 15, 8, (40, 20, 30, 130))
    body.surf.blit(_blur(neck.surf, 9), (0, 0))
    if hair not in ("hijab",):
        for d in (-1, 1):
            cv.ell(X + d * 26, hy + 4, 5, 6.5, skin_d if d > 0 else skin)
            if "earrings" in ex:
                cv.circ(X + d * 27, hy + 13, 2.8, (246, 196, 84))
    cv.ell(X, hy + 2, rx, ry, skin_d)
    cv.masked(lambda c: c.ell(X, hy + 2, rx, ry, (255, 255, 255)), lambda c: c.ell(X - 2.5, hy, rx + 0.5, ry, skin))
    if "beard" in ex:
        def shape(c):
            c.ell(X, hy + 2, rx + 1, ry + 2, (255, 255, 255))
        cv.masked(shape, lambda c: c.poly([(X - 30, hy + 2), (X - 21, hy + 5), (X - 15, hy + 11), (X, hy + 8), (X + 15, hy + 11),
                                           (X + 21, hy + 5), (X + 30, hy + 2), (X + 28, hy + 40), (X - 28, hy + 40)], hc))

    # ---- hair in front
    fringe = {"shaggy": [(24, -2), (19, -9), (13, -5), (6, -11), (-3, -6), (-10, -12), (-17, -5), (-24, 0)],
              "short": [(25, -3), (22, -11), (10, -15), (-4, -13), (-15, -14), (-22, -9), (-25, -1)],
              "curly": [(25, -4), (18, -13), (8, -11), (-2, -14), (-12, -11), (-20, -13), (-25, -4)],
              }.get(hair, [(26, 4), (22, -8), (12, -16), (-6, -17), (-16, -11), (-22, -4), (-26, 6)])
    if hair == "bald":
        for d in (-1, 1):
            cv.poly([(X + d * 25, hy - 12), (X + d * 31, hy - 4), (X + d * 30, hy + 8), (X + d * 25, hy + 9), (X + d * 23, hy)], hc, True)
        cv.ell(X - 9, hy - 17, 6, 3, light(skin, 0.45))
    elif hair == "hijab":
        c = p["hatc"]
        t2 = Zoom(Canvas(132, 200), _HEAD_K[kid], X, hy + 30)
        t2.ell(X, hy + 1, 31, 35, c)
        t2.arc(X + 2, hy + 2, 27, 31, 190, 265, light(c, 0.2), 2.5)
        pygame.draw.ellipse(t2.surf, (0, 0, 0, 0), [*(int(v) for v in t2._pt((X - 21, hy - 17))), int(42 * t2.s), int(46 * t2.s)])
        cv.surf.blit(t2.surf, (0, 0))
        cv.poly([(X - 27, hy + 20), (X + 27, hy + 20), (X + 31, sh + 6), (X + 6, sh + 20), (X - 31, sh + 6)], c, True)
        cv.line([(X - 22, hy + 30), (X, sh + 2), (X + 24, sh)], dark(c, 0.14), 2, True)
        cv.masked(lambda k: k.ell(X, hy + 5, 20.5, 24, (255, 255, 255)), lambda k: k.ell(X - 1, hy + 2, rx, ry, skin))
    else:
        cap = [(X + 28.5 * math.cos(math.radians(a)), hy - 1 + 31 * math.sin(math.radians(a))) for a in range(180, 361, 12)]
        cv.poly(cap + smooth([(X + a, hy + b) for a, b in fringe], False), hc)
        cv.arc(X - 2, hy, 21, 24, 215, 268, light(hc, 0.28), 2.6)
        if hair == "curly" and not hat:
            for a in range(190, 360, 24):
                cv.circ(X + 23 * math.cos(math.radians(a)), hy - 6 + 24 * math.sin(math.radians(a)), 9, hc)
            for a in range(205, 340, 32):
                cv.arc(X + 23 * math.cos(math.radians(a)), hy - 7 + 24 * math.sin(math.radians(a)), 4.5, 4.5, 190, 300, light(hc, 0.2), 1.7)
        if hair == "shaggy":
            for d in (-1, 1):
                cv.poly([(X + d * 24, hy - 12), (X + d * 31, hy + 2), (X + d * 33, hy + 16), (X + d * 26, hy + 12), (X + d * 24, hy + 2)], hc, True)
        if hair in ("long", "bob"):
            e = 24 if hair == "bob" else sh - hy + 22
            for d in (-1, 1):
                cv.poly([(X + d * 21, hy - 14), (X + d * 30, hy - 4), (X + d * 33, hy + e * 0.6), (X + d * 28, hy + e), (X + d * 22, hy + e * 0.7), (X + d * 25, hy + 6)], hc, True)

    # ---- hats
    c, c_d = p["hatc"], dark(p["hatc"], 0.2)
    dome = [(X + 29 * math.cos(math.radians(a)), hy - 9 + 26 * math.sin(math.radians(a))) for a in range(180, 361, 12)]
    if hat == "cap":
        cv.poly(dome, c)
        cv.poly([(X + 9, hy - 9), (X + 8, hy - 33), (X, hy - 35), (X - 8, hy - 33), (X - 9, hy - 9)], light(c, 0.75))
        cv.circ(X, hy - 21, 5, c)
        cv.circ(X, hy - 35, 2.6, c_d)
        cv.poly([(X - 28, hy - 11), (X, hy - 15), (X + 28, hy - 11), (X + 31, hy - 5), (X, hy - 7), (X - 31, hy - 5)], c_d, True)
    elif hat == "beanie":
        cv.circ(X, hy - 39, 7.5, light(c, 0.7))
        cv.poly(dome, c)
        for d in (-14, 0, 14):
            cv.line([(X + d * 0.5, hy - 33), (X + d, hy - 14)], c_d, 1.5)
        cv.rect(X - 30, hy - 18, 60, 12, light(c, 0.25), 6)
    elif hat == "straw":
        s = (240, 206, 138)
        cv.ell(X, hy - 9, 45, 9, dark(s, 0.16))
        cv.ell(X, hy - 11, 45, 8.5, s)
        cv.poly([(X - 26, hy - 11), (X - 23, hy - 32), (X - 8, hy - 38), (X + 8, hy - 38), (X + 23, hy - 32), (X + 26, hy - 11), (X, hy - 8)], light(s, 0.15), True)
        cv.poly([(X - 26, hy - 17), (X, hy - 14), (X + 26, hy - 17), (X + 26, hy - 10), (X, hy - 7), (X - 26, hy - 10)], c)
    elif hat == "bucket":
        cv.poly([(X - 24, hy - 12), (X - 20, hy - 36), (X + 20, hy - 36), (X + 24, hy - 12)], c)
        cv.rect(X - 20, hy - 39, 40, 9, c, 5)
        cv.poly([(X - 24, hy - 17), (X + 24, hy - 17), (X + 37, hy - 4), (X, hy - 7), (X - 37, hy - 4)], light(c, 0.14))
        cv.line([(X - 24, hy - 17), (X + 24, hy - 17)], c_d, 2)
    elif hat == "toque":
        w = (248, 247, 243)
        for a, b, q in ((-14, -40, 13), (14, -40, 13), (0, -45, 15)):
            cv.circ(X + a, hy + b, q, w)
        cv.rect(X - 22, hy - 38, 44, 26, w, 3)
        for a in (-12, 0, 12):
            cv.line([(X + a, hy - 36), (X + a, hy - 20)], (206, 204, 198), 2)
        cv.rect(X - 25, hy - 20, 50, 10, (226, 224, 218), 3)
    elif hat == "flat":
        cv.poly([(X - 30, hy - 12), (X - 27, hy - 28), (X, hy - 34), (X + 27, hy - 28), (X + 30, hy - 12), (X, hy - 16)], (122, 112, 110), True)
        cv.poly([(X - 25, hy - 13), (X, hy - 18), (X + 25, hy - 13), (X + 22, hy - 8), (X, hy - 11), (X - 22, hy - 8)], (90, 82, 84), True)
    if "sunnies" in ex:
        for d in (-1, 1):
            cv.rect(X + d * 10 - 8, hy - 21, 16, 10, INK, 4)
            cv.line([(X + d * 10 - 4, hy - 14), (X + d * 10, hy - 18)], (120, 150, 170), 1.6)
        cv.line([(X - 4, hy - 18), (X + 4, hy - 18)], INK, 2)
    return body


# ------------------------------------------------------------- faces, by hand
def _face(s, p, expr, blink, c, y, tiny=False):
    """Eyes, brows, nose and mouth as deliberate pixels, mirrored about column c."""
    skin = p["skin"]
    ink, low = (30, 22, 26), mix(skin, (74, 30, 34), 0.42)
    hc = p["hairc"]
    brow = mix(hc, (30, 22, 26), 0.35) if hc[0] < 190 else mix(hc, (110, 84, 70), 0.55)
    lip = mix(skin, (138, 30, 38), 0.74) if sum(skin) > 440 else (92, 34, 38)
    white, teeth = (250, 246, 240), (255, 254, 250)
    iris = ((66, 42, 30), (46, 92, 88), (48, 84, 124), (82, 56, 32))[p["seed"] % 4] if sum(skin) > 440 else (40, 26, 22)

    def two(col, pts):                      # (columns from the centre line, rows from the eyes)
        for i, j in pts:
            for x in (c + i, c - 1 - i):
                s.set_at((x, y + j), col)

    def one(col, pts):
        for i, j in pts:
            s.set_at((c + i, y + j), col)
    shut = blink or expr == "joy"
    if tiny:
        two(brow, [(1, -2), (2, -2), (3, -2)])
        two(low if shut else ink, [(2, 0)])
        if not shut:
            two(white, [(1, 0), (3, 0)])
        one(low, [(0, 2)])
        two(lip, [(0, 4), (1, 4)])
        return
    if "beard" not in p["extra"]:
        two(mix(skin, (226, 84, 78), 0.55 if expr in ("angry", "rage") else 0.34), [(6, 4), (7, 4), (6, 5)] if expr != "neutral" else [(6, 4), (7, 4)])
    if expr == "joy":
        two(ink, [(2, 1), (3, 0), (4, 0), (5, 1)])
    elif blink:
        two(ink, [(2, 0), (3, 1), (4, 1), (5, 1), (6, 0)])
    else:
        two(ink, [(2, -1), (3, -1), (4, -1), (5, -1), (6, 0)])
        two(white, [(2, 0), (5, 0)])
        two(iris, [(3, 0), (4, 0)])
        two(ink, [(3, 0)])
        if expr in ("happy", "neutral"):
            two(white, [(5, 1)])
            two(iris, [(3, 1), (4, 1)])
            two(low, [(3, 2), (4, 2)])
            one(white, [(3, 0), (-5, 0)])
        else:
            two(low, [(2, 1), (3, 1), (4, 1), (5, 1)])
        if p["kind"] in ("local", "girl", "grandma"):
            two(ink, [(6, -1), (7, -2)])
    two(brow, {"joy": [(2, -4), (3, -5), (4, -5), (5, -5), (6, -4)], "happy": [(2, -3), (3, -4), (4, -4), (5, -4), (6, -3)],
               "neutral": [(2, -3), (3, -3), (4, -3), (5, -3), (6, -3)], "impatient": [(1, -2), (2, -3), (3, -3), (4, -3), (5, -4), (6, -4)],
               "angry": [(1, -2), (2, -2), (3, -3), (4, -3), (5, -4), (6, -4), (2, -3)],
               "rage": [(1, -1), (2, -2), (1, -2), (3, -3), (4, -3), (5, -4), (6, -5), (2, -3)]}[expr])
    one(low, [(0, 1), (0, 2), (0, 3), (1, 4), (0, 5), (-1, 5), (-2, 4)])
    one(light(skin, 0.4), [(-1, 2), (-1, 3), (-1, 4)])
    if "glasses" in p["extra"]:
        rim = (58, 46, 48)
        two(rim, [(i, -2) for i in range(2, 7)] + [(i, 3) for i in range(2, 7)] + [(1, j) for j in range(-1, 3)] + [(7, j) for j in range(-1, 3)] + [(0, 0), (8, 0), (9, -1)])
        two((230, 238, 244), [(5, 2)])
    m = 8
    if "moustache" in p["extra"]:
        two(p["hairc"], [(0, 6), (1, 6), (2, 6), (3, 6), (4, 7), (2, 7), (3, 7), (5, 7)])
        m = 9
    if expr == "joy":
        two(ink, [(4, m - 1), (3, m)])
        two(teeth, [(i, m - 1) for i in range(4)])
        two((92, 28, 34), [(0, m), (1, m), (2, m), (1, m + 1), (0, m + 1)])
        two((206, 96, 92), [(0, m + 1)])
    elif expr == "happy":
        two(lip, [(0, m), (1, m), (2, m), (3, m), (4, m - 1)])
        two(light(lip, 0.3), [(0, m + 1), (1, m + 1)])
    elif expr == "neutral":
        two(lip, [(0, m), (1, m), (2, m), (3, m)])
        two(low, [(0, m + 2)])
    elif expr == "impatient":
        one(lip, [(-4, m + 1), (-3, m), (-2, m), (-1, m), (0, m), (1, m), (2, m), (3, m - 1)])
        two(low, [(0, m + 2)])
    elif expr == "angry":
        two(lip, [(0, m - 1), (1, m - 1), (2, m), (3, m), (4, m + 1)])
        two(low, [(0, m + 2), (0, -1)])
    else:
        two(ink, [(i, m - 2) for i in range(4)] + [(i, m + 1) for i in range(4)] + [(4, m - 1), (4, m)])
        two(teeth, [(i, j) for i in range(4) for j in (m - 1, m)])
        two((186, 176, 172), [(1, m - 1), (1, m), (3, m - 1), (3, m)])
        two(low, [(0, -1)])


POSES = {"joy": "up", "impatient": "crossed", "angry": "crossed", "rage": "crossed"}


def _figure(p, pose, k=1.0):
    """Un-enlarged body without a face, k times customer size, before outlining."""
    return cached(("figure", p["id"], pose, k), lambda: _pix(_volume(_paint_person(p, pose).done(k), blur=9 * k)))


def _portrait(p, pose, expr="neutral", blink=False, k=1.0):
    s = _figure(p, pose, k).copy()
    hy = _HEAD_Y[p["kid"]] + 30 - 26 * _HEAD_K[p["kid"]]
    _face(s, p, expr, blink, s.get_width() // 2, round((hy + p["low"]) * k / 2), k < 0.8)
    if "polo" in p["outfit"]:               # little white g on the chest
        x, y = int((66 + 17) * k / 2), int((_HEAD_Y[0] + p["low"] + 66) * k / 2)
        dots(s, (238, 243, 247), [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 2)] if k < 0.8 else
             [(x, y), (x + 1, y - 1), (x + 2, y), (x + 1, y + 1), (x + 2, y + 1), (x + 2, y + 2), (x + 1, y + 3), (x, y + 3)])
    return outline(s)


_HEAD_Y, _HEAD_K = (57, 96), (0.86, 0.94)
_people = OrderedDict()


def _customer_sprite(look, expr, blink):
    key = (look, expr, blink)
    s = _people.get(key)
    if s is None:
        s = _people[key] = _conv(enlarge(_portrait(_person(look), POSES.get(expr, "idle"), expr, blink)))
        s.set_alpha(255, pygame.RLEACCEL)       # quick to draw where solid or empty
        while len(_people) > 48:
            _people.popitem(last=False)
    else:
        _people.move_to_end(key)
    return s


def _bitmap(rows, cols):
    """Tiny sprite from rows of characters."""
    s = pygame.Surface((len(rows[0]), len(rows)), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in cols:
                s.set_at((x, y), cols[ch])
    return s


def _make_heart():
    return outline(_bitmap(["rr.rr", "rwrrr", "rrrrd", ".rrd.", "..d.."], {"r": (214, 54, 58), "w": (252, 200, 190), "d": (150, 30, 40)}), (56, 16, 24))


def _make_sweat():
    return outline(_bitmap([".b.", ".b.", "bwb", "bbb"], {"b": (74, 142, 224), "w": (214, 234, 250)}), (24, 58, 128))


def draw_customer(surf, look, cx, bottom, mood, state, t):
    look = int(look) % 100000
    expr = _expr(mood, state)
    ph = (look * 0.618) % 1 * 6
    blink = expr != "joy" and (t + ph) % 3.7 < 0.13
    dx = dy = 0
    if expr == "joy":
        dy = -abs(math.sin(t * 6 + ph)) * 7
    elif expr == "rage":
        dx = 2 if int(t * 14) % 2 else 0
    else:                                   # breathing, or an impatient foot
        dy = 2 if math.sin(t * {"impatient": 5, "angry": 9}.get(expr, 1.8) + ph) > 0.2 else 0
    x, y = snap(cx - 68 + dx), snap(bottom - 192 + dy)
    surf.blit(_customer_sprite(look, expr, blink), (x, y))
    head = y + (94 if _is_kid(look) else 64)
    if expr == "joy":
        for i in range(3):
            k = (t * 0.7 + i / 3) % 1
            if k < 0.85:
                show(surf, art("heart", _make_heart), cx - 7 + (-36, 32, -8)[i] + math.sin(k * 7 + i) * 4, head - (20, 20, 40)[i] - k * 34)
    elif expr == "rage":
        for d in (-1, 1):
            for i in range(2):
                k = (t * 1.2 + i / 2) % 1
                _wisp(surf, cx + d * (32 + k * 15), head - 4 - k * 14, 3 + int(k * 4), 1 - k, (238, 243, 247))
    elif expr == "impatient" and look % 2:
        show(surf, art("sweat", _make_sweat), cx + 26, head - 16 + (t * 6 + ph) % 8)


def _is_kid(look):
    return PEOPLE[look % len(PEOPLE)][0] in ("kid", "girl")


# --------------------------------------------------------------------- staff
def _crew(i, **k):
    return dict(dict(id=("staff", i), seed=i, kind="staff", kid=False, low=0, hat=None, extra="", hair="short", outfit="polo",
                     top=(40, 42, 49), top2=CREAM, hatc=(40, 42, 49)), **k)


CREW = (_crew(0, skin=SKINS[1], hairc=HAIRS[1], hat="toque", outfit="whites", top=(244, 243, 239), extra="apron"),
        _crew(1, skin=SKINS[4], hairc=HAIRS[0], hair="curly", extra="apron"),
        _crew(2, skin=SKINS[0], hairc=HAIRS[4], hair="pony", extra="apron"),
        _crew(3, skin=SKINS[2], hairc=HAIRS[5], hat="cap", outfit="vest", top=(246, 246, 244), hatc=(226, 226, 222), extra="beard"))
_POSTS = ((26, 0), (146, 1), (348, 2))      # who stands where along the back serveries
_SERVERY_Y, _CREW_K = 232, 0.62


def draw_staff(surf, t, busy):
    """Staff at the pizza bench and the servery, in the middle distance."""
    for n, (x, who) in enumerate(_POSTS):
        ph = t * (3.4 if busy else 1.3) + n * 0.7
        step = int(ph) % 2 if busy or int(ph) % 6 < 3 else 0
        blink = (t + n * 1.3) % 4.1 < 0.14
        s = art(("crew", who, step, blink), lambda: _portrait(CREW[who], ("work", "work2")[step], "neutral", blink, _CREW_K))
        drop = 2 if int(ph * 0.5) % 2 else 0
        crop = 2 * int(166 * _CREW_K / 2) - drop
        x0 = snap(x - s.get_width() / 2)
        surf.blit(s, (x0, _SERVERY_Y - crop), (0, 0, s.get_width(), crop))
        prop = art(("prop", n % 3), lambda: _make_prop(n % 3))
        show(surf, prop, x - prop.get_width() / 2 + step * 2, _SERVERY_Y + 4 - prop.get_height())


def _make_prop(n):
    """What each of them is working on: a pizza, a tray of toppings, a platter of chips."""
    if n == 0:
        return _bitmap(["...cyycgyyc...", ".cyrryygyrryc.", "cyygyrryyryyyc", ".ccyyyryygycc.", "...cccccccc..."],
                       {"c": (184, 122, 66), "y": (246, 214, 142), "r": (176, 40, 46), "g": (70, 118, 52)})
    if n == 1:
        return _bitmap(["..rr..gg..yy..", ".rrRrggGgyyYy.", "ssssssssssssss", "dddddddddddddd"],
                       {"r": (214, 54, 36), "R": (252, 142, 104), "g": (70, 118, 52), "G": (132, 168, 76), "y": (238, 200, 92), "Y": (252, 226, 142),
                        "s": (222, 228, 233), "d": (110, 118, 128)})
    return _bitmap(["....yYy.Yy....", "..YyyYyyYyYy..", "sYyYyYyyYyyYys", ".ssssssssssss.", "...dddddddd..."],
                   {"y": (222, 164, 62), "Y": (252, 226, 142), "s": (222, 228, 233), "d": (110, 118, 128)})


# ------------------------------------------------------------------ stations
_NAMES = {"fryer": "FRYER", "grill": "GRILL", "oven": "OVEN", "pot": "PASTA", "coffee": "COFFEE"}
_LAMP = {"fryer": (252, 200, 80), "grill": (238, 74, 50), "oven": (250, 142, 64), "pot": (92, 176, 220), "coffee": (132, 168, 76)}


def _make_station(name, unlocked):
    X, Y, w, h = data.STATION_RECTS[name]
    cv = Canvas(w + 8, h + 10, X - 4, Y - 4)
    cv.rect(X - 2, Y - 2, w + 4, h + 6, (14, 14, 18), 5)
    _steel(cv, X, Y, w, h, (234, 239, 243), (150, 158, 168), 4, len(name))
    cv.rect(X + 2, Y, w - 4, 2, (255, 254, 250))
    cv.rect(X, Y + h - 4, w, 4, (92, 100, 110), 2)
    # black control strip: pilot lamp, name and knobs
    cv.rect(X + 4, Y + 4, w - 8, 22, (14, 14, 18), 2)
    cv.rect(X + 6, Y + 6, w - 12, 18, (40, 42, 49), 1)
    cv.rect(X + 6, Y + 6, w - 12, 2, (72, 75, 84))
    for i in range(3 if w > 200 else 1):
        if name == "coffee" and i == 2:     # boiler pressure gauge
            cv.circ(X + w - 66, Y + 15, 9, (110, 118, 128))
            cv.circ(X + w - 66, Y + 15, 7, (250, 252, 253))
            cv.line([(X + w - 66, Y + 15), (X + w - 62, Y + 11)], (176, 40, 46), 2)
            break
        kx, ky = X + w - 20 - i * 23, Y + 15
        cv.circ(kx, ky + 1, 8.6, (14, 14, 18))
        cv.circ(kx, ky, 7, (186, 193, 200))
        cv.circ(kx - 1, ky - 1, 4.4, (238, 243, 247))
        a = -0.9 + i * 0.7
        cv.line([(kx, ky), (kx + 5.6 * math.sin(a), ky - 5.6 * math.cos(a))], (30, 31, 35), 2)
    for i in range(data.MAX_SLOTS[name]):
        x, y, sw, shh = data.slot_rect(name, i)
        cv.rect(x - 2, y - 2, sw + 4, shh + 4, (92, 100, 110), 4)
        cv.rect(x - 2, y, sw + 4, shh + 2, (250, 252, 253), 4)
        (_SLOTS[name] if i < unlocked else _locked)(cv, x, y, sw, shh)
    s = _pix(cv.done(), 0)
    tw = pygame.Surface((8, 8), pygame.SRCALPHA)
    pygame.draw.rect(tw, _LAMP[name], (0, 0, 3, 3))
    tw.set_at((0, 0), (255, 254, 250))
    s.blit(tw, (8, 8))
    letters(s, _NAMES[name], 18 + {"fryer": 14, "grill": 14, "oven": 12, "pot": 14, "coffee": 17}[name], 10, (255, 254, 250), gap=1)
    return s


def _locked(cv, x, y, w, h):
    """Blanking plate over a spot that has not been bought yet."""
    def paint(c):
        c.grad(x, y, w, h, (170, 177, 184, 255), (134, 142, 152, 255))
        for k in range(-int(h), int(w), 16):
            c.line([(x + k, y + h), (x + k + h, y)], (124, 132, 142), 5.5)
    cv.masked(lambda c: c.rect(x, y, w, h, (255, 255, 255), 4), paint)
    for a in (7, w - 7):
        for b in (7, h - 7):
            cv.circ(x + a, y + b, 2.6, (82, 88, 98))
            cv.circ(x + a - 0.6, y + b - 0.6, 1.4, (238, 243, 247))
    _padlock(cv, x + w / 2, y + h / 2)


def _padlock(cv, cx, cy, k=1.0, c=(52, 54, 62)):
    cv.arc(cx, cy - 4 * k, 6.5 * k, 8 * k, 180, 360, c, 3.4 * k)
    cv.rect(cx - 10.5 * k, cy - 4 * k, 21 * k, 16 * k, c, 3 * k)
    cv.rect(cx - 10.5 * k, cy - 4 * k, 21 * k, 2 * k, light(c, 0.3), 1)
    cv.circ(cx, cy + 2.6 * k, 2.6 * k, (222, 228, 233))
    cv.rect(cx - 1.2 * k, cy + 3 * k, 2.4 * k, 5 * k, (222, 228, 233), 1)


def _slot_fryer(cv, x, y, w, h):
    cv.rect(x, y, w, h, (70, 76, 86), 4)
    cv.rect(x + 4, y + 5, w - 8, h - 9, (74, 34, 14), 4)

    def oil(c):
        c.grad(x, y + 9, w, h - 12, (146, 84, 24, 255), (214, 144, 48, 255))
        rnd = random.Random(int(x))
        for _ in range(16):                 # slow golden ripples
            a, b = x + rnd.uniform(6, w - 18), y + rnd.uniform(14, h - 12)
            c.rect(a, b, rnd.uniform(6, 16), 2, rnd.choice([(238, 186, 88), (238, 186, 88), (172, 102, 30)]))
    cv.masked(lambda c: c.rect(x + 6, y + 9, w - 12, h - 15, (255, 255, 255), 3), oil)
    _basket(cv, x, y, w, h, (100, 60, 26), 1.7)


def _basket(cv, x, y, w, h, c, t):
    for i in range(1, 8):
        gx = snap(x + 8 + (w - 16) * i / 8) + 1
        cv.rect(gx - 1, y + 10, 2, h - 20, c)
    for i in range(1, 9):
        gy = snap(y + 10 + (h - 20) * i / 9)
        cv.rect(x + 8, gy, w - 16, 2, c)


def _slot_grill(cv, x, y, w, h):
    cv.rect(x, y, w, h, (14, 14, 18), 4)

    def coals(c):
        c.grad(x, y, w, h, (40, 20, 18, 255), (66, 28, 22, 255))
        rnd = random.Random(int(x))
        for _ in range(46):
            c.ell(x + rnd.uniform(4, w - 4), y + rnd.uniform(6, h - 6), rnd.uniform(2, 6), rnd.uniform(1.5, 3.4),
                  rnd.choice([(132, 44, 26), (188, 70, 32), (24, 18, 20), (24, 18, 20), (90, 32, 24)]))
    cv.masked(lambda c: c.rect(x + 4, y + 4, w - 8, h - 8, (255, 255, 255), 3), coals)
    n = 9
    for i in range(n):
        gy = snap(y + 8 + i * (h - 20) / (n - 1))
        cv.rect(x + 4, gy + 4, w - 8, 2, (10, 10, 13))
        cv.rect(x + 4, gy, w - 8, 4, (52, 54, 62))
        cv.rect(x + 4, gy, w - 8, 2, (112, 116, 126))
    for gx in (snap(x + 11), snap(x + w - 15)):
        cv.rect(gx, y + 5, 4, h - 9, (40, 42, 49))
        cv.rect(gx, y + 5, 2, h - 9, (92, 96, 106))


def _slot_oven(cv, x, y, w, h):
    cv.rect(x, y, w, h, (40, 42, 49), 4)

    def cave(c):
        c.grad(x, y, w, h * 0.8, (48, 22, 16, 255), (122, 60, 32, 255))
        for r in range(6):                  # firebrick
            for q in range(5):
                c.rect(x + q * 20 - (10 if r % 2 else 0), y + 6 + r * 13, 18, 11, (*((156, 82, 46), (74, 34, 22))[(r + q) % 2], 70))
        c.poly([(x, y), (x + 14, y + 12), (x + 14, y + h - 24), (x, y + h)], (30, 14, 12))
        c.poly([(x + w, y), (x + w - 14, y + 12), (x + w - 14, y + h - 24), (x + w, y + h)], (42, 20, 14))
        c.poly([(x + 14, y + h - 24), (x + w - 14, y + h - 24), (x + w, y + h), (x, y + h)], (176, 134, 98))
        for i in range(1, 4):
            c.line([(x + 14 + (w - 28) * i / 4, y + h - 24), (x + w * i / 4, y + h)], (112, 76, 50), 1.6)
        c.line([(x + 8, y + h - 15), (x + w - 8, y + h - 15)], (112, 76, 50), 1.6)
    cv.masked(lambda c: c.rect(x + 6, y + 6, w - 12, h - 13, (255, 255, 255), 2), cave)
    cv.rect(x + 16, y + 10, w - 32, 4, (204, 88, 36))
    cv.rect(x + 16, y + 10, w - 32, 2, (255, 214, 130))


def _slot_pot(cv, x, y, w, h):
    cx, cy = x + w / 2, y + h / 2
    cv.rect(x, y, w, h, (32, 33, 39), 4)
    cv = Zoom(cv, min(1, (w - 2) / 78), cx, cy)
    for a in range(4):
        q = a * TAU / 4 + TAU / 8
        cv.line([(cx + 30 * math.cos(q), cy + 30 * math.sin(q)), (cx + 47 * math.cos(q), cy + 47 * math.sin(q))], (14, 14, 18), 6)
        cv.line([(cx + 30 * math.cos(q), cy + 30 * math.sin(q) - 1), (cx + 47 * math.cos(q), cy + 47 * math.sin(q) - 1)], (92, 96, 106), 1.8)
    for d in (-1, 1):
        cv.arc(cx, cy + d * 37, 11, 9, 180 if d < 0 else 0, 360 if d < 0 else 180, (150, 158, 168), 4)
    cv.circ(cx + 1, cy + 3, 38, (10, 10, 13))
    cv.circ(cx, cy, 36.5, (110, 118, 128))
    cv.circ(cx, cy - 0.8, 35.4, (244, 247, 249))
    cv.arc(cx, cy, 33.6, 33.6, 10, 110, (150, 158, 168), 3)
    cv.circ(cx, cy, 31.6, (70, 76, 86))
    cv.circ(cx, cy + 1.4, 30, (134, 170, 180))
    for a, b, q in ((-12, -10, 18), (4, -16, 12), (8, 8, 14), (-16, 12, 12), (0, 20, 10)):
        cv.rect(cx + a, cy + b, q, 2, (196, 222, 226))


def _group_head(cv, cx, y):
    """Chrome group with a locked-in portafilter; the spouts end at y + 32."""
    cv.rect(cx - 17, y, 34, 13, (14, 14, 18), 3)
    cv.rect(cx - 16, y, 32, 12, (194, 201, 208), 3)
    cv.rect(cx - 16, y, 9, 11, (250, 252, 253), 2)
    cv.rect(cx + 8, y, 8, 11, (130, 138, 148), 2)
    cv.rect(cx - 20, y + 12, 40, 7, (14, 14, 18), 2)
    cv.rect(cx - 18, y + 12, 36, 5, (222, 228, 233), 2)
    cv.rect(cx - 18, y + 15, 36, 2, (110, 118, 128))
    cv.line([(cx + 10, y + 22), (cx + 26, y + 27)], (14, 14, 18), 8)      # handle
    cv.line([(cx + 12, y + 21), (cx + 25, y + 25)], (92, 96, 106), 2)
    cv.rect(cx - 13, y + 18, 26, 9, (110, 118, 128), 3)
    cv.rect(cx - 13, y + 18, 18, 7, (206, 212, 218), 2)
    for d in (-6, 4):
        cv.rect(cx + d - 1, y + 26, 4, 6, (150, 158, 168))


def _slot_coffee(cv, x, y, w, h):
    """One group of the espresso machine: head, splash panel, steam wand and drip tray."""
    cx = x + w // 2
    cv.rect(x, y, w, h, (70, 76, 86), 4)
    cv.masked(lambda c: c.rect(x + 4, y + 4, w - 8, h - 8, (255, 255, 255), 3), lambda c: (
        c.grad(x, y, w, h, (62, 67, 77, 255), (140, 148, 158, 255)),
        c.poly([(x + 14, y), (x + 26, y), (x + 10, y + h), (x - 2, y + h)], (150, 158, 168)),
        c.rect(x, y, w, 6, (32, 33, 39))))
    ty = y + h - 28
    cv.rect(x + 2, ty, w - 4, 26, (14, 14, 18), 3)                        # drip tray
    cv.rect(x + 4, ty, w - 8, 2, (238, 243, 247))
    for gy in range(int(ty) + 4, int(y + h) - 6, 4):
        cv.rect(x + 6, gy, w - 12, 2, (130, 138, 148))
    cv.line([(x + 9, y + 6), (x + 9, y + 34), (x + 13, y + 52)], (14, 14, 18), 5)
    cv.line([(x + 9, y + 6), (x + 9, y + 34), (x + 13, y + 52)], (222, 228, 233), 2.6)
    cv.rect(x + 5, y + 24, 8, 10, (32, 33, 39), 2)
    _group_head(cv, cx + 2, y + 4)


_SLOTS = {"fryer": _slot_fryer, "grill": _slot_grill, "oven": _slot_oven, "pot": _slot_pot, "coffee": _slot_coffee}
_BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


def _active(s):
    return getattr(s, "item", None) is not None


def _make_heat(name, w, h, f):
    """Dithered glow under cooking food; f flickers between two frames."""
    w, h = w // 2, h // 2
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    hot, mid = ((255, 176, 84), (214, 84, 36)) if name == "grill" else ((252, 200, 110), (204, 100, 42))
    for y in range(h):
        for x in range(w):
            q = 1 - math.hypot((x - w / 2) / (w * 0.52), (y - h * 0.52) / (h * 0.5)) + f * 0.08
            b = _BAYER[y % 4 * 4 + x % 4] / 16
            if q > 0 and b < q * (0.7 if name == "grill" else 0.5) and (name != "grill" or (y - 4) % 6 > 2):
                s.set_at((x, y), hot if b < q * 0.2 else mid)
    return s


def _dimmed(s, k=0.42, tint=(1.0, 1.02, 1.12)):
    """Un-enlarged art with the power off: nearly grey, dark, still on the palette."""
    out = s.copy()
    seen = {}
    for y in range(s.get_height()):
        for x in range(s.get_width()):
            c = tuple(s.get_at((x, y)))
            if c[3]:
                if c not in seen:
                    g = c[0] * 0.3 + c[1] * 0.55 + c[2] * 0.15
                    seen[c] = nearest(*(int(min(255, (g * 0.6 + v * 0.4) * k * q + 8)) for v, q in zip(c, tint)))
                out.set_at((x, y), seen[c])
    return out


def _closed_plate(s, cx, cy):
    """Little hanging sign on un-enlarged art."""
    x, y = int(cx) - 19, int(cy) - 6
    for d in (8, 30):
        pygame.draw.line(s, (14, 14, 18), (x + d, y - 4), (x + d, y))
    pygame.draw.rect(s, (14, 14, 18), (x - 1, y - 1, 40, 15))
    pygame.draw.rect(s, (246, 246, 244), (x, y, 38, 12))
    pygame.draw.rect(s, (176, 40, 46), (x + 1, y + 1, 36, 10))
    letters(s, "CLOSED", x + 19.6, y + 6, (255, 254, 250), gap=1)


def _make_closed(name, unlocked):
    s = _make_station(name, unlocked).copy()
    X, Y, w, h = data.STATION_RECTS[name]
    front = {"fryer": _make_fg_fryer, "oven": _make_fg_oven}.get(name)
    for i in range(unlocked if front else 0):
        x, y, sw, sh = data.slot_rect(name, i)
        s.blit(front(sw, sh), ((x - X + 4) // 2, (y - Y + 4) // 2))
    pygame.draw.rect(s, (52, 54, 62), (8, 8, 3, 3))         # pilot lamp off
    s = _dimmed(s)
    _closed_plate(s, s.get_width() // 2, 42)
    return s


def draw_station(surf, name, slots, t, unlocked_n, closed=False):
    X, Y, w, h = data.STATION_RECTS[name]
    if closed:
        show(surf, art(("closed", name, unlocked_n), lambda: _make_closed(name, unlocked_n)), X - 4, Y - 4)
        return
    show(surf, art(("station", name, unlocked_n), lambda: _make_station(name, unlocked_n)), X - 4, Y - 4)
    for i, s in enumerate(slots):
        if not _active(s) or i >= unlocked_n:
            continue
        x, y, sw, shh = data.slot_rect(name, i)
        if name in ("grill", "oven"):
            f = int(t * 4 + i) % 2
            show(surf, art(("heat", name, f), lambda: _make_heat(name, sw - 12, shh - 16, f)), x + 6, y + 8)
        elif name == "fryer":
            _bubbles(surf, x + 10, y + 14, sw - 20, shh - 28, t, 12, (252, 226, 142), i)
        elif name == "pot":
            _ring_bubbles(surf, x + sw / 2, y + shh / 2, sw * 0.34, t, i)
        elif s.progress < 1:
            surf.fill((238, 74, 50) if int(t * 3) % 2 else (252, 142, 104), (snap(x + sw - 12), snap(y + 10), 4, 4))


def _pour(surf, cx, y, n, t):
    """Two thin streams of coffee from the spouts; a lighter bead runs down each."""
    for k, d in enumerate((-6, 4)):
        x = snap(cx + d)
        surf.fill((74, 34, 14), (x, snap(y), 2, n))
        surf.fill((146, 84, 24), (x, snap(y + (t * 60 + k * 9) % (n - 4)), 2, 4))


def _bubble(r, c):
    rows = (["o"], ["oo", "oo"], [".o.", "o.o", ".o."], [".oo.", "ow.o", "o..o", ".oo."])[r]
    return art(("bub", r, c), lambda: _bitmap(rows, {"o": c, "w": (255, 254, 250)}))


def _bubbles(surf, x, y, w, h, t, n, c, seed):
    for k in range(n):
        ph = t * (0.9 + (k % 4) * 0.17) + k * 0.37 + seed * 0.21
        cyc, f = int(ph), ph % 1
        rx = (math.sin((k * 12.99 + cyc * 78.2 + seed * 3.1)) * 43758.5) % 1
        ry = (math.sin((k * 39.3 + cyc * 11.1 + seed * 7.7)) * 24634.6) % 1
        r = int(4 * f)
        show(surf, _bubble(r, c), x + rx * w - r, y + ry * h - r)


def _ring_bubbles(surf, cx, cy, rad, t, seed):
    for k in range(12):
        ph = t * (1.1 + (k % 3) * 0.2) + k * 0.41
        cyc, f = int(ph), ph % 1
        a = (k * 2.4 + cyc * 1.7 + seed) % TAU
        q = rad * (0.72 + 0.28 * ((k * 0.37 + cyc * 0.61) % 1))
        r = int(3.6 * f)
        show(surf, _bubble(r, (238, 243, 247)), cx + q * math.cos(a) - r, cy + q * math.sin(a) - r)


def _wisp(surf, x, y, r, dens, col):
    """Pixel puff of steam or smoke: r art pixels in radius, thinned out by ordered dither."""
    d = clamp(int(dens * 4 + 0.5), 0, 4)
    if not d or r < 2:
        return

    def make():
        n = r * 2 + 1
        s = pygame.Surface((n, n), pygame.SRCALPHA)
        for j in range(n):
            for i in range(n):
                q = math.hypot(i - r, j - r) / (r + 0.3)
                bump = 0.86 + 0.14 * math.sin(math.atan2(j - r, i - r) * 3 + r)
                if q < bump * (0.3 + 0.17 * d) or q < bump and d > 1 and (i + j) % 2 and q < 0.5 + 0.12 * d:
                    s.set_at((i, j), light(col, 0.22) if i + j < r * 1.6 else dark(col, 0.12) if i + j > r * 2.6 else col)
        return s
    show(surf, art(("wisp", r, d, col), make), x - r * 2, y - r * 2)


def _steam(surf, x, y, t):
    """A thin curl of steam climbing and breaking up."""
    up = t * 0.5 % 1
    for j in range(9):
        if up < 0.65 or j % 3:
            px = x + math.sin(j * 0.75 + t * 2.2) * (1.5 + up * 3)
            surf.fill((238, 243, 247) if j < 6 else (194, 201, 208), (snap(px), snap(y - up * 20 - j * 2), 2, 2))


def _puffs(surf, x, y, t, col, n=4, rise=46, dens=0.6, size=6, spread=7, seed=0.0, rate=0.45):
    for i in range(n):
        ph = (t * rate + i / n + seed) % 1
        _wisp(surf, x + math.sin(ph * 5 + i * 2.1 + seed * 9) * spread, y - rise * ph, int(size * (0.5 + ph * 0.8)), dens * math.sin(ph * math.pi), col)


def _make_fg_fryer(w, h):
    """Rim and handle of the basket, with a few wires crossing the food."""
    w, h = w // 2, h // 2
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for gx in range(11, w - 6, 9):
        dots(s, (206, 212, 218), [(gx, y) for y in range(6, h - 6, 2)])
    for gy in range(12, h - 8, 10):
        dots(s, (206, 212, 218), [(x, gy) for x in range(5, w - 5, 2)])
    pygame.draw.rect(s, (92, 100, 110), (2, 3, w - 4, h - 5), 2)
    pygame.draw.rect(s, (222, 228, 233), (2, 3, w - 5, h - 6), 1)
    pygame.draw.rect(s, (32, 33, 39), (w // 2 - 4, h - 5, 8, 5))
    pygame.draw.line(s, (112, 116, 126), (w // 2 - 3, h - 4), (w // 2 + 2, h - 4))
    return s


def _make_fg_oven(w, h):
    """Glass door: steel frame, handle and a dithered streak of reflection."""
    w, h = w // 2, h // 2
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(5, h - 6):
        for x0, n in ((w - 8, 4),):
            for i in range(n):
                x = x0 - y // 2 + i
                if 4 < x < w - 5 and (x + y * 2) % 5 == 0:
                    s.set_at((x, y), (188, 104, 56))
    pygame.draw.rect(s, (110, 118, 128), (1, 1, w - 2, h - 2), 2)
    pygame.draw.rect(s, (206, 212, 218), (1, 1, w - 3, h - 3), 1)
    pygame.draw.rect(s, (70, 76, 86), (7, h - 5, w - 14, 3))
    pygame.draw.line(s, (250, 252, 253), (7, h - 5), (w - 8, h - 5))
    return s


def draw_station_fg(surf, name, slots, t):
    for i, s in enumerate(slots):
        x, y, sw, shh = data.slot_rect(name, i)
        cx, cy = x + sw / 2, y + shh / 2
        on = _active(s)
        p = s.progress if on else 0
        if name == "fryer":
            if on:
                _bubbles(surf, x + 14, y + 16, sw - 28, shh - 34, t + 5, 7, (255, 236, 170), i + 3)
            show(surf, art("fg_fryer", lambda: _make_fg_fryer(sw, shh)), x, y)
        elif name == "oven":
            show(surf, art("fg_oven", lambda: _make_fg_oven(sw, shh)), x, y)
        if not on:
            continue
        if p >= data.BURN_FACTOR:
            _puffs(surf, cx, cy - 4, t, (72, 75, 84), 6, 74, 0.95, 6, 11, i * 0.31, 0.5)
        elif p >= 1 + (data.BURN_FACTOR - 1) * 0.5:     # about to burn
            _puffs(surf, cx, cy - 8, t, (130, 134, 142), 5, 62, 0.75, 5, 9, i * 0.31, 0.6)
        else:
            if name == "coffee":
                if p < 1 and getattr(s.item, "kind", "") == "milk":     # the wand is frothing the jug
                    _puffs(surf, cx - 14, cy - 8, t, (238, 243, 247), 4, 36, 0.8, 4, 5, i * 0.31, 0.9)
                    _steam(surf, x + 14, cy - 6, t * 1.8 + i)
                elif p < 1:                                             # espresso running into a small cup
                    _pour(surf, x + sw // 2 - 4, y + 66, 16, t)
                    cup = art("shot", lambda: _bitmap(["cccccccc..", "wwwwwwswww", "wwwwwwsw.w", ".wwwwsswww", "..wwss...."],
                                                      {"c": (74, 34, 14), "w": (255, 254, 250), "s": (186, 180, 173)}))
                    show(surf, cup, x + sw // 2 - 12, y + 82)
                _steam(surf, cx + 16, cy - 16, t + i * 1.3)
                continue
            for k in range(3 if name == "pot" else 2):
                _steam(surf, cx + (k - 0.5) * 18, cy - 14, t + i * 1.3 + k * 1.9)


# ------------------------------------------------------------- section cards
CARD_FOOT = 56          # calm strip at the bottom of a card for the UI's text


def _card_fryers(cv, w, v):
    _steel(cv, 6, 18, w - 12, v, (222, 228, 233), (130, 138, 148), 3)
    cv.rect(6, 18, w - 12, 2, (255, 254, 250))
    sw = snap((w - 24) / 3)
    food = []
    for i, k in enumerate(("fish", "chips", "fish")):
        x = 12 + i * sw
        _slot_fryer(cv, x + 2, 26, sw - 4, v - 32)
        food.append((k, "cooked", x + sw // 2, 26 + (v - 32) // 2, v - 40))
    return food


def _card_grill(cv, w, v):
    cv.poly([(24, 0), (w - 24, 0), (w - 6, 16), (6, 16)], (110, 118, 128))       # hood
    cv.rect(6, 16, w - 12, 5, (206, 212, 218))
    _steel(cv, 6, 24, w - 12, v, (222, 228, 233), (130, 138, 148), 3)
    _slot_grill(cv, 12, 28, w - 24, v - 34)
    n = max(3, w // 68)
    return [(("patty", "steak", "lamb")[i % 3], "cooked", 12 + (w - 24) * (i + 0.5) / n, 26 + (v - 32) / 2, v - 40) for i in range(n)]


def _card_salads(cv, w, v):
    cv.rect(0, 14, w, 4, (206, 212, 218))                   # glass guard on its rail
    cv.grad(0, 18, w, 14, (134, 170, 180, 120), (134, 170, 180, 30))
    _steel(cv, 0, 30, w, v, (222, 228, 233), (130, 138, 148), 0)
    cv.rect(0, 30, w, 2, (255, 254, 250))
    n = max(4, w // 56)
    sw = (w - 12) / n
    food = []
    for i in range(n):
        x = snap(6 + i * sw)
        cv.rect(x + 2, 36, sw - 4, v - 42, (70, 76, 86), 4)
        cv.rect(x + 4, 38, sw - 8, v - 46, (52, 54, 62), 3)
        cv.rect(x + 4, v - 10, sw - 8, 2, (206, 212, 218))
        k = ("lettuce", "tomato", "olives", "feta", "tzatziki")[i % 5]
        cx, cy = x + sw / 2, 36 + (v - 42) / 2
        food += [(k, "raw", cx, cy, v - 44)] if k == "tzatziki" else [
            (k, "raw", cx + a, cy + b, 34) for a, b in ((-8, -10), (8, -6), (-6, 6), (8, 10))]
    return food


def _card_pizza(cv, w, v):
    ox = w * 0.36
    _bricks(cv, 0, 0, w, v + 4, 26, 11, 5, (188, 108, 82))
    r = v * 0.94
    for q, c in ((1.0, (74, 36, 30)), (0.94, (222, 217, 208)), (0.82, (30, 14, 12))):    # stone arch
        cv.rect(ox - r * q, v * 0.92 - r * 0.1, r * 2 * q, v, c)
        cv.ell(ox, v * 0.92, r * q, r * q * 0.88, c)
    for a in range(200, 341, 20):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        cv.line([(ox + r * 0.84 * c, v * 0.92 + r * 0.74 * s), (ox + r * 0.94 * c, v * 0.92 + r * 0.83 * s)], (150, 144, 138), 2)

    def fire(c):
        c.grad(ox - r, 0, r * 2, v, (48, 22, 16, 255), (188, 84, 34, 255))
        for i in range(9):
            fx, fh = ox - r * 0.7 + i * r * 0.17, r * (0.26 + 0.2 * ((i * 5) % 4) / 3)
            for q, k in ((1, (214, 84, 36)), (0.66, (250, 142, 64)), (0.36, (255, 236, 110))):
                c.poly([(fx - 9 * q, v * 0.72), (fx - 6 * q, v * 0.72 - fh * q * 0.6), (fx + 2, v * 0.72 - fh * q), (fx + 9 * q, v * 0.72)], k, True)
        c.rect(ox - r, v * 0.7, r * 2, v, (176, 134, 98))
        c.rect(ox - r, v * 0.7, r * 2, 2, (246, 208, 146))
    cv.masked(lambda c: (c.ell(ox, v * 0.92, r * 0.79, r * 0.69, (255, 255, 255)), c.rect(ox - r * 0.79, v * 0.9, r * 1.58, v, (255, 255, 255))), fire)
    bx, bw = snap(w * 0.69), snap(w * 0.27)                 # boxes to go
    cv.rect(bx - 8, v - 6, bw + 20, 12, (66, 38, 22))
    for i in range(6):
        y, d = snap(v - 16 - i * 10), (0, 4, 0, 2, -2, 2)[i]
        cv.rect(bx + d, y, bw, 10, (92, 90, 88))
        cv.rect(bx + d, y, bw, 8, (246, 240, 226))
        cv.rect(bx + d, y, bw, 2, (255, 254, 250))
        cv.rect(bx + d + 6, y + 4, bw - 12, 2, (176, 40, 46))
    y = snap(v - 16 - 60)
    cv.poly([(bx + 10, y), (bx + bw - 6, y), (bx + bw + 2, y + 10), (bx + 2, y + 10)], (255, 254, 250))
    cv.poly([(bx + 24, y + 2), (bx + bw - 20, y + 2), (bx + bw - 16, y + 8), (bx + 20, y + 8)], (176, 40, 46))
    return [("pizza", "cooked", ox, v * 0.74, v * 0.7)]


def _card_hot(cv, w, v):
    px, pw = snap(w * 0.05), snap(w * 0.36)                 # pasta pot on its burner
    cv.rect(0, v - 10, w, 20, (92, 100, 110))
    cv.rect(0, v - 10, w, 2, (222, 228, 233))
    for i in range(7):
        x = px + 10 + i * (pw - 20) / 6
        cv.poly([(x - 4, v - 8), (x, v - 18), (x + 4, v - 8)], (92, 176, 220))
    cv.rect(px - 8, v * 0.52, pw + 16, 7, (110, 118, 128), 3)
    cv.masked(lambda c: c.rect(px, v * 0.36, pw, v * 0.5, (255, 255, 255), 2, bl=8, br=8), lambda c: [
        c.rect(px + i, 0, 2, v, mix((92, 100, 110), (246, 249, 251), 0.5 + 0.5 * math.cos((i / pw - 0.28) * 6.4))) for i in range(0, pw, 2)])
    cv.rect(px - 3, v * 0.34, pw + 6, 5, (238, 243, 247), 2)
    rx, rw = snap(w * 0.5), snap(w * 0.46)                  # rotisserie
    cv.rect(rx, 6, rw, v, (14, 14, 18), 4)
    _steel(cv, rx + 2, 8, rw - 4, v, (222, 228, 233), (130, 138, 148), 3)
    cv.rect(rx + 8, 16, rw - 16, v - 20, (30, 14, 12), 2)
    cv.grad(rx + 10, 18, rw - 20, v - 24, (188, 84, 34, 255), (74, 34, 22, 255))
    cv.rect(rx + 12, 18, rw - 24, 3, (255, 236, 110))
    food = [("pasta", "cooked", px + pw / 2, v * 0.3, pw * 0.72)]
    for j in range(2):
        y = 18 + (v - 24) * (0.29 + 0.46 * j)
        cv.rect(rx + 8, y - 1, rw - 16, 2, (206, 212, 218))
        food += [("roast", "cooked", rx + rw * (0.24 + 0.26 * i), y, 38) for i in range(3)]
    return food


def _card_coffee(cv, w, v):
    x0, mw = snap(w * 0.05), snap(w * 0.68)
    cv.rect(0, v - 8, w, 20, (66, 38, 22))
    cv.rect(0, v - 8, w, 2, (184, 122, 66))
    for i in range(int(mw // 18) - 1):                      # cups warming on top
        x = x0 + 12 + i * 18
        for y in (4, 10):
            cv.rect(x, y, 14, 9, (150, 144, 138), 2)
            cv.rect(x + 1, y, 12, 7, (255, 254, 250), 2)
    cv.rect(x0 - 2, 17, mw + 4, v - 22, (14, 14, 18), 4)
    _steel(cv, x0, 18, mw, v - 26, (238, 243, 247), (150, 158, 168), 3)
    cv.rect(x0 + 6, 22, mw - 12, 12, (32, 33, 39), 2)
    for i in range(4):
        cv.rect(x0 + 12 + i * 8, 26, 4, 4, ((132, 168, 76), (252, 200, 80), (222, 228, 233), (222, 228, 233))[i])
    cv.circ(x0 + mw - 18, 28, 8, (150, 158, 168))
    cv.circ(x0 + mw - 18, 28, 6, (250, 252, 253))
    cv.line([(x0 + mw - 18, 28), (x0 + mw - 15, 25)], (176, 40, 46), 2)
    cv.grad(x0 + 6, 36, mw - 12, v - 52, (62, 67, 77, 255), (130, 138, 148, 255))
    cv.rect(x0 + 6, v - 18, mw - 12, 8, (14, 14, 18), 2)
    cv.rect(x0 + 6, v - 18, mw - 12, 2, (206, 212, 218))
    n = max(2, int(mw // 62))
    for q in ((i + 0.5) / n for i in range(n)):
        cx = snap(x0 + mw * q)
        z = Zoom(cv, 0.86, cx, 36)
        _group_head(z, cx, 36)
        for d in (-5, 4):
            cv.rect(cx + d, 60, 2, v - 86, (112, 52, 28))
        cv.rect(cx - 9, v - 28, 18, 11, (150, 144, 138), 1, bl=5, br=5)
        cv.rect(cx - 9, v - 28, 16, 10, (255, 254, 250), 1, bl=5, br=5)
        cv.rect(cx - 7, v - 28, 14, 2, (74, 34, 14))
    gx = snap(w * 0.8)                                      # grinder with its hopper of beans
    cv.poly([(gx, 10), (gx + 36, 10), (gx + 26, 38), (gx + 10, 38)], (134, 170, 180))
    cv.poly([(gx + 4, 18), (gx + 32, 18), (gx + 25, 38), (gx + 11, 38)], (74, 34, 22))
    cv.rect(gx - 2, 6, 40, 5, (32, 33, 39), 2)
    cv.rect(gx + 4, 38, 28, v - 46, (32, 33, 39), 3)
    cv.rect(gx + 6, 40, 4, v - 52, (92, 96, 106))
    cv.rect(gx - 4, v - 34, 14, 5, (150, 158, 168), 1)
    cv.rect(gx + 2, v - 14, 32, 7, (52, 54, 62), 2)
    return []


_CARDS = {"fryers": _card_fryers, "grill": _card_grill, "salads": _card_salads, "pizza": _card_pizza, "hot": _card_hot, "coffee": _card_coffee}


def _make_card(w, h, sid, state):
    from . import art_food                      # only the cards show food themselves
    v = h - CARD_FOOT
    col = data.SECTIONS[sid][3]
    cv = Canvas(w, h, bg=(24, 25, 30))
    for r in range(v // 12 + 1):                # black brick behind everything
        for c in range(-1, w // 38 + 1):
            cv.rect(c * 38 + (19 if r % 2 else 0), r * 12, 36, 10, ((36, 37, 43), (46, 48, 55), (52, 54, 62))[(r * 5 + c * 3) % 3])
    food = _CARDS[sid](cv, w, v)
    full = enlarge(_pix(cv.done(), 0))
    if sid == "grill":
        full.blit(enlarge(_make_heat("grill", w - 36, v - 42, 1)), (18, 32))
    for kind, st, cx, cy, size in food:
        cx, cy, size = snap(cx), snap(cy), snap(size)
        if kind == "pizza":
            art_food.draw_item(full, SimpleNamespace(kind=kind, state=st, toppings=["cheese", "ham", "pineapple"]), cx, cy, size)
        else:
            art_food.draw_ingredient(full, kind, st, cx, cy, size)
    if sid == "fryers":
        sw = snap((w - 24) / 3)
        for i in range(3):
            full.blit(enlarge(_make_fg_fryer(sw - 4, v - 32)), (14 + i * sw, 26))
    s = pygame.transform.scale(full, (w // 2, h // 2)).convert_alpha()
    if state == "closed":
        s = _dimmed(s, 0.5)
    w, h, v = w // 2, h // 2, v // 2
    pygame.draw.rect(s, (24, 25, 30), (0, v, w, h - v))
    edge = nearest(*(dark(col, 0.15) if state != "closed" else (70, 76, 86)))
    pygame.draw.line(s, (14, 14, 18), (0, v), (w, v))
    pygame.draw.line(s, edge, (0, v + 1), (w, v + 1))
    if state == "closed":
        _closed_plate(s, w // 2, v // 2 + 2)
    if state == "mine":
        pygame.draw.rect(s, (252, 200, 80), (0, 0, w, h), 2)
        pygame.draw.rect(s, (14, 14, 18), (2, 2, w - 4, h - 4), 1)
    else:
        pygame.draw.rect(s, edge, (0, 0, w, h), 1)
        pygame.draw.rect(s, (14, 14, 18), (1, 1, w - 2, h - 2), 1)
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        s.set_at((x, y), (0, 0, 0, 0))
    return s


def draw_section_card(surf, rect, section_id, state="open"):
    """Lobby card of a kitchen section; state is "open", "mine" or "closed"."""
    x, y, w, h = (int(q) for q in rect)
    w, h = w - w % 2, h - h % 2
    show(surf, art(("card", w, h, section_id, state), lambda: _make_card(w, h, section_id, state)), x, y)


# --------------------------------------------------------- trays, bins, trash
def _make_board(hl):
    """Black cafeteria tray."""
    w, h = data.BOARD_RECTS[0][2:]
    w -= 1
    cv = Canvas(w + 12, h + 12, -6, -6)
    if hl:
        cv.rect(-4, -4, w + 8, h + 8, (252, 200, 80), 12)
    cv.rect(-2, -1, w + 4, h + 4, (10, 10, 13), 12)
    cv.rect(0, 0, w, h - 2, (92, 96, 106), 11)
    cv.rect(2, 2, w - 4, h - 6, (46, 48, 55), 10)
    cv.rect(8, 7, w - 16, h - 17, (14, 14, 18), 7)

    def bed(c):
        c.grad(10, 9, w - 20, h - 19, (36, 37, 43, 255), (54, 56, 64, 255))
        for r in range(12):                 # moulded anti-slip dimples
            for q in range(w // 8):
                c.rect(12 + q * 8 + (4 if r % 2 else 0), 12 + r * 6, 2, 2, (66, 69, 78))
    cv.masked(lambda c: c.rect(10, 9, w - 20, h - 20, (255, 255, 255), 6), bed)
    cv.rect(14, 0, w - 28, 2, (150, 158, 168))
    cv.rect(16, h - 12, w - 32, 2, (92, 96, 106))
    return _pix(cv.done(), 0)


def draw_board(surf, i, highlight=False):
    x, y, _, _ = data.BOARD_RECTS[i]
    hl = bool(highlight)
    show(surf, art(("board", hl), lambda: _make_board(hl)), x - 6, y - 6)


def _make_trash(hover):
    """Stainless bin with a black lid."""
    w, h = data.TRASH_RECT[2:]
    cv = Canvas(w, h)
    cx = w / 2
    cv.ell(cx, h - 7, 37, 6, (10, 10, 13))

    def body(c):
        for i in range(0, w, 2):            # light rolling round a cylinder
            v = 0.5 + 0.5 * math.cos((i / w - 0.32) * 7.2)
            c.rect(i, 0, 2, h, mix((92, 100, 110), (238, 243, 247), v))
        c.rect(0, h - 18, w, 20, (32, 33, 39))
        c.rect(0, h - 20, w, 2, (238, 243, 247))
        c.rect(0, 54, w, 4, (70, 76, 86))
    cv.masked(lambda c: (c.rect(15, 50, w - 30, h - 58, (255, 255, 255), 3), c.ell(cx, h - 9, 28, 4, (255, 255, 255))), body)
    cv.rect(cx - 17, 70, 34, 34, (32, 33, 39), 3)
    cv.line([(cx - 7, 80), (cx + 7, 94)], (238, 243, 247), 3.6)
    cv.line([(cx + 7, 80), (cx - 7, 94)], (238, 243, 247), 3.6)
    cv.rect(11, 46, w - 22, 9, (24, 25, 30), 3)
    cv.rect(13, 46, w - 26, 2, (112, 116, 126))
    if hover:
        cv.ell(cx, 47, 29, 4.5, (10, 10, 13))
        cv.line([(13, 33), (71, 13)], (32, 33, 39), 10)
        cv.line([(14, 30), (69, 11)], (112, 116, 126), 2)
    else:
        cv.poly([(12, 47), (17, 36), (30, 31), (w - 30, 31), (w - 17, 36), (w - 12, 47)], (40, 42, 49))
        cv.poly([(19, 37), (31, 33), (w - 34, 33), (w - 42, 37)], (112, 116, 126))
        cv.rect(cx - 9, 26, 18, 6, (24, 25, 30), 2)
    return _pix(cv.done(), 0)


def draw_trash(surf, hover=False):
    hv = bool(hover)
    show(surf, art(("trash", hv), lambda: _make_trash(hv)), *data.TRASH_RECT[:2])


def _make_bin(w, h, hover, locked):
    """Gastronorm tray sunk in the bench, or its closed lid."""
    w -= w % 2
    cv = Canvas(w + 4, h + 4, -2, -2)
    cv.rect(-2, -2, w + 4, h + 4, (252, 200, 80) if hover and not locked else (10, 10, 13), 5)
    if locked:
        _steel(cv, 0, 0, w, h - 2, (92, 98, 108), (66, 71, 80), 3, 8)
        cv.rect(2, 0, w - 4, 2, (134, 142, 152))
        cv.frame(6, 6, w - 12, h - 14, (52, 54, 62), 2, 2)
        _padlock(cv, w / 2, h / 2 - 2, 0.8, (32, 33, 39))
        return _pix(cv.done(), 0)
    _steel(cv, 0, 0, w, h - 2, (222, 228, 233), (150, 158, 168), 3, 8)
    cv.rect(2, 0, w - 4, 2, (250, 252, 253))
    cv.rect(4, 4, w - 8, h - 10, (110, 118, 128), 3)
    cv.rect(6, 6, w - 10, h - 12, (250, 252, 253) if hover else (238, 243, 247), 2)
    cv.rect(6, 6, w - 10, 2, (194, 201, 208))
    return _pix(cv.done(), 0)


def draw_bin(surf, rect, hover=False, locked=False):
    x, y, w, h = (int(v) for v in rect)
    hv, lk = bool(hover), bool(locked)
    show(surf, art(("bin", w, h, hv, lk), lambda: _make_bin(w, h, hv, lk)), x - 2, y - 2)


# ------------------------------------------------------------ title exterior
# The street front keeps the proportions of the real building: _u maps a 1280 x 1024
# elevation (gable apex at 592, 360) onto the title screen.
def _u(x, y):
    return 85 + (x - 163) * 1.08, 255 + (y - 510) * (1.07 if y < 510 else 1.03)


def _box(x0, y0, x1, y1):
    (a, b), (c, d) = _u(x0, y0), _u(x1, y1)
    return a, b, c - a, d - b


def _up(*pts):
    return [_u(*p) for p in pts]


PANES = ((284, 463), (481, 602), (613, 766), (784, 816), (834, 1046))
CLIP = (212, 340, 836, 160)                 # bounding box of all the glazing on screen


def _make_title_sky():
    w, h = W + 200, 340
    s = pygame.Surface((w, h))
    g = pygame.Surface((1, 3))
    for i, c in enumerate(((24, 82, 176), (48, 118, 210), (126, 178, 234))):
        g.set_at((0, i), c)
    s.blit(pygame.transform.smoothscale(g, (w, h)), (0, 0))
    wisps = _clouds(w // 2, h // 2, [(170, 40, 150, 14, 84), (440, 60, 110, 12, 88), (330, 82, 150, 12, 84)], 40, 40, lit=(214, 230, 250), shade=(190, 214, 246), full=0.6)
    bank = _clouds(w // 2, h // 2, [
        (580, 30, 125, 45, 112), (645, 75, 145, 55, 124), (520, 90, 110, 35, 104), (710, 35, 90, 65, 116),
        (320, 100, 130, 29, 122), (225, 105, 60, 20, 98), (305, 31, 44, 22, 104),
        (30, 80, 80, 33, 122), (15, 20, 75, 31, 116), (150, 131, 95, 15, 112), (450, 125, 150, 30, 124)],
        5, 39, shade=(188, 200, 220))
    for c in (wisps, bank):
        blit(s, pygame.transform.smoothscale(c, (w, h)), (0, 0))
    return _pix(s, 3)


def _make_interior():
    """The dark dining room behind the front glass, with the street mirrored over it."""
    x0, y0, w, h = CLIP
    cv = Canvas(w, h, x0, y0, bg=(18, 19, 22))
    cv.grad(x0, y0, w, h, (30, 31, 36, 255), (14, 14, 18, 255))
    cv.poly([(x0, y0), (x0 + w, y0), (x0 + w - 90, y0 + 46), (x0 + 90, y0 + 46)], (60, 62, 70))
    cv.rect(x0 + 90, y0 + 46, w - 180, 62, (40, 42, 49))
    _bricks(cv, x0 + 460, y0 + 46, 200, 62, 16, 6, 4, (104, 104, 106))
    cv.rect(x0 + 250, y0 + 46, 150, 50, (16, 16, 20))
    _brush(cv, GEORGE_SCRIPT, x0 + 272, y0 + 82, 1.35, (238, 238, 234), 1.0)
    cv.poly([(x0 + 90, y0 + 108), (x0 + w - 90, y0 + 108), (x0 + w, y0 + h), (x0, y0 + h)], (52, 53, 58))
    for r, (yy, n, k) in enumerate(((y0 + 9, 6, 1.5), (y0 + 24, 7, 1.1), (y0 + 36, 8, 0.8))):
        for i in range(n):
            x = x0 + w / 2 + (i - (n - 1) / 2) * (170 - r * 34)
            cv.ell(x, yy, 11 * k, 4.4 * k, (255, 226, 170, 70))
            cv.ell(x, yy, 6 * k, 2.2 * k, (255, 246, 222))
    for x, y, k in ((x0 + 330, y0 + 132, 1), (x0 + 600, y0 + 132, 1), (x0 + 700, y0 + 124, 0.9), (x0 + 790, y0 + 134, 1)):
        cv.rect(x - 38 * k, y, 76 * k, 5, (160, 112, 66), 1)
        for d in (-30, 30):
            cv.rect(x + d * k - 1.5, y + 4, 3, 30, (10, 10, 13))
        for d in (-44, 44):
            for j in range(4):
                cv.rect(x + d * k - 9, y - 12 + j * 5, 18, 2, (92, 96, 106))
            for e in (-10, 8):
                cv.rect(x + d * k + e, y - 14, 2, 46, (72, 75, 84))
    # black menu boards and price discs over the pizza bench by the left-hand window
    cv.rect(x0 + 4, y0 + 14, 176, 40, (12, 12, 15))
    for i in range(4):
        cv.rect(x0 + 8 + i * 43, y0 + 17, 39, 34, (44, 47, 54))
        for j in range(6):
            cv.rect(x0 + 12 + i * 43, y0 + 21 + j * 5, 14 + (i * 7 + j * 5) % 18, 2, (222, 226, 230))
        cv.circ(x0 + 28 + i * 43, y0 + 66, 9, (12, 12, 15))
        cv.rect(x0 + 24 + i * 43, y0 + 65, 8, 2, (222, 226, 230))
    _steel(cv, x0 + 70, y0 + 80, 44, 44, (186, 193, 200), (92, 100, 110))
    cv.rect(x0 + 74, y0 + 92, 36, 12, (150, 72, 34))
    # reflections: sky, foreshore trees and the kerb opposite
    ref = Canvas(w, h, x0, y0, 1)
    ref.grad(x0, y0, w, 56, (120, 156, 200, 255), (196, 214, 230, 255))
    for x, q, sd in ((x0 + 60, 150, 3), (x0 + 330, 210, 5), (x0 + 640, 170, 6), (x0 + 800, 190, 7)):
        _cypress(ref, x, y0 + 108, q, 84, sd, 120)
    ref.rect(x0, y0 + 108, w, 12, (126, 150, 92))
    ref.rect(x0, y0 + 120, w, 50, (120, 122, 126))
    ref.surf.set_alpha(34)
    cv.surf.blit(pygame.transform.smoothscale(ref.surf, cv.surf.get_size()), (0, 0))
    for a in (300, 520, 760):
        cv.poly([(x0 + a + 60, y0), (x0 + a + 100, y0), (x0 + a + 20, y0 + h), (x0 + a - 20, y0 + h)], (220, 232, 244, 20))
    return cv


def _make_street():
    """Building, verandah and footpath, with staff and diners behind the glass."""
    cv = Canvas(W, H - 80, 0, 80)
    # footpath, kerb and road first: everything else stands on them
    cv.grad(0, 540, W, 100, (142, 128, 108, 255), (206, 192, 166, 255))
    x, y, w, h = _box(0, 865, 1300, 893)
    cv.grad(0, y - 2, W, h + 4, (232, 220, 194, 255), (214, 200, 176, 255))
    grain(cv, 0, 540, W, 120, 26, 2, 2, 3)
    for px in (170, 372, 593, 872, 1100):
        cv.line(_up((px, 866), (px - 6, 893)), (168, 154, 130), 1.6)
    cv.rect(0, y + h, W, 7, (138, 134, 126))
    cv.rect(0, y + h, W, 2, (232, 224, 208))
    ry = y + h + 7
    cv.rect(0, ry, W, 6, (172, 168, 160))
    cv.grad(0, ry + 5, W, H - ry, (110, 110, 112, 255), (132, 131, 129, 255))
    grain(cv, 0, ry + 5, W, H - ry, 44, 2, 2, 4)
    cv.rect(500, ry, 116, 5, (52, 54, 62))
    for i in range(14):
        cv.rect(504 + i * 8, ry + 1, 4, 3, (14, 14, 18))
    cv.rect(0, 710, W, 4, (228, 228, 222))
    cv.poly([(98, ry + 6), (108, ry + 6), (12, 712), (-2, 712)], (228, 228, 222))
    cv.poly([(1130, ry + 6), (1140, ry + 6), (1198, 712), (1184, 712)], (228, 228, 222))
    # shade thrown by the diners' tables on the terrace
    for a, b in ((190, 470), (516, 580), (590, 685), (712, 885), (890, 1060), (1088, 1200)):
        p, q = _u(a - 6, 858), _u(b + 10, 858)
        cv.ell((p[0] + q[0]) / 2, p[1], (q[0] - p[0]) / 2, 6, (60, 44, 32, 130))
    _neighbours(cv)

    # parapet: rendered charcoal with a shallow central gable
    para = _up((236, 432), (420, 432), (592, 360), (770, 430), (1083, 429), (1083, 512), (236, 512))

    def render(c):
        c.grad(0, 90, W, 170, (76, 80, 90, 255), (54, 56, 65, 255))
        grain(c, 0, 80, W, 190, 40, 70, 20, 5)
        grain(c, 0, 80, W, 190, 24, 12, 6, 6)
    cv.masked(lambda c: c.poly(para, (255, 255, 255)), render)
    cap = _up((234, 430), (420, 430), (592, 358), (770, 428), (1085, 427))
    cv.line([(a, b + 3) for a, b in cap], (28, 29, 34), 4)
    cv.line(cap, (112, 116, 126), 2.4)
    # floodlight and wiring at the right end
    a, b = _u(1090, 466)
    cv.line([(a - 8, b), (a + 14, b - 4), (a + 17, b + 26)], (60, 62, 68), 2, True)
    cv.rect(a - 14, b - 6, 16, 9, (196, 198, 198), 2)
    _facade(cv)

    # verandah roof edge, then the valance below it
    x, y, w, h = _box(161, 507, 1232, 524)
    cv.shadow(x, y + 6, w, 30, 120, 8, 2)
    cv.grad(x, y, w, h, (74, 77, 86, 255), (40, 42, 49, 255))
    cv.rect(x, y, w, 2, (150, 154, 162))
    cv.rect(x, y + h, w, 4, (214, 216, 216))
    x, y, w, h = _box(172, 529, 1222, 552)
    band = Canvas(w, 40, x, y - 4)
    _valance(band, x, y, w, h, 36, 24)
    stamp(cv, band, x, y - 4)
    for px, pw in ((168, 11), (471, 12), (824, 14), (1198, 13)):        # white posts
        x, y, w, h = _box(px - pw / 2, 553, px + pw / 2, 858)
        cv.grad(x, y, w, h, (196, 194, 188, 255), (240, 238, 232, 255))
        cv.rect(x + w * 0.6, y, w * 0.4, h, (110, 110, 118, 110))
        cv.rect(x - 2, y + h - 6, w + 4, 6, (150, 152, 154))
    s = _pix(cv.done(), 0)
    # sign lettering stands off the wall, so it drops a shadow
    sx, sy = _u(602, 476)
    for dx, dy, c in ((-3, 4, (28, 29, 34)), (-2, 3, (28, 29, 34)), (-1, 2, (28, 29, 34)), (0, 1, (170, 170, 170)), (0, 0, (255, 254, 250))):
        for i, ch in enumerate("GEORGE'S"):
            letters(s, ch, sx / 2 + (i - 3.5) * 22 + dx + (-4 if i == 6 else -14 if i == 7 else 0) + 2, sy / 2 - 40 + dy, c, None, 32)
    letters(s, "LIQUOR", 20, (255 + 27) // 2 - 40, (232, 214, 168))
    x, y, w, h = _box(1102, 676, 1140, 728)
    for i, r in enumerate(("NO", "PARK", "ING")):
        letters(s, r, (x + w / 2) / 2, y / 2 - 40 + 5 + i * 8, (40, 42, 49))
    # staff at the pizza bench and one out on the floor
    base = int(_u(0, 738)[1]) // 2 - 40
    for who, px, pose, crop in ((3, 254, "work", 56), (0, 352, "work2", 58), (1, 896, "work", 56)):
        q = _portrait(CREW[who], pose, k=0.68)
        q.fill((206, 206, 214), special_flags=pygame.BLEND_RGB_MULT)
        s.blit(q, (px // 2 - q.get_width() // 2, base - crop), (0, 0, q.get_width(), crop))
    return s


def _neighbours(cv):
    # bottle shop on the left: white parapet, charcoal awning, dark glass door
    cv.poly(_up((-90, 330), (0, 372), (96, 433), (236, 433), (236, 520), (-90, 520)), (238, 238, 236))
    cv.line(_up((-90, 330), (0, 372), (96, 433), (236, 433)), (196, 194, 190), 4)
    x, y, w, h = _box(-90, 505, 158, 548)
    cv.rect(x, y - 2, w + 14, h + 302, (52, 54, 62))
    cv.rect(x, y + h, w, 20, (214, 208, 194))
    cv.rect(x + 20, y + h + 5, 50, 5, (255, 250, 226), 2)
    cv.grad(x, y, w, h, (66, 69, 78, 255), (44, 46, 53, 255))
    cv.rect(x, y, w, 2, (150, 154, 162))
    cv.rect(0, 340, 76, 212, (24, 25, 30))
    cv.grad(6, 346, 64, 140, (52, 54, 62, 255), (22, 23, 27, 255))
    for r in range(3):                  # bottles on lit shelves behind the glass
        for i in range(8):
            c = ((112, 62, 32), (52, 92, 46), (120, 26, 34), (184, 140, 66))[(i * 5 + r) % 4]
            cv.rect(8 + i * 8, 376 + r * 34, 6, 15, c, 1.4)
            cv.rect(10 + i * 8, 370 + r * 34, 2, 6, c)
        cv.rect(8, 391 + r * 34, 60, 2, (120, 128, 138))
    cv.rect(6, 494, 64, 50, (44, 46, 52))
    cv.rect(36, 346, 4, 200, (20, 21, 24))
    cv.rect(42, 420, 2, 44, (200, 206, 212))
    # white and brick building on the right, past the driveway
    cv.poly(_up((1083, 505), (1083, 470), (1172, 440), (1290, 408), (1290, 520), (1083, 520)), (236, 237, 236))
    cv.line(_up((1172, 442), (1290, 410)), (196, 194, 190), 6)
    cv.poly(_up((1172, 440), (1172, 520), (1083, 520), (1083, 470)), (214, 214, 212))
    x, y, w, h = _box(1083, 508, 1300, 840)
    cv.rect(x, y, w, h, (100, 50, 40))
    rnd = random.Random(6)
    for r in range(int(h / 8) + 1):
        for c in range(int(w / 20) + 2):
            cv.rect(x + c * 20 - (10 if r % 2 else 0), y + r * 8, 18, 6, mix((156, 84, 62), rnd.choice([(188, 112, 86), (112, 56, 44)]), rnd.random() * 0.7))
    cv.rect(x + 110, y + 40, 12, h, (40, 42, 49))
    cv.grad(x, y, w - 100, 160, (18, 14, 16, 200), (18, 14, 16, 60))


def _facade(cv):
    """Rendered bulkhead, tiled piers and the black-framed glazing under the verandah."""
    x, y, w, h = _box(163, 524, 1096, 805)
    cv.grad(x, y, w, h, (150, 144, 138, 255), (206, 200, 190, 255))
    x, y, w, h = _box(170, 553, 1096, 591)
    cv.grad(x, y, w, h, (150, 144, 138, 255), (214, 209, 200, 255))
    for px in (250, 400, 560, 700, 900, 1040):
        a, b = _u(px, 557)
        cv.ell(a, b, 34, 12, (255, 240, 206, 90))
        cv.ell(a, b, 7, 2.4, (255, 254, 250))
    # end wall with its meter box, and grey tiled piers
    x, y, w, h = _box(176, 565, 228, 800)
    cv.rect(x, y, w, h, (60, 62, 70))
    cv.rect(x + 6, y + 64, w - 14, h - 64, (214, 210, 202))
    cv.rect(x + 14, y + 4, 30, 24, (238, 236, 230), 1)
    cv.rect(x + 22, y + 12, 14, 3, (110, 112, 116))
    rnd = random.Random(2)
    for a, b in ((229, 280), (1049, 1096)):
        x, y, w, h = _box(a, 590, b, 806)
        cv.rect(x, y, w, h, (74, 74, 78))
        for r in range(6):
            for c in range(2):
                cv.rect(x + c * w / 2 + 1, y + r * h / 6 + 1, w / 2 - 2, h / 6 - 2, mix((122, 120, 117), (96, 95, 94), rnd.random()))
        cv.grad(x, y, w, 30, (20, 20, 24, 120), (20, 20, 24, 0))
    # notices stuck to the left pier
    tints = [(92, 138, 196), (222, 190, 130), (176, 60, 58), (70, 140, 156), (232, 228, 216), (204, 136, 66), (60, 86, 136), (214, 130, 142)]
    for r in range(5):
        for c in range(2):
            x, y, w, h = _box(231 + c * 25, 630 + r * 24 - c * 4, 249 + c * 25, 650 + r * 24 - c * 4)
            q = tints[(r * 2 + c * 3) % len(tints)]
            cv.rect(x + 1, y + 2, w, h, (40, 40, 46))
            cv.rect(x, y, w, h, (248, 246, 240))
            cv.rect(x + 2, y + 2, w - 4, h * 0.52, q)
            cv.poly([(x + 2, y + 2 + h * 0.52), (x + w * 0.5, y + h * 0.26), (x + w - 2, y + 2 + h * 0.52)], dark(q, 0.4))
            cv.rect(x + 3, y + h * 0.76, w * 0.6, 2, (130, 132, 138))
    # tiled base under the glass
    x, y, w, h = _box(280, 736, 1050, 806)
    cv.rect(x, y, w, h, (70, 70, 74))
    for i in range(24):
        cv.rect(x + i * w / 24 + 1, y + 4, w / 24 - 2, h - 4, mix((112, 111, 109), (92, 91, 91), rnd.random()))
    # frames, then the glass
    x, y, w, h = _box(278, 588, 1052, 744)
    cv.rect(x, y, w, h, (22, 23, 27))
    inside = _make_interior()
    gx, gy = CLIP[:2]
    for a, b in PANES:
        x, y, w, h = _box(a, 595, b, 738)
        cv.surf.blit(inside.surf, [int(v) for v in cv._pt((x, y))], (int((x - gx) * 2), int((y - gy) * 2), int(w * 2), int(h * 2)))
        cv.rect(x - 3, y, 2, h, (92, 96, 106))
        cv.rect(x - 1, y - 2, w + 2, 2, (92, 96, 106))
        cv.grad(x, y, w, 12, (0, 0, 0, 130), (0, 0, 0, 0))
    # bamboo in the right-hand window
    rnd = random.Random(5)
    for i in range(22):
        a, b = _u(rnd.uniform(950, 1040), 738)
        q = rnd.uniform(40, 92)
        cv.line([(a, b), (a + rnd.uniform(-10, 10), b - q)], mix((92, 118, 52), (180, 160, 92), rnd.random()), 2)
    x, y, w, h = _box(1102, 676, 1140, 728)        # driveway notice
    cv.rect(x - 1, y - 1, w + 2, h + 2, (40, 42, 49))
    cv.rect(x + 1, y + 1, w - 2, h - 2, (244, 243, 238))


def _make_terrace():
    """Pine tables and benches behind the glass balustrade."""
    cv = Canvas(W, 190, 0, 480)
    pine, end = (220, 172, 104), (192, 142, 82)

    def top(a, b, y, t=7, depth=5):
        x, yy, w, h = _box(a, y, b, y + t)
        cv.poly([(x + 5, yy - depth), (x + w - 5, yy - depth), (x + w, yy), (x, yy)], light(pine, 0.35))
        _pine_box(cv, x, yy, w, h, pine, 3)
        cv.rect(x, yy + h - 2, w, 2, dark(pine, 0.45))

    def slab(a, b, y, foot=858, c=end):
        x, yy, w, h = _box(a, y, b, foot)
        _pine_box(cv, x, yy, w, h, c, 5)
        cv.grad(x, yy, w, 14, (50, 30, 20, 140), (50, 30, 20, 0))
        cv.rect(x + w * 0.8, yy, w * 0.2, h, (70, 40, 20, 90))
    # the long table and the bench with curved braces at the left end
    top(300, 452, 784)
    slab(388, 432, 792, 842)
    slab(222, 262, 792, 842)
    p, q = _u(236, 852), _u(372, 790)
    cv.line([p, (p[0] + 50, p[1] - 44), (p[0] + 96, q[1] + 4), q], (150, 98, 52), 6, True)
    top(181, 468, 812)
    for a in (204, 355, 460):
        slab(a, a + 10, 820)
    for a, b in ((516, 578), (712, 776), (886, 942), (1094, 1152)):       # tables, end on
        slab(a + 5, b - 5, 792, 860, (202, 152, 90))
        top(a - 4, b + 4, 786, 8, 7)
    top(940, 1066, 788)
    slab(1030, 1052, 796, 846)
    for a, b in ((470, 494), (590, 620), (648, 680), (784, 818), (838, 876), (950, 1008), (1056, 1084), (1168, 1196)):   # benches
        slab(a + 3, b - 3, 812, 862)
        top(a, b, 805, 7, 6)
    _balustrade(cv)
    return _pix(cv.done(), 0)


def _balustrade(cv):
    x0, yt = _u(137, 744)
    x1, yb = _u(1240, 862)
    ym = _u(0, 813)[1]
    y, h = _u(0, 753)[1], 34                # black band across the upper glass
    cv.grad(x0 + 6, y, x1 - x0 + 60, h, (44, 46, 53, 255), (22, 23, 27, 255))
    cv.rect(x0 + 6, y, x1 - x0 + 60, 2, (92, 96, 106))
    for a in (170, 420, 640, 905, 1040):
        px = _u(a, 0)[0]
        cv.poly([(px + 30, y + 2), (px + 62, y + 2), (px + 44, y + h), (px + 12, y + h)], (84, 88, 98))
    for a in (252, 477, 698, 962, 1114):
        px, py = _u(a, 770)
        _emblem(cv, px, py, 1.0)

    def tube(xa, xb, y, r):
        cv.rect(xa, y - r, xb - xa, r * 2, (110, 118, 128), 2)
        cv.rect(xa, y - r, xb - xa, r, (206, 212, 218), 2)
        cv.rect(xa + 2, y - r * 0.6, xb - xa - 4, 2, (255, 254, 250))

    def post(a, top, w=6):
        px = _u(a, 0)[0]
        cv.rect(px - w / 2, top, w, yb + 4 - top, (120, 128, 138), 1)
        cv.rect(px - w / 2, top, w * 0.4, yb + 4 - top, (250, 252, 253))
        cv.rect(px - w, yb + 1, w * 2, 4, (170, 176, 184), 1)
    for a in (138, 372, 593, 872, 1100, 1226):
        post(a, yt)
    for a in (147, 480, 824, 1016, 1180):
        post(a, ym)
    for a in (264, 432, 660, 735, 930, 1062):       # glass clamps at the foot
        px = _u(a, 0)[0]
        cv.rect(px - 3, yb - 8, 6, 13, (150, 158, 168))
        cv.rect(px - 3, yb - 8, 2, 13, (250, 252, 253))
    tube(x0 + 6, W + 20, ym, 3)
    tube(x0 - 4, W + 20, yt, 5)


def _make_lamp_post():
    """Black heritage street lamp with parking signs."""
    cv = Canvas(120, 616, 1098, 40)
    x, y = _u(1158, 868)
    blk, hi = (34, 36, 42), (104, 110, 120)
    cv.rect(x - 28, y - 14, 56, 22, blk, 6)
    cv.ell(x, y - 13, 26, 5, (62, 66, 74))
    cv.rect(x - 11, 116, 22, y - 126, blk)
    cv.rect(x - 7, 116, 4, y - 126, hi)
    cv.rect(x - 3, 116, 4, y - 126, (62, 66, 74))
    cv.rect(x - 13, 220, 26, 8, (62, 66, 74), 2)
    cv.rect(x - 9, 104, 18, 14, (170, 176, 182), 2)
    cv.poly([(x - 14, 66), (x + 14, 66), (x + 5, 100), (x - 5, 100)], (226, 234, 240))
    for d in (-1, 1):
        cv.line([(x + d * 5, 105), (x + d * 17, 66)], (150, 158, 168), 3)
    cv.ell(x, 63, 43, 9, blk)
    cv.poly([(x - 42, 62), (x - 30, 50), (x - 9, 45), (x + 9, 45), (x + 30, 50), (x + 42, 62)], blk, True)
    cv.poly([(x - 30, 53), (x - 10, 47.5), (x + 4, 47.5), (x - 12, 54)], hi)
    cv.ell(x, 65, 32, 4, (222, 224, 220))
    for i in (0, 1):                        # one-hour parking signs
        a = x - 34 + i * 35
        cv.rect(a - 1, 371, 35, 54, (110, 118, 128), 2)
        cv.rect(a + 1, 373, 31, 50, (246, 248, 248), 1)
        if i:
            cv.rect(a + 8, 398, 18, 18, (44, 92, 164))
            cv.rect(a + 14, 401, 4, 10, (255, 255, 255))
            cv.rect(a + 14, 409, 8, 3, (255, 255, 255))
        else:
            cv.rect(a + 7, 400, 20, 3, (40, 120, 60))
            cv.rect(a + 7, 407, 14, 3, (40, 120, 60))
    s = _pix(cv.done(), 0)
    for i in (0, 1):
        letters(s, "1P", (x - 17 + i * 35 - 1098) / 2, 175, (40, 110, 56))
    return s


_WALKERS = ((SKINS[1], (52, 70, 104), (64, 66, 74), HAIRS[1], 1), (SKINS[3], (206, 196, 178), (52, 62, 88), HAIRS[0], 0),
            (SKINS[0], (150, 58, 56), (120, 112, 98), HAIRS[3], 0))


def _make_walker(who, f):
    """Someone strolling along the verandah, side on; f is the step frame, 0 to 5."""
    skin, shirt, legs, hair, pack = _WALKERS[who]
    cv = Canvas(110, 222)
    X, hip = 55, 116
    a = f / 6 * TAU

    def leg(ph, c):
        s = math.sin(a + ph)
        knee = (X + s * 14 + 3, hip + 46)
        lift = max(0, math.cos(a + ph)) * 9
        foot = (X + s * 26 - lift * 0.6, 208 - lift)
        cv.line([(X, hip), knee, foot], c, 15)
        cv.line([(foot[0] - 2, foot[1] + 5), (foot[0] + 12, foot[1] + 6)], (226, 226, 222), 8)

    def arm(ph, c):
        s = math.sin(a + ph)
        el = (X + s * 13 - 2, 88)
        cv.line([el, (X + s * 24 + 5, 112)], skin, 8)
        cv.circ(X + s * 24 + 6, 115, 5, skin)
        cv.line([(X, 56), el], c, 12)
    arm(0, dark(shirt, 0.3))
    leg(math.pi, dark(legs, 0.3))
    leg(0, legs)
    cv.poly([(X - 15, 50), (X - 4, 44), (X + 9, 47), (X + 15, 64), (X + 13, 94), (X + 14, 122), (X - 14, 122), (X - 16, 90)], shirt, True)
    if pack:
        cv.rect(X - 32, 52, 21, 46, (44, 60, 92), 8)
        cv.rect(X - 30, 74, 15, 18, (58, 76, 112), 4)
    cv.rect(X - 4, 34, 10, 14, dark(skin, 0.18), 3)
    cv.ell(X + 3, 25, 12, 14.5, skin)
    cv.poly([(X + 13, 23), (X + 19, 29), (X + 13, 31)], skin)
    cv.poly([(X + 13, 15), (X + 5, 7), (X - 9, 9), (X - 14, 22), (X - 10, 38), (X - 3, 33), (X, 22), (X + 9, 19)], hair, True)
    arm(math.pi, shirt)
    s = _pix(_volume(cv.done(), (-6, -3), 8, (150, 142, 158), (20, 18, 14)))
    dots(s, (30, 22, 26), [(32, 11), (32, 12)])
    dots(s, mix(skin, (150, 38, 44), 0.5), [(32, 16), (33, 16)])
    return outline(s)


def draw_title_exterior(surf, t):
    show(surf, art("title_sky", _make_title_sky), -100 + 100 * math.cos(t * 0.02), 0)
    for i in range(3):
        x = (t * (26 + i * 8) + i * 430 + 250) % (W + 120) - 60
        _gull(surf, x, 34 + i * 22 + 9 * math.sin(t * 0.7 + i * 2), t + i * 1.3, far=i == 1)
    surf.blit(art("street", _make_street), (0, 80))
    # a car going past, mirrored faintly in the front windows
    old = surf.get_clip()
    d = (t * 150 + 300) % 1900
    if d < CLIP[2] + 420:
        for a, b in PANES:
            x, y, w, h = _box(a, 595, b, 738)
            surf.set_clip(pygame.Rect(snap(x), snap(y), snap(w), snap(h)).clip(old))
            surf.blit(cached("ghost", _make_ghost), (snap(CLIP[0] + CLIP[2] - d), 418), special_flags=ADD)
        surf.set_clip(old)
    # people strolling under the verandah
    span, d = 1700, t * 62 + 330
    who, f = int(d // span) % len(_WALKERS), int(t * 6) % 6
    show(surf, art(("walker", who, f), lambda: _make_walker(who, f)), d % span - 150, 398)
    surf.blit(art("terrace", _make_terrace), (0, 480))
    surf.blit(art("lamp_post", _make_lamp_post), (1098, 40))


def _make_ghost():
    car = _car("van", (240, 242, 242), 340)
    s = pygame.Surface(car.get_size())
    s.blit(car, (0, 0))
    s.fill((40, 44, 50), special_flags=pygame.BLEND_RGB_MULT)
    return _conv(s, False)
