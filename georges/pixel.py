"""Pixel-art toolkit: one 640x360 grid (each art pixel is PX screen pixels) and one palette.

Draw something smooth and detailed, then pixelate() it once and cache the result.
"""
import pygame

PX = 2


def _ramp(n, *stops):
    out = []
    for i in range(n):
        f = i / (n - 1) * (len(stops) - 1)
        k = min(int(f), len(stops) - 2)
        out.append(tuple(round(a + (b - a) * (f - k)) for a, b in zip(stops[k], stops[k + 1])))
    return out


# Ramps sampled by eye from photos of the restaurant, its street and its food.
RAMPS = {
    "charcoal": _ramp(9, (14, 14, 18), (52, 54, 62), (92, 96, 106)),
    "steel":    _ramp(9, (70, 76, 86), (150, 158, 168), (238, 243, 247)),
    "white":    _ramp(7, (150, 144, 138), (222, 217, 208), (255, 254, 250)),
    "concrete": _ramp(6, (92, 90, 88), (176, 168, 156), (222, 210, 190)),
    "pine":     _ramp(9, (66, 38, 22), (184, 122, 66), (246, 208, 146)),
    "brick":    _ramp(5, (74, 36, 30), (188, 108, 82)),
    "tartan":   _ramp(7, (56, 16, 24), (176, 40, 46), (238, 98, 84)),
    "sky":      _ramp(10, (24, 58, 128), (74, 142, 224), (214, 234, 250)),
    "night":    _ramp(7, (12, 14, 32), (52, 48, 92), (212, 122, 104)),
    "dusk":     _ramp(5, (232, 142, 92), (255, 220, 158)),
    "sea":      _ramp(6, (18, 62, 86), (52, 134, 156), (156, 214, 214)),
    "green":    _ramp(10, (20, 38, 24), (70, 118, 52), (192, 214, 104)),
    "fry":      _ramp(10, (74, 34, 14), (204, 124, 36), (252, 226, 142)),
    "roast":    _ramp(7, (30, 14, 12), (112, 52, 28), (188, 104, 56)),
    "tomato":   _ramp(6, (108, 18, 16), (214, 54, 36), (252, 142, 104)),
    "lemon":    _ramp(4, (206, 152, 24), (255, 236, 110)),
    "skin":     _ramp(12, (54, 30, 24), (138, 84, 58), (214, 156, 118), (252, 218, 190)),
    "purple":   _ramp(6, (44, 24, 50), (124, 70, 126), (214, 166, 206)),
    "denim":    _ramp(6, (26, 36, 62), (66, 96, 144), (150, 180, 212)),
    "pink":     _ramp(5, (150, 60, 88), (248, 186, 192)),
    "teal":     _ramp(4, (22, 78, 78), (118, 196, 178)),
    "dough":    _ramp(4, (196, 166, 112), (252, 240, 208)),
    "ham":      _ramp(3, (214, 128, 120), (250, 206, 196)),
}
PALETTE = list(dict.fromkeys(c for r in RAMPS.values() for c in r))
_BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
_nearest = {}               # 15-bit colour -> palette bytes, so at most 32768 entries


def nearest(r, g, b):
    """Closest palette colour as RGBA bytes."""
    key = r >> 3 << 10 | g >> 3 << 5 | b >> 3
    out = _nearest.get(key)
    if out is None:
        r, g, b = r & 248 | 4, g & 248 | 4, b & 248 | 4
        out = _nearest[key] = bytes(min(PALETTE, key=lambda c: (
            3 * (c[0] - r) ** 2 + 4 * (c[1] - g) ** 2 + 3 * (c[2] - b) ** 2))) + b"\xff"
    return out


def pixelate(surf, dither=6, cutoff=110, small=False):
    """Turn a smooth STRAIGHT-alpha (or opaque) surface into pixel art on the PX grid.

    Returns the same size (rounded up to the grid), hard-edged: every pixel is an opaque
    palette colour or fully transparent. small=True returns the un-enlarged art.
    Loops over pixels in Python (about 0.15 s for a full screen), so cache the result.
    Blit it at even coordinates (snap()).
    """
    w, h = (surf.get_width() + PX - 1) // PX, (surf.get_height() + PX - 1) // PX
    has_alpha = bool(surf.get_flags() & pygame.SRCALPHA)
    full = pygame.Surface((w * PX, h * PX), pygame.SRCALPHA if has_alpha else 0, 32)
    full.blit(surf, (0, 0))
    if has_alpha:
        full = full.premul_alpha()
    data = pygame.image.tobytes(pygame.transform.smoothscale(full, (w, h)), "RGBA")
    nudge = [round((b - 7.5) / 7.5 * dither) for b in _BAYER]
    known, out, clear = _nearest.get, [], b"\0\0\0\0"
    for y in range(h):
        row = data[y * w * 4:(y + 1) * w * 4]
        d4 = nudge[y % 4 * 4:y % 4 * 4 + 4]
        x = 0
        for r, g, b, a in zip(row[::4], row[1::4], row[2::4], row[3::4]):
            if has_alpha and a < 255:
                if a < cutoff:
                    out.append(clear)
                    x += 1
                    continue
                r, g, b = r * 255 // a, g * 255 // a, b * 255 // a
            d = d4[x & 3]
            x += 1
            r, g, b = r + d, g + d, b + d
            r = 0 if r < 0 else 255 if r > 255 else r
            g = 0 if g < 0 else 255 if g > 255 else g
            b = 0 if b < 0 else 255 if b > 255 else b
            out.append(known(r >> 3 << 10 | g >> 3 << 5 | b >> 3) or nearest(r, g, b))
    art = pygame.image.frombuffer(b"".join(out), (w, h), "RGBA").copy()
    if not has_alpha:
        art = art.convert(24) if not pygame.display.get_surface() else art.convert()
    return art if small else enlarge(art)


def outline(small, color=(14, 14, 18)):
    """One-pixel dark outline round un-enlarged art; the result is 2 px larger each way."""
    mask = pygame.mask.from_surface(small, 10)
    edge = mask.to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((small.get_width() + 2, small.get_height() + 2), pygame.SRCALPHA)
    for d in ((0, 1), (2, 1), (1, 0), (1, 2)):
        out.blit(edge, d)
    out.blit(small, (1, 1))
    return out


def enlarge(small):
    return pygame.transform.scale(small, (small.get_width() * PX, small.get_height() * PX))


def snap(v):
    """Nearest coordinate on the pixel grid."""
    return round(v / PX) * PX


def snap_frame(screen, _buf={}):
    """Force a finished frame on to the grid, so shapes drawn directly match the art."""
    size = (screen.get_width() // PX, screen.get_height() // PX)
    lo = _buf.get(size)
    if lo is None:
        lo = _buf[size] = pygame.Surface(size, 0, screen)
    pygame.transform.scale(screen, size, lo)
    pygame.transform.scale(lo, screen.get_size(), screen)


class Tiled:
    """A big picture with see-through areas, cut up so that only partly transparent tiles are blended.

    Blending is slow in a browser; copying solid tiles and skipping empty ones is not.
    """

    def __init__(self, surf, tile=16):
        w, h = surf.get_size()
        self.solid = surf.convert()             # colours where solid; the rest is never drawn from it
        self.mixed = surf
        some, full = pygame.mask.from_surface(surf, 0), pygame.mask.from_surface(surf, 254)
        probe = pygame.mask.Mask((tile, tile), True)
        self.parts = {"solid": [], "mixed": []}
        for y in range(0, h, tile):
            runs = []                           # neighbours of one kind in a row are drawn together
            for x in range(0, w, tile):
                area = min(tile, w - x) * min(tile, h - y)
                kind = "solid" if full.overlap_area(probe, (x, y)) == area else \
                    "mixed" if some.overlap_area(probe, (x, y)) else None
                if runs and runs[-1][0] == kind:
                    runs[-1][2] += tile
                else:
                    runs.append([kind, x, tile])
            for kind, x, n in runs:
                if kind:
                    self.add(kind, pygame.Rect(x, y, min(n, w - x), min(tile, h - y)))

    def add(self, kind, r):
        for old in self.parts[kind]:            # grow downwards where the row above matches
            if old.x == r.x and old.w == r.w and old.bottom == r.y:
                old.h += r.h
                return
        self.parts[kind].append(r)

    def draw(self, dst, pos=(0, 0)):
        for src, rects in ((self.solid, self.parts["solid"]), (self.mixed, self.parts["mixed"])):
            dst.blits([(src, (pos[0] + r.x, pos[1] + r.y), r) for r in rects], False)
