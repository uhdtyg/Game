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

from georges import app, room, ui  # noqa: E402

SAVE_KEY = "georges-apollo-bay-save"
NAME_KEY = "georges-player-name"
app.SAVE_PATH = "/tmp/save.json"


class Link:
    """A connection to a host elsewhere; `js_link` is hostLink or peerLink in page.html (see georges/net.py)."""

    def __init__(self, js_link):
        self.js = js_link

    def connect(self):
        self.js.connect()

    def close(self):
        self.js.close()

    def send(self, message):
        self.js.send(json.dumps(message))

    def poll(self):
        return json.loads(self.js.poll())


class Guest:
    """The host's end of a connection to one online player."""

    def __init__(self, conn):
        self.conn, self.player = conn, None

    @property
    def backed_up(self):
        return js.peerHost.busy(self.conn)

    def send(self, message):
        js.peerHost.send(self.conn, json.dumps(message, separators=(",", ":")))

    def close(self):
        js.peerHost.drop(self.conn)


class Loopback:
    """The host's end of the connection to the hosting player, who is right here."""
    backed_up = False

    def __init__(self):
        self.inbox, self.player = [], None

    def send(self, message):
        last = self.inbox[-1] if self.inbox else {}
        if message["t"] == "play" and "room" not in message and last.get("t") == "play":
            last["snap"] = message["snap"]          # as enqueue() in page.html
            last["events"] = (last["events"] + message["events"])[-30:]
        else:
            self.inbox.append(message)

    def close(self):
        pass


class HostLink:
    """Runs the kitchen in this browser, and is the hosting player's own connection to it."""

    def __init__(self):
        self.room, self.me = None, Loopback()
        self.opening, self.guests = False, {}

    # -- as the hosting player's connection to the game
    def connect(self):
        self.opening = True
        js.peerHost.open()

    def poll(self):
        if self.opening and js.peerHost.state == "failed":
            return [{"t": "closed", "why": "Could not open a room. Check your internet"}]
        if self.opening and js.peerHost.state == "open":
            self.opening = False
            self.room = room.Room(code=js.peerHost.code)
            self.me.inbox = [{"t": "open"}]
        waiting, self.me.inbox = self.me.inbox, []
        return waiting

    def close(self):
        if self.room:
            for g in self.guests.values():
                g.send({"t": "error", "text": "The host closed the kitchen", "fatal": True})
        js.peerHost.close()
        self.__init__()

    def send(self, message):
        if self.room is None:
            return
        if message["t"] == "join":
            self.me.player = self.room.join(self.me, message["name"], message["token"], True)
        else:
            self.room.handle(self.me.player, message)

    # -- as the host of the others
    def tick(self, dt):
        if self.room is None:
            return
        for conn, body in json.loads(js.peerHost.poll()):
            if body is None:
                g = self.guests.pop(conn, None)
                if g and g.player:
                    self.room.leave(g.player, g)
                continue
            g = self.guests.setdefault(conn, Guest(conn))
            try:
                msg = json.loads(body)
            except (ValueError, RecursionError):
                continue
            if g.player:
                self.room.handle(g.player, msg)
            elif isinstance(msg, dict) and msg.get("t") == "join":
                g.player = self.room.join(g, msg.get("name", ""), msg.get("token"), False)
                if g.player is None:
                    g.send({"t": "error", "text": "This kitchen is full (6 players)", "fatal": True})
                    g.close()
        self.room.tick(min(dt, 1.5))        # background tabs can be slow to wake


class WebApp(app.App):
    def init_multiplayer(self):
        super().init_multiplayer()
        ui.set_touch(js.touchFirst)
        self.my_name = js.saveStore.get(NAME_KEY)
        if getattr(js.window, "GEORGES_HOST", False):
            self.link = Link(js.hostLink)
        else:
            self.online = True
            self.room_code = self.clean_code(js.invite.code())

    @staticmethod
    def clean_code(code):
        return "".join(c for c in code.upper() if "A" <= c <= "Z")[:5]

    def ask_name(self):
        name = js.window.prompt("Your name (up to 12 letters)", self.my_name)
        if name and name.strip():
            self.my_name = name.strip()[:12]
            js.saveStore.set(NAME_KEY, self.my_name)

    def ask_code(self):
        code = js.window.prompt("Room code (5 letters)", self.room_code)
        if code:
            self.room_code = self.clean_code(code)

    def host_online(self):
        self.link, self.hosting = HostLink(), True
        self.join()

    def join_online(self):
        js.peerLink.code = self.room_code
        self.link, self.hosting = Link(js.peerLink), False
        self.join()

    def invite(self):
        js.invite.share(self.kitchen_info["code"])

    def leave_kitchen(self, notice=""):
        super().leave_kitchen(notice)
        self.hosting = False
        js.awake.set(False)

    def show(self, kind, m):
        if kind != self.net_phase:
            js.awake.set(True)
        super().show(kind, m)

    def update_multiplayer(self, dt):
        note = js.invite.poll()
        if note:
            self.say(note)
        super().update_multiplayer(dt)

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


def host_tick(dt):
    if game.hosting:
        game.link.tick(dt)
