"""Colours, pixel fonts and small drawing helpers shared by all screens."""
import os

import pygame

from . import data as D, pixel

CHARCOAL, CREAM, INK = (44, 46, 52), (250, 249, 246), (40, 40, 44)
SLATE, GOLD, GREEN, RED = (84, 90, 102), (224, 164, 74), (58, 146, 88), (178, 48, 52)
GREY = (150, 146, 140)
KITCHEN_Y = 348                         # below the counter top: appliances, boards and bins

# Pixel fonts at their native sizes, enlarged to the art's pixel grid.
# (largest requested size, file, native size)
FACES = ((21, "tiny5", 8), (38, "jersey-10", 19), (999, "jersey-15", 27))
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


class PixelFont:
    def __init__(self, name, size):
        self.face = pygame.font.Font(os.path.join(FONT_DIR, name + ".ttf"), size)
        caps = pygame.mask.from_surface(self.face.render("H", False, (0, 0, 0))).get_bounding_rects()[0]
        self.cap_top, self.cap_h = caps.y * pixel.PX, caps.h * pixel.PX
        self.cache = {}

    def size(self, s):
        return self.face.size(s)[0] * pixel.PX, self.cap_h

    def render(self, s, color):
        img = self.cache.get((s, color))
        if img is None:
            if len(self.cache) > 400:
                self.cache.clear()
            img = self.cache[s, color] = pixel.enlarge(self.face.render(s, False, color).convert_alpha())
        return img


_fonts = {}
touch = False                           # finger instead of mouse: bigger text and buttons, no hovering


def set_touch(on):
    global touch
    touch = bool(on)


def is_touch():
    return touch


def font(size):
    """The face for a size. The smallest one is unreadable on a phone, so touch skips it."""
    return _face(22 if touch and size <= 21 else size)


def _face(size):
    name, native = next((n, z) for top, n, z in FACES if size <= top)
    if name not in _fonts:
        _fonts[name] = PixelFont(name, native)
    return _fonts[name]


def text(surf, s, size, color, pos, anchor="topleft", max_w=None):
    """Draw text; the anchor refers to the capital letters, so centring looks right."""
    f = font(size)
    if max_w and f.size(s)[0] > max_w:
        f = _face(next((top for top, _, _ in reversed(FACES) if top < size and _face(top).size(s)[0] <= max_w), 1))
    r = pygame.Rect((0, 0), f.size(s))
    setattr(r, anchor, pos)
    if "top" in anchor:
        r.y += 4
    r.topleft = pixel.snap(r.x), pixel.snap(r.y)
    surf.blit(f.render(s, color), (r.x, r.y - f.cap_top))
    return r


def wrap(s, size, width):
    lines, cur = [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if cur and font(size).size(trial)[0] > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


def panel(surf, rect, color=CREAM, border=CHARCOAL, radius=6, width=4):
    r = pygame.Rect(rect)
    shadow = pygame.Surface((r.w + 12, r.h + 12), pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 60), (4, 6, r.w + 4, r.h + 4), border_radius=radius + 2)
    surf.blit(shadow, (r.x - 2, r.y - 2))
    pygame.draw.rect(surf, color, r, border_radius=radius)
    if width:
        pygame.draw.rect(surf, border, r, width, border_radius=radius)


def shade(surf, alpha=150):
    """Darken the whole picture (filling is much quicker than blending a sheet over it)."""
    keep, add = 255 - alpha, alpha * 15 // 255
    surf.fill((keep, keep, keep), special_flags=pygame.BLEND_RGB_MULT)
    surf.fill((add, add, add + 2), special_flags=pygame.BLEND_RGB_ADD)


def money(n):
    return f"-${-n}" if n < 0 else f"${n}"


def hit(rect, pos):
    return pygame.Rect(rect).collidepoint(pos)
