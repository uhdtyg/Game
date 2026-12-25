"""Scene art: dining room, bay view, customers, kitchen stations and the title street.

Everything is drawn from code. Shapes are painted on 2-3x canvases, smooth-scaled down
and cached (premultiplied alpha), so a frame is mostly plain blits.
The look is an interpretation of a casual family eatery on the Apollo Bay foreshore.
"""
import math
import random
from collections import OrderedDict

import pygame

from . import data

W, H = data.W, data.H
PM = pygame.BLEND_PREMULTIPLIED
ADD = pygame.BLEND_RGB_ADD
TAU = math.tau

# palette
CREAM = (250, 240, 218)
CREAM_D = (232, 215, 185)
INK = (52, 46, 58)
NAVY = (30, 72, 104)
BLUE = (48, 116, 158)
RED = (214, 84, 66)
WOOD = (196, 138, 84)
WOOD_D = (156, 102, 60)
WOOD_L = (222, 170, 114)
STEEL = (196, 206, 210)
STEEL_D = (138, 152, 160)
STEEL_L = (228, 234, 236)
KITCHEN = (44, 66, 76)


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

    def __init__(self, w, h, ox=0, oy=0, s=3, bg=None):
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

    def text(self, txt, size, cx, cy, c, max_w=None):
        f = _font(int(size * self.s)).render(txt, True, c)
        if max_w and f.get_width() > max_w * self.s:
            f = pygame.transform.smoothscale(f, (int(max_w * self.s), int(f.get_height() * max_w * self.s / f.get_width())))
        X, Y = self._pt((cx, cy))
        self.surf.blit(f, (X - f.get_width() / 2, Y - f.get_height() / 2))

    def done(self):
        size = (int(self.w), int(self.h))
        if self.bg:
            return _conv(pygame.transform.smoothscale(self.surf, size), False)
        return _conv(pygame.transform.smoothscale(self.surf.premul_alpha(), size))


_fonts = {}
_cache = {}


def _font(size):
    if not pygame.font.get_init():
        pygame.font.init()
        _fonts.clear()
    if size not in _fonts:
        _fonts[size] = pygame.font.Font(None, size)
    return _fonts[size]


def cached(key, fn):
    s = _cache.get(key)
    if s is None:
        s = _cache[key] = fn()
    return s


def blit(dst, src, pos):
    dst.blit(src, pos, special_flags=PM)


def _glow(r, col):
    """Additive radial glow."""
    def make():
        s = pygame.Surface((r * 2, r * 2))
        for i in range(r, 0, -1):
            pygame.draw.circle(s, mix((0, 0, 0), col, (1 - i / r) ** 2), (r, r), i)
        return _conv(s, False)
    return cached(("glow", r, col), make)


def _puff(r, a, col):
    r, a = max(2, int(r)), max(0, min(255, int(a / 12) * 12))

    def make():
        n = 32
        s = pygame.Surface((n * 2, n * 2), pygame.SRCALPHA)
        for i in range(n, 0, -1):
            pygame.draw.circle(s, (*col, int(a * (1 - (i / n) ** 2))), (n, n), i)
        return _conv(pygame.transform.smoothscale(s.premul_alpha(), (r * 2, r * 2)))
    return cached(("puff", r, a, col), make)


def _puffs(surf, x, y, t, col, n=4, rise=46, alpha=110, size=11, spread=7, seed=0.0, rate=0.45):
    for i in range(n):
        ph = (t * rate + i / n + seed) % 1
        a = alpha * math.sin(ph * math.pi)
        if a >= 12:
            r = int(size * (0.5 + ph))
            blit(surf, _puff(r, a, col), (x + math.sin(ph * 5 + i * 2.1 + seed * 9) * spread - r, y - rise * ph - r))


# --------------------------------------------------------------- bay outlook
VX, VY, VW, VH = 100, 54, 1168, 178       # the window opening
HORIZON = 128

_KEYS = [  # progress, sky top, sky bottom, sea far, sea near, land tint, room tint
    (0.00, (92, 174, 226), (212, 236, 240), (54, 138, 178), (112, 204, 204), (255, 255, 255), (255, 255, 255)),
    (0.45, (106, 178, 220), (242, 236, 214), (58, 134, 172), (124, 202, 196), (255, 250, 236), (255, 252, 242)),
    (0.75, (122, 146, 200), (255, 204, 144), (96, 122, 164), (200, 178, 160), (255, 218, 180), (255, 234, 210)),
    (1.00, (82, 80, 148), (255, 142, 104), (104, 84, 138), (232, 144, 128), (206, 146, 156), (244, 206, 190)),
]


def _key(p):
    for a, b in zip(_KEYS, _KEYS[1:]):
        if p <= b[0]:
            k = clamp((p - a[0]) / (b[0] - a[0]))
            return [mix(a[i], b[i], k) for i in range(1, 7)]
    return list(_KEYS[-1][1:])


def _shore(x):
    """Waterline of the crescent beach."""
    d = (700 - x) / 590
    return 190 - (52 * abs(d) ** 1.7 if d > 0 else 30 * abs(d) ** 1.5)


def _pine(cv, x, base, h, c=(44, 92, 74)):
    """Norfolk Island pine: a slim trunk with tidy, layered, upswept branches."""
    cv.line([(x, base), (x, base - h)], (104, 78, 60), max(1.0, h * 0.028))
    n = 9
    for i in range(n):
        k = i / (n - 1)
        y = base - h * (0.17 + 0.78 * k)
        w = h * (0.25 * (1 - k) + 0.025)
        d = h * 0.062
        col = mix(c, (112, 160, 104), 0.12 + 0.2 * (i % 2))
        cv.poly([(x - w, y - d * 0.5), (x - w * 0.55, y + d * 0.35), (x, y + d * 0.65), (x + w * 0.55, y + d * 0.35),
                 (x + w, y - d * 0.5), (x + w * 0.4, y - d * 0.55), (x, y - d * 1.3), (x - w * 0.4, y - d * 0.55)], col)
    cv.line([(x, base - h * 0.93), (x, base - h * 1.03)], c, max(0.8, h * 0.016))


def _make_land():
    """Hills, beach, foreshore and pines; the sky and sea areas stay clear."""
    cv = Canvas(VW, VH, VX, VY)

    def ridge(pts, base, col):
        cv.poly(smooth(pts, False) + [(pts[-1][0], base), (pts[0][0], base)], col)
    rnd = random.Random(4)
    # the far coast towards Skenes Creek, then the Otways stepping closer
    ridge([(90, 92), (200, 86), (290, 94), (380, 101), (470, 109), (560, 118), (640, 126), (668, 129)], 131, (150, 184, 190))
    ridge([(90, 78), (150, 72), (220, 82), (290, 92), (360, 104), (430, 113), (500, 124), (524, 131)], 134, (108, 156, 142))
    ridge([(90, 92), (140, 88), (200, 101), (262, 106), (320, 119), (380, 127), (424, 137)], 141, (82, 138, 104))
    for _ in range(80):     # tree texture on the closest hill
        x = rnd.uniform(100, 330)
        cv.ell(x, rnd.uniform(110, 130) + (x - 100) * 0.03, rnd.uniform(3, 7), 2.6, mix((82, 138, 104), (50, 104, 84), rnd.random() * 0.55))
    # southern headland, breakwater and harbour masts
    ridge([(1128, 129), (1165, 121), (1210, 114), (1276, 108)], 134, (112, 158, 128))
    cv.poly([(1020, 133), (1030, 128.5), (1160, 127), (1160, 134)], (128, 122, 124))
    for x, h in ((1098, 15), (1112, 19), (1128, 13)):
        cv.line([(x, 128), (x, 128 - h)], (240, 240, 236), 1)
        cv.poly([(x - 6, 126), (x + 6, 126), (x + 4, 130), (x - 5, 130)], (250, 250, 246))
    # sand
    xs = range(96, 1281, 8)
    cv.poly([(x, _shore(x)) for x in xs] + [(1280, 240), (96, 240)], (222, 192, 146))
    cv.poly([(x, _shore(x) + 1 + 7 * _depth(x)) for x in xs] + [(1280, 240), (96, 240)], (245, 222, 174))
    # coastal scrub that narrows round the crescent, and a few houses at the foot of the hills
    cv.poly([(x, _shore(x) + 2.5 + 24 * _depth(x) ** 1.4 + 1.5 * math.sin(x * 0.09)) for x in xs] + [(1280, 240), (96, 240)], (150, 178, 108))
    cv.poly([(x, _shore(x) + 7 + 26 * _depth(x) ** 1.3) for x in xs] + [(1280, 240), (96, 240)], (128, 170, 98))
    for i in range(13):
        x = 112 + i * 17 + rnd.uniform(-4, 4)
        y = _shore(x) + 2 + rnd.uniform(-1, 4)
        cv.rect(x, y - 5, 8, 5, rnd.choice([(252, 248, 238), (240, 222, 200), (216, 228, 232)]))
        cv.poly([(x - 1.5, y - 5), (x + 4, y - 9), (x + 9.5, y - 5)], rnd.choice([(188, 98, 80), (120, 120, 132)]))
    # foreshore lawn, path and the edge of the Great Ocean Road
    cv.rect(96, 217, 1190, 20, (128, 170, 98))
    cv.rect(96, 219, 1190, 5, (238, 224, 196))
    cv.rect(96, 225.5, 1190, 8, (120, 122, 132))
    # little beach people and umbrellas
    for x, y, c in ((610, 204, RED), (775, 203, (244, 188, 72)), (882, 200, BLUE)):
        cv.ell(x + 5, y + 7, 10, 2, (90, 60, 50, 60))
        cv.line([(x, y + 7), (x, y - 5)], (250, 248, 240), 1.2)
        cv.poly([(x - 10, y - 2), (x - 6, y - 8), (x, y - 10), (x + 6, y - 8), (x + 10, y - 2)], c)
        cv.poly([(x - 3, y - 2), (x, y - 10), (x + 3, y - 2)], light(c, 0.8))
    for x, h in ((226, 82), (338, 100), (560, 112), (740, 104), (842, 88), (1012, 114), (1172, 98)):
        cv.ell(x + 12, 219, h * 0.2, 2.4, (50, 80, 60, 80))
        _pine(cv, x, 219, h)
    for x in range(120, 1268, 74):      # post-and-rail beside the path
        cv.rect(x, 211, 2.4, 9, (236, 226, 206))
    cv.line([(96, 213), (1280, 213)], (236, 226, 206), 1.4)
    return cv.done()


def _depth(x):
    return (_shore(x) - HORIZON) / 62


def _make_cloud(i, big=1.0, tint=(255, 255, 255)):
    rnd = random.Random(i * 7 + 2)
    w, h = int(130 * big), int(56 * big)
    cv = Canvas(w, h)
    base = h - 8 * big
    puffs = [(w * (0.2 + 0.6 * k / 4) + rnd.uniform(-5, 5), (9 + 9 * math.sin(math.pi * (k + 0.6) / 5) + rnd.uniform(0, 5)) * big) for k in range(5)]
    for c, dy in (((236, 238, 244, 255), 0), ((255, 253, 248, 255), -2.5 * big)):
        for x, r in puffs:
            cv.circ(x, base - r * 0.75 + dy, r, c)
        cv.rect(w * 0.12, base - 8 * big + dy, w * 0.76, 9 * big, c, 4.5 * big)
    s = cv.done()
    s.fill((*(int(v * 0.8) for v in tint), 205), special_flags=pygame.BLEND_RGBA_MULT)
    return s


# --------------------------------------------------------------- dining room
def _make_room():
    """Everything indoors above the counter, with a clear hole for the windows."""
    cv = Canvas(W, 350, s=2)
    cv.rect(0, 0, W, 350, CREAM)
    cv.rect(0, 0, W, 47, (60, 84, 94))
    cv.rect(0, 232, W, 34, (224, 206, 176))
    for x in range(0, W, 32):
        cv.rect(x, 234, 1.4, 28, (206, 186, 154))
    # tiled floor in perspective
    y0, rows = 262, 7
    cv.rect(0, y0, W, 90, (246, 234, 212))
    ys = [y0 + 88 * (k / rows) ** 1.45 for k in range(rows + 1)]
    for r in range(rows):
        za, zb = 1 + (ys[r] - y0) / 60, 1 + (ys[r + 1] - y0) / 60
        for c in range(-16, 17):
            if (r + c) % 2:
                cv.poly([(640 + c * 48 * za, ys[r]), (640 + (c + 1) * 48 * za, ys[r]),
                         (640 + (c + 1) * 48 * zb, ys[r + 1]), (640 + c * 48 * zb, ys[r + 1])], (150, 190, 192))
    cv.grad(0, y0, W, 16, (70, 50, 60, 70), (70, 50, 60, 0))
    cv.rect(0, 258, W, 5, WOOD_D)
    # sunlight falling through the panes
    for i in range(4):
        x = 120 + i * 292
        cv.poly([(x + 20, 264), (x + 262, 264), (x + 226, 312), (x - 60, 312)], (255, 246, 206, 62))
    # laminate tables with bentwood chairs
    for i, x in enumerate((307, 622, 937, 1236)):
        _table(cv, x, i)
    # menu boards on the left-hand wall
    cv.shadow(8, 60, 84, 128, 70, 6)
    cv.rect(6, 56, 84, 128, WOOD_D, 4)
    cv.rect(10, 60, 76, 120, (44, 58, 62), 2)
    cv.text("MENU", 21, 48, 72, (252, 214, 120))
    for i, (n, c) in enumerate((("FISH & CHIPS", (150, 208, 220)), ("PIZZA", (244, 150, 120)),
                                ("SOUVLAKI", (178, 214, 140)), ("BURGERS", (250, 206, 130)))):
        y = 90 + i * 23
        cv.text(n, 14, 48, y, c, 68)
        for k in range(2):
            cv.line([(16, y + 7.5 + k * 4), (56 - k * 9, y + 7.5 + k * 4)], (142, 156, 156), 1)
            cv.line([(70, y + 7.5 + k * 4), (79, y + 7.5 + k * 4)], (206, 204, 190), 1)
    # pot plant beneath
    cv.ell(48, 300, 28, 6, (60, 40, 60, 60))
    for a, ln in ((-68, 46), (-40, 56), (-16, 64), (10, 66), (34, 58), (62, 46), (-90, 32), (86, 32)):
        dx, dy = math.sin(math.radians(a)), -math.cos(math.radians(a))
        tip, m = (48 + dx * ln * 0.75, 266 + dy * ln), (48 + dx * ln * 0.32, 266 + dy * ln * 0.6)
        g = mix((70, 132, 92), (120, 176, 104), (a % 50) / 50)
        cv.poly([(48, 268), (m[0] - 6, m[1]), tip, (m[0] + 6, m[1] + 2)], g, True)
        cv.line([(48, 268), m, tip], dark(g, 0.15), 1)
    cv.poly([(28, 264), (68, 264), (63, 300), (33, 300)], RED)
    cv.rect(26, 260, 44, 8, light(RED, 0.15), 2)
    # window frame
    cv.shadow(VX - 6, VY - 6, VW + 12, VH + 14, 60, 5)
    cv.rect(VX - 7, VY - 7, VW + 14, VH + 14, (255, 252, 244), 3)
    cv.rect(VX - 12, 232, VW + 24, 9, (255, 252, 244), 2)
    cv.rect(VX - 12, 240, VW + 24, 3, (206, 188, 160))
    s = cv.surf
    hole = pygame.Rect(VX * 2, VY * 2, VW * 2, VH * 2)
    s.fill((0, 0, 0, 0), hole)
    for x in (392, 684, 976):
        cv.rect(x - 5, VY, 10, VH, (255, 252, 244))
        cv.rect(x + 3, VY, 2, VH, (222, 208, 186))
    cv.rect(VX, VY, VW, 3, (222, 208, 186))
    for i in range(4):      # a faint sheen on the glass
        x = 105 + i * 292
        cv.poly([(x + 190, VY + 3), (x + 236, VY + 3), (x + 136, 232), (x + 90, 232)], (255, 255, 255, 20))
        cv.poly([(x + 246, VY + 3), (x + 258, VY + 3), (x + 158, 232), (x + 146, 232)], (255, 255, 255, 20))
    # chairs and tables stand in front of the sill
    for i, x in enumerate((307, 622, 937, 1236)):
        _condiments(cv, x, i)
    return cv.done()


def _table(cv, x, i):
    cv.ell(x, 306, 78, 7, (60, 40, 60, 55))
    for d in (-1, 1):       # chairs
        c = (BLUE, RED)[i % 2]
        cx = x + d * 66
        cv.line([(cx + d * 9, 246), (cx + d * 11, 306)], dark(c, 0.25), 3)
        cv.line([(cx - d * 9, 280), (cx - d * 11, 306)], dark(c, 0.25), 3)
        cv.rect(cx - 14, 276, 28, 6, c, 3)
        cv.rect(min(cx + d * 5, cx + d * 12), 242, 7, 28, c, 3)
    cv.rect(x - 3, 262, 6, 40, STEEL_D)
    cv.rect(x - 20, 300, 40, 5, STEEL_D, 2.5)


def _condiments(cv, x, i):
    cv.rect(x - 56, 258, 112, 9, (230, 222, 208), 4)
    cv.rect(x - 56, 264, 112, 4, (176, 160, 142), 2)
    # sauce, mustard, napkins
    cv.rect(x - 13, 244, 8, 14, RED, 3)
    cv.poly([(x - 11, 245), (x - 7, 245), (x - 9, 238)], light(RED, 0.2))
    cv.rect(x - 2, 246, 7, 12, (244, 190, 70), 3)
    cv.poly([(x, 247), (x + 3, 247), (x + 1.5, 240)], (250, 216, 130))
    cv.rect(x + 9, 247, 14, 11, STEEL_D, 2)
    cv.rect(x + 11, 243, 10, 6, (255, 255, 252), 1)


def _make_kitchen():
    cv = Canvas(W, H - 346, 0, 346, s=2, bg=KITCHEN)
    # white-ish wall tiles, dimmed so stations stand out
    for r in range(8):
        for c in range(-1, 22):
            cv.rect(c * 62 + (31 if r % 2 else 0), 346 + r * 20, 60, 18, mix(KITCHEN, (110, 146, 152), 0.16 + 0.05 * ((r * 7 + c * 5) % 3)), 2)
    cv.rect(0, 502, W, H - 502, (58, 78, 86))
    cv.rect(0, 502, W, 2, (124, 150, 156))
    cv.grad(0, 348, W, 16, (14, 20, 30, 130), (14, 20, 30, 0))
    cv.rect(0, 598, W, 130, (36, 52, 62))
    cv.rect(0, 598, W, 2, (90, 114, 122))
    return cv.done()


_rooms = OrderedDict()


def _lit(p):
    """Sky, tinted land and room for a quantised time of day."""
    q = int(clamp(p) * 240)
    if q in _rooms:
        return _rooms[q]
    sky_t, sky_b, sea_f, sea_n, land_c, room_c = _key(q / 240)
    sky = pygame.Surface((VW, VH))
    g = pygame.Surface((1, 2))
    g.set_at((0, 0), sky_t)
    g.set_at((0, 1), sky_b)
    hz = HORIZON - VY
    sky.blit(pygame.transform.smoothscale(g, (VW, hz)), (0, 0))
    g.set_at((0, 0), sea_f)
    g.set_at((0, 1), sea_n)
    sky.blit(pygame.transform.smoothscale(g, (VW, 66)), (0, hz))
    sky.fill(mix(sky_b, sea_f, 0.45), (0, hz, VW, 1))
    # sun: high over the sea, down to the Otways
    k = q / 240
    sx, sy = 1006 - 560 * k, 70 + 54 * k ** 1.7
    warm = mix((255, 246, 214), (255, 168, 96), clamp(k * 1.5 - 0.5))
    hazy = mix((0, 0, 0), warm, 0.5)
    sky.set_clip((0, 0, VW, hz))
    gl = _glow(150, tuple(v // 16 * 16 for v in hazy))
    sky.blit(gl, (sx - VX - 150, sy - VY - 150), special_flags=ADD)
    sun = cached(("sun", tuple(v // 16 for v in warm)), lambda: _disc(15, warm))
    blit(sky, sun, (sx - VX - 16, sy - VY - 16))
    sky.set_clip(None)
    land = cached("land", _make_land).copy()
    land.fill(land_c, special_flags=pygame.BLEND_RGB_MULT)
    room = cached("room", _make_room).copy()
    room.fill(room_c, special_flags=pygame.BLEND_RGB_MULT)
    out = _rooms[q] = (_conv(sky, False), land, room, sx, sea_n, sea_f, land_c, warm)
    while len(_rooms) > 2:
        _rooms.popitem(last=False)
    return out


def _disc(r, c):
    cv = Canvas(r * 2 + 2, r * 2 + 2)
    cv.circ(r + 1, r + 1, r, c)
    cv.circ(r + 1, r + 1, r * 0.8, light(c, 0.5))
    return cv.done()


def _gull(surf, x, y, t, size=1.0, col=(255, 255, 252)):
    f = int(t * 9) % 8 if math.sin(t * 0.9) > -0.2 else 2

    def make():
        lift = math.sin(f / 8 * TAU) * 5 * size
        w = int(30 * size)
        cv = Canvas(w, int(22 * size))
        c, m = w / 2, 12 * size
        cv.line([(c - 13 * size, m - 2 * size - lift), (c - 6 * size, m - 4 * size - lift * 0.4), (c, m), (c + 6 * size, m - 4 * size - lift * 0.4),
                 (c + 13 * size, m - 2 * size - lift)], col, 1.8 * size, True)
        cv.ell(c, m + 0.6 * size, 4 * size, 1.9 * size, col)
        for d in (-1, 1):
            cv.circ(c + d * 13 * size, m - 2 * size - lift, 1 * size, (90, 94, 108))
        return cv.done()
    blit(surf, cached(("gull", f, size, col), make), (x - 15 * size, y - 11 * size))


def draw_background(surf, t, day_progress):
    sky, land, room, sx, sea_n, sea_f, land_c, warm = _lit(day_progress)
    old = surf.get_clip()
    surf.set_clip(pygame.Rect(VX, VY, VW, VH).clip(old))
    surf.blit(sky, (VX, VY))
    for i, (y, sp, big) in enumerate(((58, 5, 0.9), (72, 3.2, 0.65), (62, 4.2, 0.75))):
        x = (i * 460 + 330 + t * sp) % (VW + 160) + VX - 140
        tint = tuple(v // 12 * 12 + 11 for v in mix(land_c, (255, 236, 226), 0.35))
        blit(surf, cached(("cloud", i, tint), lambda i=i, big=big, tint=tint: _make_cloud(i, big, tint)), (x, y - 9))
    # breaking waves rolling in along the crescent
    foam = mix((255, 255, 255), land_c, 0.55)
    for i in range(4):
        ph = (t * 0.075 + i / 4) % 1
        d = 50 * (1 - ph) ** 1.15
        col = mix(sea_f if ph < 0.3 else sea_n, foam, clamp(ph * 1.5))
        top, bot = [], []
        for x in range(150, 1281, 26):
            k = _depth(x)
            y = _shore(x) - d * k + 1.2 * math.sin(x * 0.03 + i * 2 + t * 0.4)
            y = max(HORIZON + 2, y)
            th = (0.6 + 3.8 * ph * (0.6 + 0.4 * math.sin(x * 0.017 + i * 1.7))) * k
            top.append((x, y - th))
            bot.append((x, y + 0.5))
        pygame.draw.polygon(surf, col, top + bot[::-1])
        pygame.draw.aalines(surf, col, False, top)
    # sun glitter
    glint = mix(sea_n, light(warm, 0.4), 0.8)
    for i in range(16):
        y = HORIZON + 3 + i * 3
        tw = math.sin(t * 2.1 + i * 2.4)
        if tw > -0.3 and y < _shore(sx) - 6:
            x, w = sx + math.sin(i * 5.1 + t * 0.3) * (5 + i * 2.2), (3 + i * 0.9) * (0.6 + 0.4 * tw)
            pygame.draw.line(surf, glint, (x - w, y), (x + w, y), 1 + (i > 7))
    blit(surf, land, (VX, VY))
    # swash sliding up and down the wet sand
    reach = 3 + 3 * math.sin(t * 0.47)
    pts = [(x, _shore(x) + reach * _depth(x) + math.sin(x * 0.05 + t * 0.5)) for x in range(330, 1130, 20)]
    pygame.draw.lines(surf, foam, False, pts, 2)
    for i in range(4):
        x = (t * (17 + i * 4) + i * 330) % (VW + 80) + VX - 40
        _gull(surf, x, 78 + i * 9 + 6 * math.sin(t * 0.6 + i * 2), t + i * 1.7, (0.9, 0.65, 0.75, 0.55)[i], (255, 252, 246))
    surf.set_clip(old)
    blit(surf, room, (0, 0))
    surf.blit(cached("kitchen", _make_kitchen), (0, 346))


# ------------------------------------------------------------------- counter
def _make_counter():
    y0, top = data.COUNTER_Y, 262
    cv = Canvas(W, 100, 0, top, s=2)
    cv.grad(0, y0 + 34, W, 12, (10, 14, 24, 110), (10, 14, 24, 0))
    cv.rect(0, y0, W, 26, WOOD)
    rnd = random.Random(2)
    for i in range(46):
        x, y = rnd.uniform(-60, W), y0 + rnd.uniform(4, 24)
        ln = rnd.uniform(50, 190)
        cv.line([(x, y), (x + ln, y + rnd.uniform(-0.5, 0.5))], mix(WOOD, rnd.choice([WOOD_L, WOOD_D]), 0.35), 1)
    cv.rect(0, y0, W, 2.5, WOOD_L)
    cv.rect(0, y0 + 25, W, 11, WOOD_D)
    cv.rect(0, y0 + 25, W, 2, (232, 184, 130))
    cv.rect(0, y0 + 33, W, 3, dark(WOOD_D, 0.3))

    def sh(x, w):
        cv.ell(x, 330, w, 4.5, (70, 34, 24, 90))
    # tip jar and a stack of paper menus
    sh(286, 20)
    cv.rect(270, 294, 32, 36, (206, 230, 232, 190), 7)
    for x, y in ((279, 324), (287, 325), (294, 323), (283, 318), (291, 317), (286, 312)):
        cv.circ(x, y, 4, (228, 186, 86))
        cv.circ(x, y, 2.4, (246, 214, 130))
    cv.rect(268, 291, 36, 5, STEEL_L, 2)
    cv.rect(274, 300, 24, 9, CREAM, 2)
    cv.text("TIPS", 11, 286, 305, INK)
    sh(340, 22)
    for i in range(4):
        cv.rect(320 + i % 2, 326 - i * 2, 40, 4, (CREAM, CREAM_D)[i % 2], 1)
    # cash register, seen from the operator's side
    sh(622, 46)
    cv.rect(584, 304, 76, 26, (92, 112, 122), 5)
    cv.poly([(590, 306), (596, 282), (648, 282), (654, 306)], (122, 144, 152))
    cv.rect(603, 268, 38, 17, (70, 88, 98), 3)
    cv.rect(606, 271, 32, 10, (168, 226, 190), 2)
    cv.line([(622, 271.5), (622, 272)], (168, 226, 190), 1)
    for r in range(3):
        for c in range(5):
            cv.rect(599 + c * 9.6 - r * 0.9, 287 + r * 6, 7.6 + r * 0.4, 4, (RED if c == 4 else CREAM), 1)
    cv.rect(590, 312, 64, 12, (74, 92, 102), 2)
    cv.rect(614, 316, 16, 3, STEEL_L, 1.5)
    # sauces in a caddy
    sh(937, 34)
    for x, c in ((915, RED), (930, (244, 190, 70)), (945, (122, 70, 56)), (959, (250, 246, 232))):
        cv.rect(x - 5.5, 298, 11, 26, c, 4)
        cv.rect(x - 4, 300, 2.5, 18, light(c, 0.45), 1)
        cv.poly([(x - 3.5, 299), (x + 3.5, 299), (x, 287)], light(c, 0.25))
    cv.rect(906, 314, 62, 16, STEEL_D, 3)
    cv.rect(906, 314, 62, 3, STEEL_L, 1.5)
    # service bell and a jar of flowers
    sh(1206, 17)
    cv.rect(1190, 325, 32, 5, INK, 2)
    cv.poly([(1193, 325), (1196, 314), (1206, 309), (1216, 314), (1219, 325)], (228, 180, 76), False)
    cv.ell(1206, 318, 11, 8, (238, 194, 92))
    cv.ell(1202, 315, 4, 3, (255, 234, 170))
    cv.circ(1206, 308, 2.6, (200, 148, 60))
    sh(1250, 14)
    for x, y, c in ((1241, 288, (244, 196, 80)), (1250, 281, (250, 214, 100)), (1259, 289, (240, 184, 66))):
        cv.line([(1250, 314), (x, y)], (96, 146, 96), 1.6)
        for a in range(6):
            cv.circ(x + 4.2 * math.cos(a * TAU / 6), y + 4.2 * math.sin(a * TAU / 6), 2.9, c)
        cv.circ(x, y, 2.6, (176, 110, 60))
    cv.rect(1240, 306, 20, 24, (150, 200, 206, 210), 4)
    cv.rect(1243, 309, 3, 15, (236, 248, 248, 200), 1.5)
    return cv.done()


def draw_counter(surf):
    blit(surf, cached("counter", _make_counter), (0, 262))


# ----------------------------------------------------------------- customers
SKINS = [(255, 220, 188), (246, 200, 160), (226, 172, 128), (196, 138, 96), (152, 102, 70), (112, 74, 54)]
HAIRS = [(58, 42, 42), (96, 62, 44), (150, 96, 54), (222, 178, 96), (190, 90, 52), (40, 36, 46)]
TOPS = [(224, 96, 80), (64, 132, 170), (240, 180, 76), (96, 158, 120), (150, 112, 170), (240, 150, 130), (70, 88, 128), (246, 238, 220)]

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
             phase=r.random() * 6)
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


def _make_customer(look, expr, blink):
    p = _person(look)
    cv = Canvas(132, 200, 0, 0)
    X = 66
    kid = p["kid"]
    hy, sh, hw = (96, 130, 27) if kid else (62, 100, 37)
    if not kid and look % 3 == 1:
        hy, sh = hy + 7, sh + 7
    skin = p["skin"]
    if expr in ("angry", "rage"):
        skin = mix(skin, (232, 84, 66), 0.2 if expr == "angry" else 0.38)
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
    def torso(c, col=(255, 255, 255)):
        c.rect(X - hw, sh, hw * 2, 120, col, tl=22, tr=22, bl=0, br=0)
        c.poly([(X - 13, sh - 5), (X + 13, sh - 5), (X + hw - 6, sh + 8), (X - hw + 6, sh + 8)], col)

    def paint(c):
        c.rect(0, 0, 132, 200, top)
        if outfit == "stripes":
            for k in range(0, 9):
                c.rect(0, sh + 6 + k * 13, 132, 6, light(p["top2"], 0.1))
        elif outfit == "hawaiian":
            r = random.Random(look)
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
        c.rect(X + hw - 9, sh, 20, 120, (40, 20, 60, 34))
    cv.masked(torso, paint)
    # neck and collar
    cv.rect(X - 9, hy + 16, 18, sh - hy - 8, skin_d, 7)
    if outfit in ("plain", "stripes"):
        cv.arc(X, sh - 5, 13, 9, 0, 180, top_d, 3)
    elif outfit in ("hawaiian", "flannel", "hivis"):
        for d in (-1, 1):
            cv.poly([(X + d * 8, sh - 9), (X + d * 19, sh - 3), (X + d * 12, sh + 11), (X, sh + 4)], light(top, 0.14))
    elif outfit == "hoodie":
        cv.poly([(X - 22, sh - 4), (X - 10, sh + 11), (X + 10, sh + 11), (X + 22, sh - 4), (X + 12, sh + 2), (X - 12, sh + 2)], top_d, True)
        for d in (-1, 1):
            cv.line([(X + d * 7, sh + 9), (X + d * 8, sh + 28)], CREAM, 1.8)
    elif outfit in ("wetsuit", "raincoat"):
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
    bare = outfit in ("dress", "hawaiian", "plain", "stripes", "hivis")
    sleeve = skin if outfit == "dress" else (p["hatc"] if outfit == "wetsuit" else top)
    sw = 13 if kid else 17

    def arm(pts):
        s, e, h = pts
        cv.line([s, e, h], dark(skin if bare else sleeve, 0.24), sw - 1.6)
        cv.line([s, e, h], skin if bare else sleeve, sw - 4)
        if bare and outfit != "dress":
            m = (s[0] + (e[0] - s[0]) * 0.62, s[1] + (e[1] - s[1]) * 0.62)
            cv.line([s, m], dark(sleeve, 0.2), sw + 1.5)
            cv.line([s, m], sleeve, sw - 0.8)
        cv.circ(*h, sw * 0.5, skin_d)
        cv.circ(h[0], h[1] - 0.6, sw * 0.5 - 1, skin)
    ax = hw - 5
    if expr == "joy":
        for d in (-1, 1):
            arm(((X + d * ax, sh + 13), (X + d * (hw + 13), sh - 3), (X + d * (hw + 12), sh - 32)))
    elif expr in ("impatient", "angry", "rage"):
        y = sh + (40 if kid else 50)
        arm(((X - ax, sh + 13), (X - hw - 4, y), (X + 13, y - 1)))
        arm(((X + ax, sh + 13), (X + hw + 4, y + 2), (X - 11, y - 8)))
    else:
        for d in (-1, 1):
            arm(((X + d * ax, sh + 13), (X + d * (hw + 6), min(168, sh + 48)), (X + d * 19, 183)))

    # ---- head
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
    _face(cv, X, hy + 3, expr, blink, skin, hc, p)
    if "moustache" in ex:
        for d in (-1, 1):
            cv.poly([(X, hy + 11), (X + d * 7, hy + 10), (X + d * 14, hy + 16), (X + d * 6, hy + 16.5), (X, hy + 14.5)], hc, True)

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
        t2 = Canvas(132, 200)
        t2.ell(X, hy + 1, 31, 35, c)
        t2.arc(X + 2, hy + 2, 27, 31, 190, 265, light(c, 0.2), 2.5)
        pygame.draw.ellipse(t2.surf, (0, 0, 0, 0), [int(v * 3) for v in (X - 21, hy - 17, 42, 46)])
        cv.surf.blit(t2.surf, (0, 0))
        cv.poly([(X - 27, hy + 20), (X + 27, hy + 20), (X + 31, sh + 6), (X + 6, sh + 20), (X - 31, sh + 6)], c, True)
        cv.line([(X - 22, hy + 30), (X, sh + 2), (X + 24, sh)], dark(c, 0.14), 2, True)
        cv.masked(lambda k: k.ell(X, hy + 5, 20.5, 24, (255, 255, 255)), lambda k: k.ell(X - 1, hy + 2, rx, ry, skin))
        _face(cv, X, hy + 3, expr, blink, skin, hc, p)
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
    if "glasses" in ex:
        for d in (-1, 1):
            cv.circ(X + d * 10.5, hy + 3, 8.6, (255, 255, 255, 60))
            cv.circ(X + d * 10.5, hy + 3, 8.8, (92, 66, 66), 1.8)
            cv.line([(X + d * 19, hy + 2), (X + d * 26, hy)], (92, 66, 66), 1.8)
        cv.line([(X - 2, hy + 2), (X + 2, hy + 2)], (92, 66, 66), 1.8)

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
    elif hat == "flat":
        cv.poly([(X - 30, hy - 12), (X - 27, hy - 28), (X, hy - 34), (X + 27, hy - 28), (X + 30, hy - 12), (X, hy - 16)], (122, 112, 110), True)
        cv.poly([(X - 25, hy - 13), (X, hy - 18), (X + 25, hy - 13), (X + 22, hy - 8), (X, hy - 11), (X - 22, hy - 8)], (90, 82, 84), True)
    if "sunnies" in ex:
        for d in (-1, 1):
            cv.rect(X + d * 10 - 8, hy - 21, 16, 10, INK, 4)
            cv.line([(X + d * 10 - 4, hy - 14), (X + d * 10, hy - 18)], (120, 150, 170), 1.6)
        cv.line([(X - 4, hy - 18), (X + 4, hy - 18)], INK, 2)
    return cv.done()


def _face(cv, X, y, expr, blink, skin, hc, p):
    ey, mouth = y + 1, y + 16
    browc = mix(dark(hc, 0.2), skin, 0.12) if p["hairc"][0] < 200 else mix(p["hairc"], (120, 90, 80), 0.45)
    lip = (150, 58, 58) if sum(p["skin"]) > 440 else (84, 26, 40)
    cheek = mix(skin, (240, 96, 90), 0.42 if expr in ("joy", "happy") else 0.24)
    for d in (-1, 1):
        cv.ell(X + d * 16, y + 10, 5, 3.2, cheek)
        ex = X + d * 10.5
        if expr == "joy":
            cv.arc(ex, ey + 2, 5, 5, 200, 340, INK, 2.6)
        elif blink:
            cv.arc(ex, ey - 1, 4.6, 3, 20, 160, INK, 2.2)
        else:
            squash = {"impatient": 3.6, "angry": 4, "rage": 4}.get(expr, 5.2)
            cv.ell(ex, ey, 5.8, squash + 1.3, (255, 252, 246))
            cv.ell(ex, ey + 0.2, 3.8, squash, INK)
            cv.circ(ex - 1.2, ey - squash * 0.4, 1.4, (255, 255, 255))
            if p["kind"] in ("local", "girl", "grandma") and expr in ("happy", "neutral"):
                cv.line([(ex + d * 3, ey - 3), (ex + d * 6, ey - 5)], INK, 1.5)
        inner, outer = {"joy": (-10, -11), "happy": (-9, -9), "neutral": (-8, -8), "impatient": (-6, -8),
                        "angry": (-4.5, -9.5), "rage": (-3.5, -10.5)}[expr]
        cv.line([(ex - d * 5, ey + inner), (ex + d * 0.5, ey + (inner + outer) / 2 - (1.8 if expr in ("joy", "happy") else 0.3)), (ex + d * 5.5, ey + outer)],
                browc, 2.5, True)
    cv.arc(X, y + 6, 3, 2.6, 20, 160, mix(skin, (150, 60, 50), 0.38), 1.8)
    if expr == "joy":
        cv.poly([(X - 10, mouth - 3), (X + 10, mouth - 3), (X + 7, mouth + 5), (X, mouth + 8), (X - 7, mouth + 5)], lip, False)
        cv.rect(X - 8.5, mouth - 3, 17, 3.2, (255, 252, 246), 1)
        cv.ell(X, mouth + 5, 4, 2, (236, 120, 110))
    elif expr == "happy":
        cv.arc(X, mouth - 4, 8.5, 6.5, 15, 165, lip, 2.5)
    elif expr == "neutral":
        cv.line([(X - 5, mouth), (X + 5, mouth)], lip, 2.4)
    elif expr == "impatient":
        cv.line([(X - 6, mouth + 2), (X - 1, mouth - 0.5), (X + 7, mouth - 0.5)], lip, 2.5, True)
    elif expr == "angry":
        cv.arc(X, mouth + 6, 7.5, 6, 200, 340, lip, 2.7)
    else:
        cv.rect(X - 9, mouth - 3, 18, 8.5, lip, 4)
        cv.rect(X - 7.5, mouth - 1.7, 15, 5.6, (255, 252, 246), 2)
        for k in (-3.5, 0, 3.5):
            cv.line([(X + k, mouth - 1.7), (X + k, mouth + 3.6)], (214, 190, 186), 0.8)


_people = OrderedDict()


def _customer_sprite(look, expr, blink):
    key = (look, expr, blink)
    s = _people.get(key)
    if s is None:
        s = _people[key] = _make_customer(*key)
        while len(_people) > 48:
            _people.popitem(last=False)
    else:
        _people.move_to_end(key)
    return s


def _heart(c):
    def make():
        cv = Canvas(18, 17)
        cv.circ(5.5, 6, 4.4, c)
        cv.circ(12.5, 6, 4.4, c)
        cv.poly([(1.6, 8), (9, 16), (16.4, 8), (9, 5)], c)
        cv.circ(5, 5, 1.4, light(c, 0.6))
        return cv.done()
    return cached(("heart", c), make)


def draw_customer(surf, look, cx, bottom, mood, state, t):
    look = int(look) % 100000
    expr = _expr(mood, state)
    ph = (look * 0.618) % 1 * 6
    blink = expr != "joy" and (t + ph) % 3.7 < 0.13
    dx = 0
    if expr == "joy":
        dy = -abs(math.sin(t * 6 + ph)) * 7
    elif expr == "rage":
        dy, dx = 0, math.sin(t * 38) * 1.6
    elif expr == "angry":
        dy = 1 - abs(math.sin(t * 5 + ph)) * 2.4
    elif expr == "impatient":
        dy = 1 - abs(math.sin(t * 3.2 + ph)) * 2.2
    else:
        dy = 1 + math.sin(t * 1.8 + ph) * 1.5
    x, y = round(cx - 66 + dx), round(bottom - 190 + dy)
    blit(surf, _customer_sprite(look, expr, blink), (x, y))
    head = y + (92 if _is_kid(look) else 62)
    if expr == "joy":
        for i in range(3):
            k = (t * 0.7 + i / 3) % 1
            if k < 0.85:
                blit(surf, _heart((236, 92, 98)), (cx - 9 + (-34, 30, -6)[i] + math.sin(k * 7 + i) * 4, head - (20, 20, 44)[i] - k * 36))
    elif expr == "rage":
        for d in (-1, 1):
            for i in range(2):
                k = (t * 1.2 + i / 2) % 1
                r = 4 + int(k * 6)
                blit(surf, _puff(r, 230 * (1 - k), (255, 255, 255)), (cx + d * (31 + k * 15) - r, head - 4 - k * 14 - r))
    elif expr == "impatient" and look % 2:
        blit(surf, cached("sweat", _make_sweat), (cx + 24, head - 14 + (t * 6 + ph) % 8))


def _is_kid(look):
    return PEOPLE[look % len(PEOPLE)][0] in ("kid", "girl")


def _make_sweat():
    cv = Canvas(9, 13)
    cv.poly([(4.5, 0.5), (8, 8), (4.5, 12), (1, 8)], (124, 196, 232), True)
    cv.circ(3.4, 8, 1.3, (236, 250, 255))
    return cv.done()


# ------------------------------------------------------------------ stations
_NAMES = {"fryer": "FRYER", "grill": "GRILL", "oven": "OVEN", "pot": "PASTA POTS"}
_LAMP = {"fryer": (244, 190, 74), "grill": (238, 100, 72), "oven": (250, 150, 74), "pot": (110, 186, 214)}


def _make_station(name, unlocked):
    X, Y, w, h = data.STATION_RECTS[name]
    cv = Canvas(w + 8, h + 10, X - 4, Y - 4)
    cv.shadow(X + 1, Y + 5, w - 2, h - 3, 110, 3, 9)
    cv.rect(X, Y, w, h, (142, 156, 162), 9)
    cv.rect(X, Y, w, h - 3, STEEL, 9)
    cv.rect(X + 1.5, Y + 1.5, w - 3, 20, STEEL_L, 8)
    cv.rect(X + 1.5, Y + 12, w - 3, h - 18, STEEL)
    # name plate and dials
    acc = _LAMP[name]
    tw = _font(17 * 3).size(_NAMES[name])[0] / 3
    cv.rect(X + 8, Y + 5, tw + 28, 20, (52, 70, 80), 10)
    cv.circ(X + 18, Y + 15, 4, acc)
    cv.circ(X + 17, Y + 14, 1.5, light(acc, 0.7))
    cv.text(_NAMES[name], 17, X + 26 + tw / 2, Y + 15.5, CREAM)
    for i in range(3 if w > 200 else 1):
        kx = X + w - 18 - i * 22
        cv.circ(kx, Y + 15.5, 8, STEEL_D)
        cv.circ(kx, Y + 14.5, 7, (70, 86, 96))
        a = -0.9 + i * 0.7
        cv.line([(kx, Y + 14.5), (kx + 5 * math.sin(a), Y + 14.5 - 5 * math.cos(a))], CREAM, 1.8)
    for i in range(data.MAX_SLOTS[name]):
        x, y, sw, shh = data.slot_rect(name, i)
        cv.rect(x - 1, y - 1, sw + 2, shh + 2, STEEL_D, 9)
        cv.rect(x - 1, y + 1, sw + 2, shh + 1, STEEL_L, 9)
        if i >= unlocked:
            _locked(cv, x, y, sw, shh)
        else:
            globals()["_slot_" + name](cv, x, y, sw, shh)
    return cv.done()


def _locked(cv, x, y, w, h):
    base = (150, 162, 168)
    def shape(c):
        c.rect(x, y, w, h, (255, 255, 255), 8)
    def paint(c):
        c.rect(x, y, w, h, base)
        for k in range(-int(h), int(w), 15):
            c.line([(x + k, y + h), (x + k + h, y)], (138, 150, 157), 6)
    cv.masked(shape, paint)
    _padlock(cv, x + w / 2, y + h / 2)


def _padlock(cv, cx, cy, k=1.0, c=(92, 106, 116)):
    cv.arc(cx, cy - 4 * k, 6.5 * k, 8 * k, 180, 360, c, 3.4 * k)
    cv.rect(cx - 10.5 * k, cy - 4 * k, 21 * k, 16 * k, c, 4 * k)
    cv.circ(cx, cy + 2.6 * k, 2.4 * k, (206, 214, 218))
    cv.rect(cx - 1.1 * k, cy + 3 * k, 2.2 * k, 5 * k, (206, 214, 218), 1)


def _slot_fryer(cv, x, y, w, h):
    cv.rect(x, y, w, h, (98, 104, 108), 8)
    cv.rect(x + 4, y + 4, w - 8, h - 8, (188, 128, 44), 6)
    cv.rect(x + 4, y + 9, w - 8, h - 13, (226, 164, 60), 6)
    cv.poly([(x + 12, y + 24), (x + 34, y + 16), (x + w - 14, y + 26), (x + w - 12, y + h - 28), (x + 40, y + h - 14), (x + 14, y + h - 30)], (238, 182, 80), True)
    _basket(cv, x, y, w, h, (142, 118, 78), 1.2)


def _basket(cv, x, y, w, h, c, t):
    for i in range(1, 7):
        gx = x + 8 + (w - 16) * i / 7
        cv.line([(gx, y + 10), (gx, y + h - 10)], c, t)
    for i in range(1, 8):
        gy = y + 10 + (h - 20) * i / 8
        cv.line([(x + 8, gy), (x + w - 8, gy)], c, t)


def _slot_grill(cv, x, y, w, h):
    cv.rect(x, y, w, h, (44, 44, 52), 8)
    cv.rect(x + 4, y + 4, w - 8, h - 8, (62, 44, 46), 6)
    for i in range(6):
        gy = y + 11 + i * (h - 22) / 5
        cv.rect(x + 4, gy + 1.5, w - 8, 5, (32, 30, 36), 2)
        cv.rect(x + 4, gy - 2, w - 8, 5, (92, 94, 104), 2.5)
        cv.rect(x + 6, gy - 1.6, w - 12, 1.4, (136, 140, 150), 0.7)


def _slot_oven(cv, x, y, w, h):
    cv.rect(x, y, w, h, (58, 62, 70), 8)
    cv.rect(x + 5, y + 5, w - 10, h - 10, (66, 38, 38), 7)
    cv.rect(x + 9, y + 9, w - 18, h - 24, (96, 50, 40), 6)
    cv.poly([(x + 9, y + h - 15), (x + w - 9, y + h - 15), (x + w - 5, y + h - 7), (x + 5, y + h - 7)], (52, 32, 34))
    cv.line([(x + 14, y + 9.5), (x + w - 14, y + 9.5)], (232, 116, 66), 2.2)
    cv.rect(x + 6, y + h - 22, w - 12, 3, (156, 150, 150), 1.5)
    for i in range(7):
        gx = x + 11 + i * (w - 22) / 6
        cv.line([(gx, y + h - 20), (gx + (gx - x - w / 2) * 0.08, y + h - 13)], (126, 120, 124), 1.4)


def _slot_pot(cv, x, y, w, h):
    cx, cy = x + w / 2, y + h / 2
    cv.rect(x, y, w, h, (52, 60, 68), 8)
    cv.circ(cx, cy, 38.5, (74, 84, 92), 2)
    for a in range(4):
        q = a * TAU / 4 + TAU / 8
        cv.line([(cx + 30 * math.cos(q), cy + 30 * math.sin(q)), (cx + 44 * math.cos(q), cy + 44 * math.sin(q))], (30, 34, 40), 5)
    for d in (-1, 1):
        cv.rect(cx - 10, cy + d * 41 - 6, 20, 12, (48, 52, 60), 5)
    cv.circ(cx, cy + 2, 37, (30, 36, 44, 120))
    cv.circ(cx, cy, 36.5, STEEL_D)
    cv.circ(cx, cy - 0.7, 35, STEEL_L)
    cv.circ(cx, cy, 31.5, (92, 134, 150))
    cv.circ(cx, cy + 1.6, 30, (142, 194, 206))
    cv.arc(cx, cy, 24, 24, 200, 265, (200, 230, 236), 2.6)


def _active(s):
    return getattr(s, "item", None) is not None


def _prog(s):
    p = getattr(s, "progress", None)
    if p is None:
        ct = getattr(s, "cook_time", 0) or 0
        p = getattr(s, "elapsed", 0) / ct if ct else 0
    return p


def draw_station(surf, name, slots, t, unlocked_n):
    X, Y, w, h = data.STATION_RECTS[name]
    blit(surf, cached(("station", name, unlocked_n), lambda: _make_station(name, unlocked_n)), (X - 4, Y - 4))
    for i, s in enumerate(slots):
        if not _active(s) or i >= unlocked_n:
            continue
        x, y, sw, shh = data.slot_rect(name, i)
        cx, cy = x + sw / 2, y + shh / 2
        old = surf.get_clip()
        surf.set_clip(pygame.Rect(x + 4, y + 4, sw - 8, shh - 8).clip(old))
        beat = 0.5 + 0.5 * math.sin(t * 5 + i * 2)
        if name == "grill":
            surf.blit(_glow(56, (150, 48, 16) if beat > 0.5 else (136, 42, 14)), (cx - 56, cy - 56), special_flags=ADD)
        elif name == "oven":
            surf.blit(_glow(64, (140, 66, 22) if beat > 0.5 else (128, 60, 20)), (cx - 64, cy - 76), special_flags=ADD)
        elif name == "fryer":
            _bubbles(surf, x + 10, y + 12, sw - 20, shh - 24, t, 13, (252, 214, 126), i)
        surf.set_clip(old)
        if name == "pot":
            _ring_bubbles(surf, cx, cy, 27, t, i)


def _bubble(r, c):
    def make():
        cv = Canvas(r * 2 + 2, r * 2 + 2)
        cv.circ(r + 1, r + 1, r, c, max(0.9, r * 0.32))
        cv.circ(r + 1 - r * 0.3, r + 1 - r * 0.3, max(0.6, r * 0.25), (255, 255, 250))
        return cv.done()
    return cached(("bub", r, c), make)


def _bubbles(surf, x, y, w, h, t, n, c, seed):
    for k in range(n):
        ph = t * (0.9 + (k % 4) * 0.17) + k * 0.37 + seed * 0.21
        cyc, f = int(ph), ph % 1
        rx = (math.sin((k * 12.99 + cyc * 78.2 + seed * 3.1)) * 43758.5) % 1
        ry = (math.sin((k * 39.3 + cyc * 11.1 + seed * 7.7)) * 24634.6) % 1
        r = 1 + int(4 * f)
        blit(surf, _bubble(r, c), (x + rx * w - r, y + ry * h - r))


def _ring_bubbles(surf, cx, cy, rad, t, seed):
    for k in range(12):
        ph = t * (1.1 + (k % 3) * 0.2) + k * 0.41
        cyc, f = int(ph), ph % 1
        a = (k * 2.4 + cyc * 1.7 + seed) % TAU
        q = rad * (0.72 + 0.28 * ((k * 0.37 + cyc * 0.61) % 1))
        r = 1 + int(3.5 * f)
        blit(surf, _bubble(r, (228, 246, 250)), (cx + q * math.cos(a) - r, cy + q * math.sin(a) - r))


def _make_fg_fryer():
    _, _, w, h = data.slot_rect("fryer", 0)
    cv = Canvas(w, h)
    cv.masked(lambda c: c.rect(5, 6, w - 10, h - 12, (255, 255, 255), 6),
              lambda c: _basket(c, 0, 0, w, h, (240, 240, 232, 74), 1.2))
    cv.frame(5, 6, w - 10, h - 12, (122, 132, 138), 3, 7)
    cv.frame(5, 5.4, w - 10, h - 12, (222, 230, 232), 1.8, 7)
    cv.rect(w / 2 - 7, h - 11, 14, 11, (60, 70, 78), 4)
    cv.rect(w / 2 - 4, h - 9, 8, 2, (120, 132, 140), 1)
    return cv.done()


def _make_fg_oven(on):
    _, _, w, h = data.slot_rect("oven", 0)
    cv = Canvas(w, h)
    cv.rect(5, 5, w - 10, h - 10, (255, 170, 90, 26) if on else (180, 210, 226, 22), 7)
    cv.masked(lambda c: c.rect(5, 5, w - 10, h - 10, (255, 255, 255), 7), lambda c: (
        c.poly([(w * 0.55, 0), (w * 0.78, 0), (w * 0.32, h), (w * 0.09, h)], (255, 255, 255, 30)),
        c.poly([(w * 0.86, 0), (w * 0.93, 0), (w * 0.47, h), (w * 0.4, h)], (255, 255, 255, 30))))
    cv.frame(3, 3, w - 6, h - 6, (126, 138, 146), 2.6, 8)
    cv.rect(16, h - 8, w - 32, 5, (70, 80, 90), 2.5)
    cv.rect(16, h - 8.6, w - 32, 4, STEEL_L, 2)
    return cv.done()


def draw_station_fg(surf, name, slots, t):
    for i, s in enumerate(slots):
        x, y, sw, shh = data.slot_rect(name, i)
        cx, cy = x + sw / 2, y + shh / 2
        on = _active(s)
        p = _prog(s) if on else 0
        if name == "fryer":
            if on:
                _bubbles(surf, x + 14, y + 16, sw - 28, shh - 34, t + 5, 7, (255, 232, 170), i + 3)
            blit(surf, cached("fg_fryer", _make_fg_fryer), (x, y))
        elif name == "oven":
            blit(surf, cached(("fg_oven", on), lambda on=on: _make_fg_oven(on)), (x, y))
        if not on:
            continue
        if p >= data.BURN_FACTOR:
            _puffs(surf, cx, cy - 4, t, (48, 44, 52), 6, 74, 175, 17, 11, i * 0.31, 0.5)
        elif p >= 1 + (data.BURN_FACTOR - 1) * 0.5:     # about to burn
            _puffs(surf, cx, cy - 8, t, (120, 116, 122), 5, 62, 140, 13, 9, i * 0.31, 0.6)
        else:
            _puffs(surf, cx, cy - 10, t, (255, 255, 255), 3 if name != "pot" else 5, 50, 84 if name != "pot" else 110, 12, 8, i * 0.31)


# --------------------------------------------------------- boards, bins, trash
def _make_board(hl):
    w, h = data.BOARD_RECTS[0][2:]
    cv = Canvas(w + 12, h + 12, -6, -6)
    cv.shadow(2, 5, w - 4, h - 4, 110, 3, 12)
    if hl:
        cv.rect(-4, -4, w + 8, h + 8, (255, 208, 92, 90), 17)
        cv.rect(-2, -2, w + 4, h + 4, (255, 214, 104), 15)
    cv.rect(1, 3, w - 2, h - 4, WOOD_D, 12)
    base = (222, 174, 118)

    def paint(c):
        c.rect(0, 0, w, h, base)
        rnd = random.Random(5)
        for k in range(5):
            c.rect(0, k * 18, w, 17, mix(base, (rnd.choice([WOOD, (240, 200, 148)])), 0.28))
            for _ in range(6):
                x, y = rnd.uniform(0, w), k * 18 + rnd.uniform(3, 14)
                c.line([(x, y), (x + rnd.uniform(20, 70), y + rnd.uniform(-1, 1))], (198, 146, 92), 0.9)
    cv.masked(lambda c: c.rect(1, 1, w - 2, h - 6, (255, 255, 255), 12), paint)
    cv.frame(8, 7, w - 16, h - 18, (196, 144, 90), 1.6, 8)
    cv.rect(w - 22, h / 2 - 15, 8, 26, (120, 78, 48), 4)
    cv.rect(w - 21, h / 2 - 13, 7, 24, (66, 78, 84), 3.5)
    return cv.done()


def draw_board(surf, i, highlight=False):
    x, y, _, _ = data.BOARD_RECTS[i]
    hl = bool(highlight)
    blit(surf, cached(("board", hl), lambda: _make_board(hl)), (x - 6, y - 6))


def _make_trash(hover):
    X, Y, w, h = 0, 0, *data.TRASH_RECT[2:]
    cv = Canvas(w, h)
    cx = w / 2
    cv.ell(cx, h - 7, 35, 6, (10, 14, 24, 120))
    c = (96, 142, 122)
    cv.poly([(14, 52), (w - 14, 52), (w - 20, h - 8), (20, h - 8)], c)
    cv.rect(20, h - 14, w - 40, 7, dark(c, 0.2), 3)
    cv.poly([(w - 26, 52), (w - 14, 52), (w - 20, h - 9), (w - 29, h - 9)], dark(c, 0.16))
    for d in (-14, 0, 14):
        cv.line([(cx + d, 112), (cx + d * 0.88, h - 20)], dark(c, 0.16), 2.6)
    # friendly bin label: recycling-style arrow into a tray
    cv.circ(cx, 84, 16, light(c, 0.65))
    cv.line([(cx - 6, 78), (cx + 6, 90)], dark(c, 0.3), 3.4)
    cv.line([(cx + 6, 78), (cx - 6, 90)], dark(c, 0.3), 3.4)
    cv.rect(11, 47, w - 22, 9, dark(c, 0.25), 4)
    if hover:
        cv.ell(cx, 48, 29, 4.5, (32, 44, 48))
        lid = [(12, 30), (68, 10), (71, 18), (15, 38)]
        cv.poly(lid, light(c, 0.2))
        cv.line([(12, 34), (71, 13)], light(c, 0.2), 8)
        cv.line([(34, 20), (47, 15)], dark(c, 0.3), 5)
    else:
        cv.rect(9, 40, w - 18, 9, light(c, 0.2), 4)
        cv.rect(16, 35, w - 32, 8, light(c, 0.2), 4)
        cv.rect(cx - 10, 30, 20, 7, dark(c, 0.3), 3)
    return cv.done()


def draw_trash(surf, hover=False):
    hv = bool(hover)
    blit(surf, cached(("trash", hv), lambda: _make_trash(hv)), data.TRASH_RECT[:2])


def _make_bin(w, h, hover, locked):
    cv = Canvas(w + 6, h + 6, -3, -3)
    if hover and not locked:
        cv.rect(-2.5, -2.5, w + 5, h + 5, (255, 212, 100), 11)
    if locked:
        cv.rect(0, 0, w, h, (56, 74, 84), 8)
        cv.rect(1.5, 1.5, w - 3, h - 4, (66, 86, 96), 7)
        _padlock(cv, w / 2, h / 2 - 2, 0.8, (104, 124, 134))
        return cv.done()
    cv.rect(0, 1, w, h, (112, 126, 134), 8)
    cv.rect(0, 0, w, h - 2, STEEL_L if hover else STEEL, 8)
    cv.rect(4, 4, w - 8, h - 10, (188, 180, 164), 6)
    cv.rect(4, 6, w - 8, h - 12, (255, 248, 230) if hover else (244, 234, 212), 6)
    return cv.done()


def draw_bin(surf, rect, hover=False, locked=False):
    x, y, w, h = (int(v) for v in rect)
    hv, lk = bool(hover), bool(locked)
    blit(surf, cached(("bin", w, h, hv, lk), lambda: _make_bin(w, h, hv, lk)), (x - 3, y - 3))


# ------------------------------------------------------------ title exterior
ROAD_Y = 640


def _make_title_sky():
    cv = Canvas(W, 330, s=1, bg=(255, 255, 255))
    cv.grad(0, 0, W, 330, (84, 164, 214, 255), (255, 226, 178, 255))
    s = cv.surf
    s.blit(_glow(300, (120, 90, 50)), (930 - 300, 190 - 300), special_flags=ADD)
    return _conv(s, False)


def _make_title_front():
    cv = Canvas(W, H, s=2)
    rnd = random.Random(11)
    # Otway hills over the rooftops
    cv.poly(smooth([(-10, 176), (110, 132), (250, 110), (400, 128), (560, 104), (720, 122), (880, 98), (1040, 124), (1180, 142), (1290, 128)], False)
            + [(1290, 340), (-10, 340)], (142, 180, 172))
    cv.poly(smooth([(-10, 206), (90, 172), (220, 190), (380, 168), (560, 186), (760, 170), (930, 184), (1090, 166), (1290, 196)], False)
            + [(1290, 340), (-10, 340)], (92, 148, 118))
    for _ in range(170):
        x = rnd.uniform(0, W)
        cv.ell(x, rnd.uniform(196, 250), rnd.uniform(6, 14), rnd.uniform(4, 7), mix((92, 148, 118), (56, 110, 92), rnd.random() * 0.6))
    _pine(cv, 92, 330, 262)
    _pine(cv, 1206, 330, 240)
    # footpath and road
    cv.rect(0, 562, W, 80, (232, 220, 198))
    for x in range(-60, W + 80, 92):
        cv.line([(640 + (x - 640) * 0.94, 566), (x, 634)], (212, 198, 174), 1.6)
    cv.line([(0, 598), (W, 598)], (212, 198, 174), 1.6)
    cv.rect(0, 632, W, 10, (206, 200, 190))
    cv.rect(0, 640, W, 4, (150, 146, 146))
    cv.rect(0, 643, W, 80, (98, 104, 116))
    cv.rect(0, 643, W, 5, (82, 88, 100))
    for x in range(20, W, 110):
        cv.rect(x, 680, 58, 4, (240, 232, 210), 1)
    _side_shop(cv, -20, 176, (242, 176, 158), (240, 236, 224), BLUE, "SURF")
    _side_shop(cv, 1104, 196, (164, 204, 206), (246, 236, 214), (240, 158, 130), "GELATO")
    _shopfront(cv)
    cv.grad(0, 562, W, 14, (60, 40, 50, 90), (60, 40, 50, 0))
    for x in (222, 356, 924, 1058):
        _pavement_table(cv, x, 612)
    _parasol(cv, 289, 612, RED)
    _parasol(cv, 991, 612, BLUE)
    # planters either side of the door area
    for x in (166, 1114):
        cv.ell(x, 624, 26, 5, (70, 50, 60, 80))
        for k in range(9):
            a = -math.pi * (k + 0.5) / 9
            cv.circ(x + 17 * math.cos(a), 590 + 16 * math.sin(a), 9, mix((88, 146, 100), (120, 176, 110), (k % 3) / 2))
        for k in range(6):
            cv.circ(x - 17 + k * 7, 582 + (k % 3) * 5, 3, ((250, 214, 110), (248, 244, 232))[k % 2])
        cv.poly([(x - 23, 594), (x + 23, 594), (x + 18, 624), (x - 18, 624)], WOOD_D)
        cv.rect(x - 25, 591, 50, 7, WOOD, 2)
    # a resident silver gull
    for x, d in ((126, 1), (1168, -1)):
        _standing_gull(cv, x, 628, d)
    return cv.done()


def _side_shop(cv, x, w, wall, trim, aw, name):
    cv.rect(x, 262, w, 302, wall)
    cv.rect(x - 4, 252, w + 8, 14, trim, 3)
    cv.rect(x + 22, 280, w - 44, 32, dark(aw, 0.35), 6)
    lx = max(x + 22, 0)
    cv.text(name, 24, x + w / 2 + (6 if x < 0 else -2), 297, CREAM)
    cv.rect(x + 18, 366, w - 36, 140, trim, 4)
    cv.rect(x + 24, 372, w - 48, 128, (120, 170, 184), 2)
    cv.poly([(x + 60, 372), (x + 96, 372), (x + 50, 500), (x + 24, 500), (x + 24, 480)], (190, 220, 222, 110))
    if name == "SURF":
        for k, c in enumerate((RED, (246, 196, 86), CREAM)):
            cv.ell(x + 62 + k * 28, 444, 9.5, 54, c)
            cv.line([(x + 62 + k * 28, 396), (x + 62 + k * 28, 494)], dark(c, 0.2), 1.5)
    else:
        for k, c in enumerate(((246, 170, 170), (190, 222, 180), (250, 226, 170))):
            cx = x + 58 + k * 40
            cv.poly([(cx - 10, 446), (cx + 10, 446), (cx, 482)], (222, 170, 108))
            cv.circ(cx, 436, 13, c)
            cv.circ(cx - 4, 431, 4, light(c, 0.6))
    n = 8
    for k in range(n):
        q = w / n
        cv.poly([(x + k * q, 326), (x + (k + 1) * q, 326), (x + (k + 1) * q, 358), (x + k * q, 358)], aw if k % 2 else CREAM)
        cv.circ(x + (k + 0.5) * q, 357, q / 2, aw if k % 2 else CREAM)
    cv.rect(x, 320, w, 8, dark(aw, 0.15), 3)
    cv.rect(x, 520, w, 44, dark(wall, 0.12))


def _shopfront(cv):
    x0, x1 = 156, 1124
    ww = x1 - x0
    wall = (252, 242, 220)
    cv.shadow(x0, 150, ww, 412, 70, 10, 4)
    cv.rect(x0, 128, ww, 436, wall)
    cv.rect(x0, 222, ww, 90, (238, 224, 196))
    # parapet with cornice
    cv.poly([(400, 130), (430, 78), (850, 78), (880, 130)], wall)
    cv.rect(424, 70, 432, 13, BLUE, 3)
    cv.rect(x0 - 8, 122, 262, 14, BLUE, 3)
    cv.rect(x1 - 254, 122, 262, 14, BLUE, 3)
    cv.poly([(392, 136), (424, 74), (436, 80), (408, 136)], BLUE)
    cv.poly([(888, 136), (856, 74), (844, 80), (872, 136)], BLUE)
    # main sign
    cv.shadow(392, 102, 496, 132, 90, 6, 16)
    cv.rect(388, 96, 504, 134, CREAM_D, 18)
    cv.rect(392, 99, 496, 127, NAVY, 15)
    cv.frame(399, 106, 482, 113, (244, 206, 122), 2, 10)
    for dx, c in ((4, (18, 46, 72)), (3, (18, 46, 72)), (2, (18, 46, 72)), (0, (255, 240, 206))):
        cv.text("GEORGE'S", 104, 640 + dx, 155 + dx, c)
    cv.text("RESTAURANT  -  APOLLO BAY", 24, 640, 203, (250, 206, 122))
    # smaller painted panels
    for cx, a, b in ((272, "FISH & CHIPS", "PIZZA"), (1008, "SOUVLAKI", "BURGERS")):
        cv.rect(cx - 88, 152, 176, 66, (246, 230, 198), 8)
        cv.frame(cx - 84, 156, 168, 58, (222, 192, 148), 1.6, 6)
        cv.text(a, 25, cx, 173, RED)
        cv.text(b, 25, cx, 197, BLUE)
    # glazing: warm, plain interior seen through big panes
    top, bot = 296, 540
    cv.rect(x0 + 14, top, ww - 28, bot - top + 2, (246, 250, 246))
    for a, b in ((176, 390), (400, 880), (890, 1104)):
        cv.grad(a, top, b - a, bot - top, (255, 226, 168, 255), (240, 184, 124, 255))
        cv.rect(a, 478, b - a, bot - 478, (200, 142, 98))
    for x in (208, 250, 300, 350, 930, 980, 1030, 1076):       # diners' pendant lamps
        if x in (250, 350, 930, 1030):
            cv.line([(x, 316), (x, 352)], (110, 78, 66), 1.6)
            cv.circ(x, 364, 20, (255, 246, 206, 90))
            cv.poly([(x - 11, 362), (x - 6, 350), (x + 6, 350), (x + 11, 362)], RED)
            cv.ell(x, 363, 8, 3, (255, 250, 220))
    for x, c, h in ((214, (120, 84, 96), 0), (312, (92, 116, 132), 6), (962, (130, 92, 84), 4), (1064, (92, 116, 132), 0)):
        cv.circ(x, 432 + h, 13, mix(c, (240, 184, 124), 0.42))
        cv.rect(x - 20, 446 + h, 40, 60, mix(c, (240, 184, 124), 0.42), 14)
    # counter silhouette and menu board deep inside the middle bay, kept very soft
    cv.rect(400, 478, 480, 3, (214, 156, 108))
    for a, b in ((176, 390), (400, 880), (890, 1104)):
        w = b - a
        cv.poly([(a + w * 0.3, top), (a + w * 0.5, top), (a + w * 0.22, bot), (a + w * 0.02, bot)], (255, 255, 255, 34))
        cv.poly([(a + w * 0.56, top), (a + w * 0.6, top), (a + w * 0.32, bot), (a + w * 0.28, bot)], (255, 255, 255, 34))
    for x in (283, 520, 640, 760, 997):
        cv.rect(x - 3, top, 6, bot - top, (246, 250, 246))
    cv.rect(634, 430, 3.5, 40, WOOD_D, 1.7)
    cv.rect(643.5, 430, 3.5, 40, WOOD_D, 1.7)
    cv.rect(x0, bot, ww, 24, BLUE)
    cv.rect(x0, bot, ww, 4, light(BLUE, 0.3))
    # striped awning
    y0, y1, n = 238, 300, 22
    pw = (ww + 40) / n
    cv.grad(x0, 296, ww, 40, (70, 30, 40, 90), (70, 30, 40, 0))
    for k in range(n):
        c = RED if k % 2 else (255, 248, 232)
        a, b = x0 + 6 + (ww - 12) * k / n, x0 + 6 + (ww - 12) * (k + 1) / n
        A, B = x0 - 20 + pw * k, x0 - 20 + pw * (k + 1)
        cv.poly([(a, y0), (b, y0), (B, y1), (A, y1)], c)
        cv.rect(A, y1, pw + 0.5, 9, dark(c, 0.1))
        cv.circ((A + B) / 2, y1 + 9, pw / 2, dark(c, 0.1))
    cv.rect(x0, 232, ww, 9, dark(BLUE, 0.1), 3)
    cv.rect(x0 - 20, y1 - 1, ww + 40, 2, (150, 60, 60, 90))


def _pavement_table(cv, x, y):
    cv.ell(x, y + 7, 52, 6, (70, 50, 60, 70))
    for d in (-1, 1):
        c = (236, 176, 76)
        cx = x + d * 41
        cv.line([(cx + d * 8, y - 50), (cx + d * 10, y + 6)], dark(c, 0.25), 3)
        cv.line([(cx - d * 8, y - 18), (cx - d * 10, y + 6)], dark(c, 0.25), 3)
        cv.rect(cx - 12, y - 22, 24, 5, c, 2.5)
        cv.rect(cx + d * 8 - 3, y - 54, 6, 28, c, 3)
    cv.rect(x - 2.5, y - 34, 5, 38, STEEL_D)
    cv.rect(x - 15, y + 2, 30, 5, STEEL_D, 2.5)
    cv.rect(x - 32, y - 40, 64, 7, (255, 252, 244), 3.5)
    cv.rect(x - 32, y - 35, 64, 3, (206, 192, 176), 1.5)
    cv.rect(x - 8, y - 52, 6, 12, RED, 2)
    cv.rect(x + 2, y - 50, 9, 10, (150, 200, 210), 2)


def _parasol(cv, x, y, c):
    cv.ell(x, y + 8, 22, 5, (70, 50, 60, 90))
    cv.line([(x, y + 4), (x, y - 168)], (250, 244, 232), 5)
    cv.rect(x - 14, y, 28, 8, (120, 120, 130), 3)
    n, r, ty, by = 6, 84, y - 182, y - 140
    xs = [x + r * math.sin(math.pi * (k / n - 0.5)) for k in range(n + 1)]
    for k in range(n):
        col = c if k % 2 == 0 else (255, 248, 232)
        a, b = xs[k], xs[k + 1]
        cv.poly([(x, ty), (a + (x - a) * 0.4, ty + 12), (a, by), ((a + b) / 2, by + 6), (b, by), (b + (x - b) * 0.4, ty + 12)], col)
    cv.circ(x, ty - 2, 4, dark(c, 0.2))


def _standing_gull(cv, x, y, d):
    cv.ell(x, y + 1, 13, 2.5, (70, 50, 60, 80))
    for k in (-2, 3):
        cv.line([(x + k, y - 8), (x + k, y)], (226, 90, 66), 1.6)
    cv.poly([(x + d * 9, y - 20), (x + d * 8, y - 11), (x - d * 2, y - 7), (x - d * 17, y - 13), (x - d * 8, y - 18)], (255, 255, 252), True)
    cv.poly([(x + d * 3, y - 18), (x - d * 6, y - 11), (x - d * 21, y - 13), (x - d * 8, y - 18)], (176, 186, 198), True)
    cv.circ(x + d * 9, y - 22, 5.4, (255, 255, 252))
    cv.poly([(x + d * 13.5, y - 24), (x + d * 20, y - 21), (x + d * 13.5, y - 20)], (226, 90, 66))
    cv.circ(x + d * 10.5, y - 23, 1.1, INK)


def _make_car(kind, c):
    w, h = 176, 84
    cv = Canvas(w, h)
    b = h - 6
    cv.ell(w / 2, b - 1, 82, 5, (30, 30, 44, 110))
    glass = (168, 210, 220)
    if kind == "van":        # surf van
        cv.ell(84, 9, 66, 5, (246, 196, 86))
        cv.line([(24, 9), (144, 9)], RED, 1.6)
        for x in (52, 116):
            cv.rect(x, 12, 4, 8, INK)
        cv.rect(10, 17, 154, 54, c, 15)
        cv.rect(10, 17, 154, 26, (255, 248, 232), tl=15, tr=22, bl=0, br=0)
        cv.rect(10, 42, 154, 3, dark(c, 0.15))
        for x in (20, 52, 84):
            cv.rect(x, 24, 27, 16, glass, 4)
        cv.poly([(118, 24), (146, 24), (156, 40), (118, 40)], glass)
        cv.line([(114, 24), (114, 66)], dark(c, 0.2), 1.4)
        cv.rect(118, 49, 9, 3, STEEL_L, 1.5)
    elif kind == "ute":
        cv.rect(8, 40, 160, 29, c, 8)
        cv.poly([(68, 42), (78, 18), (116, 18), (134, 42)], c)
        cv.poly([(75, 40), (83, 23), (97, 23), (97, 40)], glass)
        cv.poly([(101, 40), (101, 23), (114, 23), (127, 40)], glass)
        cv.rect(8, 36, 58, 6, dark(c, 0.25), 2)
        cv.rect(18, 26, 40, 12, WOOD, 2)
        cv.rect(18, 31, 40, 2, WOOD_D)
        cv.rect(100, 48, 9, 3, STEEL_L, 1.5)
    else:
        cv.rect(12, 40, 152, 29, c, 12)
        cv.poly([(26, 46), (42, 20), (60, 15), (100, 15), (118, 22), (136, 44)], c, True)
        cv.poly([(38, 41), (50, 23), (76, 21), (76, 41)], glass)
        cv.poly([(82, 41), (82, 21), (104, 22), (122, 41)], glass)
        cv.line([(79, 42), (79, 66)], dark(c, 0.18), 1.4)
        cv.rect(86, 48, 9, 3, STEEL_L, 1.5)
    cv.rect(12, 62, 152, 8, dark(c, 0.25), 4)
    cv.rect(158, 48, 8, 9, (255, 240, 180), 3)
    cv.rect(9, 48, 6, 9, (216, 74, 66), 2.5)
    for x in (42, 134):
        cv.circ(x, 65, 15, dark(c, 0.45))
        cv.circ(x, 66, 12.5, (46, 46, 56))
        cv.circ(x, 66, 6.5, STEEL)
        cv.circ(x, 66, 2.6, STEEL_D)
    return cv.done()


def _car(kind, c, flip):
    def make():
        s = _make_car(kind, c)
        return pygame.transform.flip(s, True, False) if flip else s
    return cached(("car", kind, c, flip), make)


def draw_title_exterior(surf, t):
    surf.blit(cached("title_sky", _make_title_sky), (0, 0))
    for i, (y, sp, big) in enumerate(((22, 7, 1.5), (62, 4.5, 1.1), (12, 5.5, 1.2), (84, 3.5, 0.9))):
        x = (i * 370 + 60 + t * sp) % (W + 260) - 220
        blit(surf, cached(("tcloud", i), lambda i=i, big=big: _make_cloud(i + 5, big)), (x, y))
    blit(surf, cached("title_front", _make_title_front), (0, 0))
    # keep left: from the beach side, the shop-side lane runs right and the near lane runs left
    lanes = ((("hatch", (244, 190, 90)), ("ute", (238, 238, 230)), ("hatch", (110, 170, 160))),
             (("van", (92, 168, 176)), ("hatch", (214, 92, 74)), ("van", (236, 144, 110))))
    for lane, (cars, base, speed, d, off) in enumerate(((lanes[0], 676, 105, 1, 0), (lanes[1], 716, 130, -1, 900))):
        span = 1900
        dist = t * speed + off + 260
        n = int(dist // span)
        kind, c = cars[n % len(cars)]
        x = dist % span - 200
        if d < 0:
            x = W + 20 - x
        blit(surf, _car(kind, c, d < 0), (round(x), base - 78 + (int(t * 9) % 2 if lane else 0)))
    for i in range(4):
        x = (t * (30 + i * 7) + i * 380 + 90) % (W + 120) - 60
        _gull(surf, x, 40 + i * 15 + 9 * math.sin(t * 0.7 + i * 2), t + i * 1.3, (1.5, 1.1, 1.25, 0.9)[i])
