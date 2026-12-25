"""Multiplayer screens: joining, the lobby, extras in the play view and the leaderboard.

Mixed into App. The host (hostlib.py) owns all rules; this shows what it sends and passes on clicks.
"""
import pygame

from . import art_food, art_scene, data as D, net
from .ui import (CHARCOAL, CREAM, GOLD, GREEN, GREY, INK, KITCHEN_Y, RED, SLATE,
                 font, is_touch, money, panel, shade, text, wrap)

MODES = {
    "mixed": ("Team goal, own profit", "Keep what you earn."),
    "shared": ("Shared bank", "One bank for everyone."),
    "versus": ("Versus", "Biggest profit wins."),
}
DIFFICULTY = {"easy": GREEN, "normal": SLATE, "hard": RED}
RETRY = 1.5                 # seconds between attempts to reach the host again
GIVE_UP = 45                # seconds until a host who vanished is taken to have closed


class Multiplayer:
    def init_multiplayer(self):
        self.link = None            # the connection in use, see net.py
        self.online = False         # can this copy host and join by room code?
        self.hosting = False
        self.room_code = ""
        self.gone_for = 0.0         # seconds without the host
        self.net = False            # taking part in a hosted kitchen?
        self.pid = self.token = None
        self.my_name = ""
        self.kitchen_info = self.lobby = self.net_results = None
        self.net_phase = None
        self.offline = False
        self.retry_in = 0.0
        self.notice = ["", 0.0]     # text, seconds left

    # ------------------------------------------------------------ connection
    def open_multiplayer(self):
        self.go("join" if self.link or self.online else "hostinfo")

    def ask_name(self):
        """The browser version asks for a name here."""

    def ask_code(self):
        """The browser version asks for a room code here."""

    def host_online(self):
        """Browser version: open a kitchen in this browser."""

    def join_online(self):
        """Browser version: join the kitchen with self.room_code."""

    def invite(self):
        """Browser version: share or copy the link to this room."""

    def join(self):
        self.gone_for = 0.0
        self.net, self.net_phase, self.offline = True, None, False
        self.game = None
        self.say("Opening the kitchen..." if self.hosting else "Joining the kitchen...", 60)
        self.link.connect()

    def leave_kitchen(self, notice=""):
        self.net, self.game, self.token = False, None, None
        self.link.close()
        self.say(notice, 6)
        self.state = "join" if notice else "title"

    def say(self, words, seconds=3.0):
        self.notice = [words, seconds if words else 0.0]

    def tell_host(self, kind, **more):
        self.link.send({"t": kind, **more})

    def update_multiplayer(self, dt):
        self.notice[1] -= dt
        for m in self.link.poll():
            self.receive(m)
            if not self.net:
                return
        if self.offline:
            self.gone_for += dt
            if self.gone_for > GIVE_UP:
                return self.leave_kitchen("The kitchen has closed")
            self.retry_in -= dt
            if self.retry_in <= 0:
                self.retry_in = RETRY
                self.link.connect()
        if self.net_phase == "play" and self.game and not self.offline:
            self.run_game(dt)

    def receive(self, m):
        kind = m["t"]
        if kind == "open":
            self.tell_host("join", name=self.my_name, token=self.token)
        elif kind == "closed":
            if self.token is None:
                self.leave_kitchen(m.get("why") or "Could not reach the kitchen. Is the host still running?")
            elif not self.offline:
                self.offline, self.retry_in, self.gone_for = True, RETRY, 0.0
        elif kind == "hello":
            self.pid, self.token, self.my_name = m["pid"], m["token"], m["name"]
            self.offline = False
            self.say("")
        elif kind == "error":
            if m.get("fatal"):
                self.leave_kitchen(m["text"])
            else:
                self.sound.play("error")
                self.say(m["text"])
        else:
            self.show(kind, m)

    def show(self, kind, m):
        """A picture of the kitchen in one of its phases: lobby, play, watch or results."""
        self.kitchen_info = m.get("room", self.kitchen_info)
        new = kind != self.net_phase
        self.net_phase = kind
        if kind == "play":
            if new or self.game is None:
                self.game, self.popups = net.RemoteGame(self.link, self.pid, m["snap"]), []
                self.sound.play("day_start")
            else:
                self.game.apply(m["snap"])
            self.game.events += m["events"]
        elif kind == "lobby":
            self.lobby = m["lobby"]
        elif kind == "results":
            self.net_results = m["results"]
            if new:
                won = self.net_results["goal_met"] or self.net_results["winner"] == self.pid
                self.sound.play("day_win" if won else "day_lose")
        if new:
            self.state = {"results": "standings"}.get(kind, kind)

    # --------------------------------------------------------------- helpers
    @property
    def is_boss(self):
        return self.kitchen_info["boss"] == self.pid

    def name_of(self, worker):
        if worker.startswith("bot:"):
            return "Bot"
        return next((p["name"] for p in self.kitchen_info["players"] if p["pid"] == worker), "Cook")

    def is_mine(self, order_item):
        return not self.net or D.SECTION_OF[order_item.recipe] in self.game.sections

    def may_use(self, station):
        return not self.net or station in self.game.my_stations

    def backdrop(self):
        art_scene.draw_background(self.screen, self.t, 0.0)
        shade(self.screen, 170)

    def draw_notice(self, y=690):
        words = "Connection lost. Trying again..." if self.offline else self.notice[0] if self.notice[1] > 0 else ""
        if words:
            r = pygame.Rect(0, 0, font(27).size(words)[0] + 40, 40)
            r.center = (640, y)
            pygame.draw.rect(self.screen, RED if self.offline else CHARCOAL, r, border_radius=6)
            text(self.screen, words, 27, (255, 255, 255), r.center, "center")

    # --------------------------------------------------------- getting there
    def draw_hostinfo(self):
        s = self.screen
        self.backdrop()
        panel(s, (190, 110, 900, 490))
        text(s, "Play together", 50, CHARCOAL, (640, 160), "center")
        lines = ["Up to 6 people share one kitchen. Everyone runs their own sections, on their own screen.",
                 "Playing together works in the browser version: open georges_restaurant.html.",
                 "Host a kitchen there and share the room code with your friends."]
        y = 232
        for line in lines:
            for part in wrap(line, 28, 800):
                text(s, part, 28, INK, (240, y), "midleft")
                y += 30
            y += 20
        self.button((515, 526, 250, 50), "Back", lambda: self.go("title"), GREEN)

    def draw_join(self):
        s = self.screen
        self.backdrop()
        ready = bool(self.my_name) and not self.net
        panel(s, (340, 110, 600, 500))
        text(s, "Play together", 50, CHARCOAL, (640, 158), "center")
        text(s, "Your name", 27, INK, (640, 206), "center")
        self.button((490, 226, 300, 50), self.my_name or "Type a name", self.ask_name, SLATE if self.my_name else GOLD)
        if self.online:
            text(s, "Got a room code?", 27, INK, (640, 316), "center")
            self.button((390, 336, 240, 54), self.room_code or "Type the code", self.ask_code, SLATE)
            self.button((650, 336, 240, 54), "Join", self.join_online, GREEN, enabled=ready and bool(self.room_code))
            text(s, "Or start your own", 27, INK, (640, 428), "center")
            self.button((390, 448, 500, 54), "Host a kitchen", self.host_online, GREEN, enabled=ready)
        else:
            text(s, "This kitchen is on your Wi-Fi", 27, INK, (640, 356), "center")
            self.button((390, 384, 500, 54), "Join", self.join, GREEN, enabled=ready)
        self.button((490, 536, 300, 48), "Back", lambda: self.go("title"), GREY, 27, not self.net)
        if self.notice[1] > 0:
            self.draw_notice(656)

    def draw_watch(self):
        s = self.screen
        self.backdrop()
        panel(s, (290, 250, 700, 200))
        text(s, "The kitchen is busy", 50, CHARCOAL, (640, 304), "center")
        text(s, "You can pick a section when this day ends.", 28, INK, (640, 356), "center")
        self.button((540, 388, 200, 44), "Leave", self.leave_kitchen, GREY, 27)
        self.draw_notice()

    # ----------------------------------------------------------------- lobby
    def draw_lobby(self):
        s, l = self.screen, self.lobby
        self.backdrop()
        pygame.draw.rect(s, CHARCOAL, (0, 0, D.W, 50))
        text(s, f"Day {l['day']}  {D.DAY_NAMES[(l['day'] - 1) % 7]}", 38, CREAM, (16, 25), "midleft")
        code = self.kitchen_info["code"]
        if code:
            text(s, f"Room code  {code}", 38, GOLD, (560, 25), "center")
            self.button((744, 6, 200, 36), "Invite friends", self.invite, GREEN, 27)
        else:
            text(s, f"Others join at  {self.kitchen_info['address']}", 28, GOLD, (640, 25), "center")
        self.button((1030, 9, 126, 32), "Recipes", lambda: self.open_recipes("lobby"), SLATE, 25)
        self.button((1164, 9, 104, 32), "Leave", self.leave_kitchen, GREY, 25)
        for i, sid in enumerate(D.SECTIONS):
            self.draw_section(sid, pygame.Rect(12 + i % 3 * 302, 60 + i // 3 * 224, 294, 216))
        self.draw_team_upgrades(l)
        self.draw_roster(l)
        self.draw_notice()

    def draw_section(self, sid, r):
        s, l = self.screen, self.lobby
        owner, hirer = l["claims"].get(sid), l["bots"].get(sid)
        mine = owner == self.pid
        art_scene.draw_section_card(s, tuple(r), sid, "mine" if mine else "open" if owner or hirer else "closed")
        name, _, _, colour = D.SECTIONS[sid]
        dishes = D.section_recipes(sid, l["day"])
        for i, dish in enumerate(dishes):
            art_food.draw_dish(s, dish, False, r.x + 34 + i * 54, r.bottom - 82, 48)
        pygame.draw.rect(s, colour, (r.x, r.y, r.w, 30))
        text(s, name, 28, (255, 255, 255), (r.x + 12, r.y + 15), "midleft")
        who = self.name_of(owner) if owner else "Bot" if hirer else ""
        text(s, who, 25, (255, 255, 255), (r.right - 12, r.y + 15), "midright", 130)
        pygame.draw.rect(s, GOLD if mine else CHARCOAL, r, 4)
        y = r.bottom - 48
        if owner:
            if mine:
                self.button((r.x + 12, y, r.w - 24, 34), "Drop this section",
                            lambda: self.tell_host("claim", s=sid), GREY, 25)
            else:
                text(s, f"Run by {who}", 25, CREAM, (r.centerx, y + 17), "center", r.w - 20)
        elif hirer:
            if hirer == self.pid or l["mode"] == "shared":
                self.button((r.x + 12, y, r.w - 24, 34), f"Cancel bot (${D.BOT_WAGE} a day)",
                            lambda: self.tell_host("hire", s=sid), GREY, 25)
            else:
                text(s, f"Bot hired by {self.name_of(hirer)}", 25, CREAM, (r.centerx, y + 17), "center", r.w - 20)
        else:
            self.button((r.x + 12, y, 130, 34), "Take it", lambda: self.tell_host("claim", s=sid), GREEN, 25)
            self.button((r.x + 152, y, 130, 34), f"Bot ${D.BOT_WAGE}", lambda: self.tell_host("hire", s=sid), SLATE, 25,
                        self.funds(l) >= D.BOT_WAGE)

    def funds(self, l):
        """Money left to spend: wages of the bots already hired are spoken for."""
        shared = l["mode"] == "shared"
        have = l["bank"] if shared else l["wallets"].get(self.pid, 0)
        return have - D.BOT_WAGE * sum(shared or pid == self.pid for pid in l["bots"].values())

    def draw_team_upgrades(self, l):
        s = self.screen
        panel(s, (12, 510, 898, 200), width=2)
        text(s, "Upgrades", 28, CHARCOAL, (28, 530), "midleft")
        label = "Team bank" if l["mode"] == "shared" else "Your money"
        text(s, f"{label}: {money(self.funds(l))}", 28, GREEN, (892, 530), "midright")
        for i, (uid, (name, desc, costs)) in enumerate(D.UPGRADES.items()):
            x = 22 + i * 126
            pygame.draw.rect(s, (234, 226, 212), (x, 548, 120, 152), border_radius=6)
            for j, line in enumerate(wrap(name.replace("-", " "), 25, 108)[:2]):
                text(s, line, 25, CHARCOAL, (x + 60, 564 + j * 22), "center", 112)
            if is_touch():
                text(s, D.UPGRADE_SHORT.get(uid, "+1 spot"), 25, SLATE,
                     (x + 60, 626), "center", 114)
            else:
                for j, line in enumerate(wrap(desc, 18, 112)[:3]):
                    text(s, line, 18, INK, (x + 60, 608 + j * 15), "center", 114)
            level, cost = l["upgrades"].get(uid, 0), l["upgrade_costs"].get(uid)
            if cost is None:
                text(s, "Full", 25, GREEN, (x + 60, 678), "center")
            else:
                usable = uid not in D.MAX_SLOTS or l["mode"] == "shared" or any(
                    uid in D.SECTIONS[sid][1] for sid, pid in l["claims"].items() if pid == self.pid)
                for k in range(len(costs) if len(costs) > 1 and not is_touch() else 0):
                    pygame.draw.circle(s, GOLD if k < level else (200, 190, 170), (x + 52 + k * 16, 648), 5)
                self.button((x + 10, 660, 100, 30), f"${cost}",
                            lambda u=uid: self.tell_host("buy", u=u), GREEN, 25, usable and self.funds(l) >= cost)

    def draw_roster(self, l):
        s = self.screen
        panel(s, (922, 60, 346, 650), width=2)
        players = self.kitchen_info["players"]
        text(s, f"Players {len(players)} / 6", 28, CHARCOAL, (940, 82), "midleft")
        for i, p in enumerate(players):
            y = 100 + i * 34
            if p["pid"] == self.pid:
                pygame.draw.rect(s, (234, 226, 212), (930, y, 330, 30))
            text(s, p["name"], 27, INK if p["online"] else GREY, (940, y + 15), "midleft", 150)
            for k, sid in enumerate(sid for sid, pid in l["claims"].items() if pid == p["pid"]):
                pygame.draw.rect(s, D.SECTIONS[sid][3], (1102 + k * 14, y + 8, 10, 14))
            note = "Away" if not p["online"] else "" if l["mode"] == "shared" else money(l["wallets"].get(p["pid"], 0))
            text(s, note, 25, GREEN if p["online"] else GREY, (1252, y + 15), "midright")
        pygame.draw.line(s, CHARCOAL, (936, 312), (1254, 312), 2)
        free = self.is_boss and not self.kitchen_info["started"]
        text(s, "Money", 28, CHARCOAL, (940, 332), "midleft")
        for i, (mode, (name, _)) in enumerate(MODES.items()):
            r = pygame.Rect(936, 348 + i * 38, 318, 32)
            if free:
                self.button(r, name, lambda m=mode: self.tell_host("setup", mode=m, difficulty=l["difficulty"]),
                            GOLD if mode == l["mode"] else SLATE, 25)
            elif mode == l["mode"]:
                text(s, name, 28, INK, (940, 364), "midleft")
        y = 478 if free else 390
        for j, line in enumerate(wrap(MODES[l["mode"]][1], 20, 310)):
            text(s, line, 20, INK, (940, y + j * 20), "midleft")
        if free:
            for i, (d, c) in enumerate(DIFFICULTY.items()):
                self.button((936 + (0, 96, 222)[i], 512, (90, 120, 96)[i], 32), d.capitalize(),
                            lambda d=d: self.tell_host("setup", mode=l["mode"], difficulty=d),
                            GOLD if d == l["difficulty"] else SLATE, 25)
        else:
            text(s, f"Pace: {l['difficulty'].capitalize()}", 28, INK, (940, 528), "midleft")
        mine = [sid for sid, pid in l["claims"].items() if pid == self.pid]
        open_now = len(l["claims"]) + len(l["bots"])
        if not mine:
            hint = "Take a section to cook today."
        elif len(mine) == 1:
            hint = "Add sections to earn more, if you can keep up."
        else:
            hint = f"{len(mine)} sections: more profit, but harder to keep up!"
        for j, line in enumerate(wrap(hint, 25, 310)):
            text(s, line, 25, SLATE, (940, 562 + j * 22), "midleft")
        if l["mode"] != "versus" and open_now:
            text(s, f"Team goal ${l['target']}", 28, GREEN, (940, 622), "midleft")
        if self.is_boss:
            self.button((936, 646, 318, 50), "Open the doors", lambda: self.tell_host("start"), GREEN, 30, open_now > 0)
        else:
            text(s, f"{self.name_of(self.kitchen_info['boss'])} opens the doors", 28, INK, (1095, 670), "center", 310)

    # ------------------------------------------------------------- play view
    def mark_dish(self, o, r):
        """Fade dishes other people cook and stripe each with its section's colour."""
        r = pygame.Rect(r)
        if not self.is_mine(o):
            veil = pygame.Surface(r.size, pygame.SRCALPHA)
            veil.fill((*CREAM, 165))
            self.screen.blit(veil, r)
        pygame.draw.rect(self.screen, D.SECTIONS[D.SECTION_OF[o.recipe]][3], (r.x, r.y + 2, 4, r.h - 4))

    def draw_crew(self, g):
        """Who is cooking what and how much each has made, along the counter front."""
        s = self.screen
        n = len(g.workers)
        w = min(208, (D.W - 24) // max(1, n) - 4)
        for i, k in enumerate(sorted(g.workers, key=lambda k: -k["earned"]) if g.mode != "shared" else g.workers):
            tall = 30 if is_touch() else 23
            r = pygame.Rect(12 + i * (w + 4), KITCHEN_Y - 2 - tall, w, tall)
            me = k["id"] == self.pid
            pygame.draw.rect(s, CREAM if me else CHARCOAL, r, border_radius=4)
            for j, sid in enumerate(k["sections"]):
                pygame.draw.rect(s, D.SECTIONS[sid][3], (r.x + 5 + j * 9, r.y + 5, 7, 13))
            x = r.x + 10 + len(k["sections"]) * 9
            name = self.name_of(k["id"])
            if name == "Bot":
                name = f"{D.SECTIONS[k['sections'][0]][0]} bot"
            elif k["bot"]:
                name += " (bot)"
            col = INK if me else CREAM
            amount = text(s, money(k["earned"]), 21, (RED if k["earned"] < 0 else GREEN) if me else GOLD, (r.right - 6, r.centery), "midright")
            text(s, name, 21, col, (x, r.centery), "midleft", amount.x - x - 4)
        for name, rect in D.STATION_RECTS.items():      # stations run by other people are dimmed
            if name in g.open_stations and name not in g.my_stations:
                s.fill((160, 160, 164), rect, pygame.BLEND_RGB_MULT)

    def draw_net_hud(self, g):
        s, cy = self.screen, D.HUD_H // 2
        bar = pygame.Rect(570, 9, 300, 28)
        pygame.draw.rect(s, (24, 25, 29), bar, border_radius=6)
        if g.mode == "versus":
            best = max(g.workers, key=lambda k: k["earned"])
            lead = "You are in the lead" if best["id"] == self.pid else f"{self.name_of(best['id'])} leads"
            text(s, f"{lead}: {money(best['earned'])}", 25, (255, 255, 255), bar.center, "center", 290)
        else:
            frac = max(0, min(1, g.earned / max(1, g.target)))
            if frac > 0.04:
                pygame.draw.rect(s, GREEN if g.goal_met else SLATE, (bar.x, bar.y, int(bar.w * frac), bar.h),
                                 border_radius=6)
            text(s, f"Team {money(g.earned)} / ${g.target}", 25, (255, 255, 255), bar.center, "center")
        text(s, f"You {money(g.my_earned)}", 26, GOLD, (884, cy), "midleft", 110)
        self.draw_hud_buttons("Menu")
        self.draw_notice(76)

    def draw_net_menu(self):
        s = self.screen
        shade(s)
        panel(s, (440, 130, 400, 410))
        text(s, "The kitchen keeps going!", 30, CHARCOAL, (640, 176), "center")
        self.draw_menu_rows(214, (("Back to work", lambda: self.go("play"), GREEN),
                                  ("Leave kitchen", self.leave_kitchen, GREY)))
        lines = ("If you leave, the kitchen", "closes for everyone") if self.hosting else \
            ("If you leave, a bot", "fills in for you")
        for i, line in enumerate(lines):
            text(s, line, 25, INK, (640, 490 + i * 24), "center")

    # --------------------------------------------------------------- results
    def draw_standings(self):
        s, r = self.screen, self.net_results
        art_scene.draw_background(s, self.t, 1.0)
        shade(s)
        panel(s, (150, 60, 980, 600))
        versus = r["mode"] == "versus"
        if versus:
            head = "It's a draw!" if r["winner"] is None else \
                "You win the day!" if r["winner"] == self.pid else f"{self.name_of(r['winner'])} wins the day!"
            good = r["winner"] in (None, self.pid)
        else:
            head, good = ("Team goal reached!", True) if r["goal_met"] else ("Short of the team goal", False)
        text(s, head, 50, GREEN if good else RED, (640, 106), "center", 900)
        sub = f"Day {r['day']}   Together you earned {money(r['earned'])}"
        text(s, sub + ("" if versus else f" of ${r['target']}"), 28, INK, (640, 146), "center")
        heads = (("Served", 500), ("Sales", 600), ("Tips", 690), ("Costs", 790), ("Today", 910), ("Week", 1050))
        for name, x in heads:
            if not (r["mode"] == "shared" and name == "Week"):
                text(s, name, 25, SLATE, (x, 192), "midright")
        for i, row in enumerate(r["rows"]):
            y = 212 + i * 56
            if row["pid"] == self.pid:
                pygame.draw.rect(s, (234, 226, 212), (174, y, 932, 50), border_radius=6)
            text(s, f"{i + 1}", 36, GOLD if i == 0 else GREY, (196, y + 25), "center")
            text(s, row["name"], 30, INK, (220, y + 16), "midleft", 190)
            names = ", ".join([D.SECTIONS[x][0] for x in row["sections"]] + [D.SECTIONS[x][0] + " bot" for x in row["bots"]])
            text(s, names, 18, SLATE, (220, y + 39), "midleft", 230)
            for v, x in ((str(row["served"]), 500), (f"${row['revenue']}", 600), (f"${row['tips']}", 690),
                         (f"-${row['supplies'] + row['wages']}", 790)):
                text(s, v, 27, INK, (x, y + 25), "midright")
            text(s, money(row["profit"]), 32, GREEN if row["profit"] >= 0 else RED, (910, y + 25), "midright")
            if r["mode"] != "shared":
                text(s, money(row["week"]), 27, INK, (1050, y + 25), "midright")
        if r["mode"] == "shared":
            text(s, f"Team bank {money(r['bank'])}", 32, GREEN, (640, 568), "center")
        elif not versus and not r["goal_met"]:
            text(s, "You keep your profit. Try the day again.", 25, INK, (640, 568), "center")
        if self.is_boss:
            self.button((400, 592, 230, 48), "Next day" if r["next_day"] else "Try again",
                        lambda: self.tell_host("lobby"), GREEN)
            self.button((650, 592, 230, 48), "New week", lambda: self.tell_host("restart"), GREY)
        else:
            text(s, f"Waiting for {self.name_of(self.kitchen_info['boss'])}", 28, INK, (640, 616), "center")
        self.draw_notice()
