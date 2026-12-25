"""One multiplayer kitchen: lobby, running day and results, whatever the connection is.

Used by hostlib.py (same Wi-Fi) and by the browser of a player hosting online (web/web_main.py).
It owns every rule through team.py; players only send clicks, and nothing they send is trusted.
"""
from __future__ import annotations

import secrets
import time

from . import team

MAX_PLAYERS = 6
SEND_EVERY = 1 / 12
LOBBY_GRACE = 60            # seconds a dropped player keeps their place between days
MODES = ("shared", "mixed", "versus")
DIFFICULTIES = ("easy", "normal", "hard")


# ----------------------------------------------------------------------- room
class Player:
    def __init__(self, pid, name, local):
        self.pid, self.name, self.local = pid, name, local
        self.token = secrets.token_urlsafe(12)
        self.sock = None
        self.left_at = 0.0

    @property
    def online(self):
        return self.sock is not None


class Room:
    """One kitchen: the lobby, the day being played, and the results."""

    def __init__(self, address="", code=""):
        self.address, self.code = address, code     # how others get in: Wi-Fi address or room code
        self.players = {}
        self.match = team.Match("mixed")
        self.started = False        # has the week begun? The mode is fixed from then on
        self.phase = "lobby"        # lobby | play | results
        self.kitchen = None
        self.results = None
        self.next_id = 1
        self.since_send = 0.0

    # -- who is here
    @property
    def boss(self):
        """Player allowed to change settings and start: someone at the hosting computer if possible."""
        online = [p for p in self.players.values() if p.online]
        return min(online, key=lambda p: (not p.local, p.pid)).pid if online else None

    def join(self, sock, name, token, local):
        """Returns the Player, or None when the kitchen is full."""
        for p in self.players.values():
            # Same browser tab again, or someone who closed their browser and came back under their name.
            if token == p.token or (not p.online and p.name == str(name).strip()[:12]):
                if p.sock and p.sock is not sock:
                    p.sock.close()
                p.sock = sock
                if self.phase == "play" and p.pid in self.kitchen.workers:
                    self.kitchen.set_bot(p.pid, False)
                self.greet(p)
                return p
        if len(self.players) >= MAX_PLAYERS:
            return None
        pid = f"p{self.next_id:03d}"
        self.next_id += 1
        p = self.players[pid] = Player(pid, self.clean_name(name), local)
        p.sock = sock
        self.match.add_player(pid, p.name)
        self.greet(p)
        return p

    def clean_name(self, name):
        name = "".join(c for c in str(name) if c.isprintable() and ord(c) < 0x250).strip()[:12] or "Cook"
        taken = {p.name for p in self.players.values()}
        base, n = name, 2
        while name in taken:
            name = f"{base[:10]} {n}"
            n += 1
        return name

    def greet(self, p):
        p.sock.send({"t": "hello", "pid": p.pid, "token": p.token, "name": p.name})
        self.tell_all()

    def leave(self, p, sock):
        if p.sock is not sock:
            return                  # they already came back on another connection
        p.sock, p.left_at = None, time.monotonic()
        if self.phase == "play" and p.pid in self.kitchen.workers:
            self.kitchen.set_bot(p.pid, True)
        self.tell_all()

    def drop_absent(self):
        """Between days, free the places of players who have been gone a while."""
        gone = [p for p in self.players.values()
                if not p.online and time.monotonic() - p.left_at > LOBBY_GRACE]
        for p in gone:
            del self.players[p.pid]
            self.match.remove_player(p.pid)
        if gone:
            self.tell_all()

    # -- messages out
    def room_info(self):
        return {"boss": self.boss, "started": self.started, "address": self.address, "code": self.code,
                "players": [{"pid": p.pid, "name": p.name, "online": p.online} for p in self.players.values()]}

    def tell_all(self):
        """Lobby, results or roster changes; the running day is sent by send_play."""
        for p in self.players.values():
            if p.online:
                self.tell(p)

    def tell(self, p):
        msg = {"t": self.phase, "room": self.room_info()}
        if self.phase == "lobby":
            msg["lobby"] = self.match.lobby_snapshot()
        elif self.phase == "results":
            msg["results"] = self.results
        elif p.pid not in self.kitchen.workers:
            msg["t"] = "watch"
        else:
            msg["snap"], msg["events"] = self.kitchen.snapshot(p.pid), []
        p.sock.send(msg)

    def send_play(self):
        events, self.kitchen.events = self.kitchen.events, []
        for p in self.players.values():
            if p.online and p.pid in self.kitchen.workers and not p.sock.backed_up:
                p.sock.send({"t": "play", "snap": self.kitchen.snapshot(p.pid),
                             "events": [e for who, e in events if who is None or who == p.pid]})

    # -- messages in
    def handle(self, p, msg):
        if not isinstance(msg, dict):
            return
        kind = msg.get("t")
        if kind == "act" and self.phase == "play":
            args = msg.get("a")
            if p.pid in self.kitchen.workers and isinstance(args, list) and len(args) <= 2:
                self.kitchen.act(p.pid, msg.get("c"), *args)
                self.send_play()
            return
        if self.phase == "lobby":
            if kind == "claim":
                self.match.claim(p.pid, msg.get("s"))
            elif kind == "hire":
                self.match.hire(p.pid, msg.get("s"))
            elif kind == "buy":
                self.match.buy(p.pid, msg.get("u"))
            elif kind == "setup" and p.pid == self.boss and not self.started:
                self.setup(msg.get("mode"), msg.get("difficulty"))
            elif kind == "start" and p.pid == self.boss:
                self.start(p)
                return
            else:
                return
            self.tell_all()
        elif self.phase == "results" and kind == "lobby" and p.pid == self.boss:
            self.phase = "lobby"
            self.tell_all()
        if kind == "restart" and p.pid == self.boss and self.phase != "play":
            self.started, self.phase = False, "lobby"
            self.setup(self.match.mode, self.match.difficulty)
            self.tell_all()

    def setup(self, mode, difficulty):
        """A fresh week with these settings; everyone keeps the sections they picked."""
        if mode not in MODES or difficulty not in DIFFICULTIES:
            return
        claims = dict(self.match.claims)
        self.match = team.Match(mode, difficulty)
        for p in self.players.values():
            self.match.add_player(p.pid, p.name)
        for section, pid in claims.items():
            if pid in self.players:
                self.match.claim(pid, section)

    def start(self, p):
        ok, reason = self.match.can_start()
        if not ok:
            p.sock.send({"t": "error", "text": reason})
            return
        self.started, self.phase = True, "play"
        self.kitchen = self.match.start_day()
        for q in self.players.values():
            if not q.online and q.pid in self.kitchen.workers:
                self.kitchen.set_bot(q.pid, True)
        self.tell_all()

    # -- time
    def tick(self, dt):
        if self.phase != "play":
            self.drop_absent()
            return
        if self.boss is None:
            return                  # everyone is gone: the day waits for them
        self.kitchen.update(dt)
        self.since_send += dt
        if self.since_send >= SEND_EVERY:
            self.since_send = 0.0
            self.send_play()
        if self.kitchen.phase == "over":
            self.send_play()
            self.results = self.match.finish_day(self.kitchen)
            self.phase = "results"
            self.tell_all()
