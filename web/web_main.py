"""Browser entry point: runs the same game under Pyodide. page.html supplies `webaudio`."""
import json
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
NAME_KEY = "georges-player-name"
app.SAVE_PATH = "/tmp/save.json"


class Link:
    """Connection to the multiplayer host this page was served by (see georges/net.py)."""

    def connect(self):
        js.hostLink.connect()

    def close(self):
        js.hostLink.close()

    def send(self, message):
        js.hostLink.send(json.dumps(message))

    def poll(self):
        return json.loads(js.hostLink.poll())


class WebApp(app.App):
    def init_multiplayer(self):
        super().init_multiplayer()
        self.my_name = js.saveStore.get(NAME_KEY)
        if getattr(js.window, "GEORGES_HOST", False):
            self.link = Link()

    def ask_name(self):
        name = js.window.prompt("Your name (up to 12 letters)", self.my_name)
        if name and name.strip():
            self.my_name = name.strip()[:12]
            js.saveStore.set(NAME_KEY, self.my_name)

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
