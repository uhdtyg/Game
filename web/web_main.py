"""Browser entry point: runs the same game under Pyodide. page.html supplies `webaudio`."""
import sys
import types

import js
import pygame


class WebSound:
    """Same interface as georges.sound.Sound, playing pre-rendered clips with Web Audio."""
    muted = False

    def play(self, name):
        js.webaudio.play(name)

    def set_muted(self, muted):
        self.muted = bool(muted)
        js.webaudio.setMuted(self.muted)

    def start_music(self):
        js.webaudio.startMusic()

    def stop_music(self):
        js.webaudio.stopMusic()


sound = types.ModuleType("georges.sound")
sound.Sound = WebSound
sys.modules["georges.sound"] = sound
pygame.mixer.pre_init = lambda *a, **k: None    # audio does not go through SDL here

from georges import app  # noqa: E402

SAVE_KEY = "georges-apollo-bay-save"
app.SAVE_PATH = "/tmp/save.json"


class WebApp(app.App):
    def save(self):
        super().save()
        with open(app.SAVE_PATH, encoding="utf-8") as f:
            js.saveStore.set(SAVE_KEY, f.read())


stored = js.saveStore.get(SAVE_KEY)
if stored:
    with open(app.SAVE_PATH, "w", encoding="utf-8") as f:
        f.write(stored)

game = WebApp()
warm_total = len(game.warm)


def warm_some():
    """Prepare a few pictures; returns progress 0..1 for the loading bar."""
    for _ in range(4):
        if game.warm:
            game.warm.pop()()
    return 1 - len(game.warm) / warm_total


frame = game.step
