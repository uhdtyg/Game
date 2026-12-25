import os
import random
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

try:
    import pygame
except ImportError:
    pygame = None


@unittest.skipIf(pygame is None, "needs pygame")
class TiledTest(unittest.TestCase):
    def test_same_picture_as_a_plain_blit(self):
        from georges.pixel import Tiled
        pygame.display.init()
        pygame.display.set_mode((64, 64))
        rnd = random.Random(4)
        art = pygame.Surface((203, 131), pygame.SRCALPHA)
        for _ in range(25):
            box = [rnd.randrange(150), rnd.randrange(100), rnd.randrange(5, 90), rnd.randrange(5, 60)]
            art.fill([rnd.randrange(256) for _ in range(3)] + [rnd.choice((0, 90, 255, 255))], box)
        a, b = pygame.Surface((220, 150)).convert(), pygame.Surface((220, 150)).convert()
        for s in (a, b):
            s.fill((40, 90, 160))
        a.blit(art, (7, 5))
        Tiled(art).draw(b, (7, 5))
        self.assertEqual(pygame.image.tobytes(a, "RGB"), pygame.image.tobytes(b, "RGB"))


if __name__ == "__main__":
    unittest.main()
