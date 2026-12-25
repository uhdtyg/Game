"""Window, screens, input and HUD. Game rules live in sim.py, drawing in art_*.py."""
import os
import sys

import pygame

from . import art_food, art_scene, data as D, pixel, sim
from .multi import Multiplayer
from .sound import Sound
from .ui import (CHARCOAL, CREAM, GOLD, GREEN, GREY, INK, KITCHEN_Y, RED, SLATE,
                 font, hit, is_touch, money, panel, set_touch, shade, text, wrap)

SAVE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save.json")

WEB = sys.platform == "emscripten"      # running inside a browser page, see web/

class App(Multiplayer):
    def __init__(self):
        pygame.mixer.pre_init(22050, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption(D.TITLE)
        try:
            if WEB:                     # the page scales the canvas itself
                raise pygame.error("no SCALED")
            self.screen = pygame.display.set_mode((D.W, D.H), pygame.SCALED | pygame.RESIZABLE)
        except pygame.error:
            self.screen = pygame.display.set_mode((D.W, D.H))
        self.clock = pygame.time.Clock()
        self.sound = Sound()
        self.sound.start_music()
        self.progress = sim.load_progress(SAVE_PATH)
        self.game = None
        self.state = "title"
        self.back_to = "title"      # where the recipe book returns to
        self.t = 0.0
        self.mouse = (0, 0)
        self.buttons = []           # (rect, callback), rebuilt every frame
        self.popups = []            # [text, x, y, good, age]
        self.confirm_new = False
        self.bubbles = {}           # finished order bubbles by content
        self.layers_for = None      # game the cached play_layers pictures belong to
        self.running = True
        self.recipe_page = 0
        self.focus = None           # customer last tapped; on touch screens their ingredients are outlined
        self.init_multiplayer()
        self.warm = self.warm_list()
        self.set_icon()

    @staticmethod
    def warm_list():
        """Icons used in play. Drawing one the first time is slow, so menus do a few per frame."""
        cv = pygame.Surface((160, 160))
        jobs = []
        for ing, v in D.INGREDIENTS.items():
            states = ("raw", "cooked", "burnt") if v[1] else ("raw",)
            jobs.append(lambda i=ing: art_food.draw_ingredient(cv, i, "raw", 80, 80, 34))
            jobs.append(lambda i=ing, st=states[-1 if len(states) == 1 else 1]:
                        art_food.draw_ingredient(cv, i, st, 80, 80, 25))
            if v[1]:
                r = pygame.Rect(D.slot_rect(v[1], 0))
                size = min(r.w, r.h - 14) - 4
                jobs += [lambda i=ing, st=st, z=z: art_food.draw_ingredient(cv, i, st, 80, 80, z)
                         for st in states for z in (size, 58)]
        for r, v in D.RECIPES.items():
            jobs += [lambda r=r, gf=gf, z=z: art_food.draw_dish(cv, r, gf, 80, 80, z)
                     for gf in ((False, True) if v[4] else (False,)) for z in (36, 84)]
        return jobs

    def set_icon(self):
        icon = pygame.Surface((64, 64), pygame.SRCALPHA)
        art_food.draw_dish(icon, "fish_chips", False, 32, 32, 62)
        pygame.display.set_icon(icon)

    # ------------------------------------------------------------- main loop
    def run(self):
        while self.running:
            self.step(self.clock.tick(D.FPS) / 1000)
        pygame.quit()

    def step(self, dt):
        for ev in pygame.event.get():
            self.handle(ev)
        self.mouse = (-99, -99) if is_touch() else pygame.mouse.get_pos()   # a finger does not hover
        self.update(min(dt, 0.1))
        self.draw()
        pygame.display.flip()

    def handle(self, ev):
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type == pygame.WINDOWFOCUSLOST and self.state == "play" and not self.net:
            self.state = "pause"
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = ev.pos
            if getattr(ev, "touch", False) != is_touch():
                set_touch(not is_touch())
                self.layers_for = None
            if ev.button == 1:
                self.click(ev.pos)
            elif ev.button == 3 and self.state == "play":
                self.game.cancel()
        elif ev.type == pygame.KEYDOWN:
            self.key(ev.key)

    def key(self, k):
        if k == pygame.K_m:
            self.sound.set_muted(not self.sound.muted)
        elif k == pygame.K_F11 and not WEB:
            pygame.display.toggle_fullscreen()
        elif k == pygame.K_ESCAPE:
            if self.state in ("play", "pause"):
                self.state = "pause" if self.state == "play" else "play"
            elif self.state == "recipes":
                self.state = self.back_to
            elif self.state == "help":
                self.state = "title"
            elif self.state in ("intro", "shop", "hostinfo"):
                self.state = "title"
        elif self.state == "play":
            if k in (pygame.K_r, pygame.K_TAB):
                self.open_recipes("play")
            elif k == pygame.K_SPACE:
                self.game.cancel()
            elif k == pygame.K_x:
                self.game.click_trash()
            elif pygame.K_1 <= k <= pygame.K_4:
                self.game.click_board(k - pygame.K_1)
        elif self.state == "recipes" and k in (pygame.K_r, pygame.K_TAB):
            self.state = self.back_to

    def click(self, pos):
        for grow in (0, 14) if is_touch() else (0,):        # fingers may land just beside a button
            for rect, fn in reversed(self.buttons):
                if hit(rect.inflate(grow, grow), pos):
                    self.sound.play("click")
                    fn()
                    self.buttons = []
                    return
        if self.state == "play":
            self.play_click(pos)

    def play_click(self, pos):
        g = self.game
        for i in range(4):
            c = g.customers[i]
            if c and (hit(D.customer_rect(i), pos) or hit(self.bubble(i, c), pos)):
                self.focus = c.id
                return g.click_customer(i)
        for name, slots in g.stations.items():
            for i in range(len(slots)):
                if hit(D.slot_rect(name, i), pos):
                    return g.click_slot(name, i)
        for i, r in enumerate(D.BOARD_RECTS):
            if hit(r, pos):
                return g.click_board(i)
        for ing, r in self.bin_rects(g).items():
            if hit(r, pos):
                return g.click_bin(ing)
        if hit(D.TRASH_RECT, pos):
            g.click_trash()

    # ------------------------------------------------------------ navigation
    def go(self, state):
        self.state = state

    def open_recipes(self, back):
        self.back_to = back
        self.state = "recipes"

    def new_game(self, difficulty):
        self.progress = sim.load_progress("")       # a fresh one
        self.progress["difficulty"] = difficulty
        self.confirm_new = False
        self.save()
        self.state = "help"

    def save(self):
        try:
            sim.save_progress(SAVE_PATH, self.progress)
        except OSError:
            pass                                    # read-only folder: play on unsaved

    def start_day(self):
        p = self.progress
        self.game = sim.Game(day=p["day"], money=p["money"], upgrades=dict(p["upgrades"]),
                             difficulty=p["difficulty"])
        self.popups = []
        self.state = "play"
        self.sound.play("day_start")

    def finish_day(self):
        g, p = self.game, self.progress
        self.state = "results"
        self.sound.play("day_win" if g.goal_met else "day_lose")
        p["money"] = max(p["money"], g.money)       # takings are kept even when the day must be replayed
        if g.goal_met:
            p["best_day"] = max(p["best_day"], g.day)
            p["day"] = g.day + 1
        self.save()

    def buy(self, uid):
        ok = sim.buy_upgrade(self.progress, uid)
        self.sound.play("cash" if ok else "error")
        if ok:
            self.save()

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        if self.state != "play" and self.warm:
            self.warm.pop()()
        if self.net:
            self.update_multiplayer(dt)
        elif self.state == "play":
            g = self.game
            self.run_game(dt)
            if g.phase == "over" and not self.popups:
                self.finish_day()

    def run_game(self, dt):
        g = self.game
        g.update(dt)
        for ev in g.events:
            if ev[0] == "sound":
                self.sound.play(ev[1])
            elif ev[0] == "popup":
                self.popups.append([ev[1], ev[2], ev[3], ev[4], 0.0])
        g.events.clear()
        for p in self.popups:
            p[4] += dt
        self.popups = [p for p in self.popups if p[4] < 1.6]

    # --------------------------------------------------------------- widgets
    def button(self, rect, label, fn, color=SLATE, size=30, enabled=True):
        r = pygame.Rect(rect)
        over = enabled and r.collidepoint(self.mouse)
        c = color if enabled else GREY
        if over:
            c = tuple(min(255, v + 24) for v in c)
        dark = tuple(int(v * 0.68) for v in c)
        pygame.draw.rect(self.screen, dark, r.move(0, 4), border_radius=6)
        pygame.draw.rect(self.screen, c, r, border_radius=6)
        text(self.screen, label, size, (255, 255, 255), r.center, "center", r.w - 8)
        if enabled:
            self.buttons.append((r, fn))

    # ------------------------------------------------------------------ draw
    def draw(self):
        self.buttons = []
        getattr(self, "draw_" + self.state)()
        pixel.snap_frame(self.screen)

    def draw_title(self):
        s, p = self.screen, self.progress
        art_scene.draw_title_exterior(s, self.t)
        started = p["day"] > 1 or p["money"] > 0
        if self.confirm_new:
            rows = [(d.capitalize(), lambda d=d: self.new_game(d), c)
                    for d, c in (("easy", GREEN), ("normal", SLATE), ("hard", RED))]
            rows.append(("Back", lambda: setattr(self, "confirm_new", False), GREY))
            head = "Start over? Your save is replaced" if started else "Choose a pace"
        else:
            rows = [("Play together", self.open_multiplayer, GOLD)]
            if started:
                rows.append((f"Continue alone - Day {p['day']}", lambda: self.go("intro"), GREEN))
            rows += [("New solo game" if started else "Play alone", lambda: setattr(self, "confirm_new", True),
                      SLATE if started else GREEN),
                     ("How to play", lambda: self.go("help"), SLATE)]
            if not WEB:
                rows.append(("Quit", lambda: setattr(self, "running", False), GREY))
            head = None
        top = 40 if head else 14
        y = 680 - top - len(rows) * 56 - 8
        panel(s, (440, y, 400, top + len(rows) * 56 + 6))
        if head:
            text(s, head, 27, CHARCOAL, (640, y + 22), "center", 370)
        for i, (label, fn, c) in enumerate(rows):
            self.button((480, y + top + i * 56, 320, 44), label, fn, c)
        text(s, "Unofficial fan game." + ("" if is_touch() else " M mutes." if WEB else " M mutes, F11 full screen."), 18, (255, 255, 255), (640, 700), "center")

    def draw_help(self):
        s = self.screen
        art_scene.draw_background(s, self.t, 0.2)
        shade(s)
        panel(s, (190, 50, 900, 620))
        text(s, "How to play", 50, CHARCOAL, (640, 92), "center")
        steps = [
            ("fish_chips", "Customers order at the counter. The bubble shows each dish and what goes in it."),
            ("burger", "Click an ingredient, then a free spot on the fryer, grill, oven, pot or coffee machine."),
            ("souvlaki", "Green bar means ready. Grab it before it burns and click a tray. Cold food goes straight on."),
            ("hawaiian", "Pizza: build it on a tray, click the tray, then the oven. Baked, it goes on an empty tray."),
            ("greek_salad", "Finished dishes glow green. Click the tray, then the customer. Be quick for tips."),
        ]
        for i, (dish, line) in enumerate(steps):
            y = 168 + i * 78
            art_food.draw_dish(s, dish, False, 262, y, 68)
            lines = wrap(line.replace("Click", "Tap").replace("click", "tap") if is_touch() else line, 25, 720)
            for j, l in enumerate(lines):
                text(s, l, 25, INK, (322, y + (j - len(lines) / 2) * 26 + 13), "midleft")
        text(s, "Tap an order to see which ingredients it needs." if is_touch() else
             "Right click or Space: put down    X: bin it    1-4: trays    R: recipes    Esc: pause", 20, SLATE, (640, 560), "center")
        self.button((490, 592, 300, 52), "Got it", lambda: self.go("intro"), GREEN)

    def draw_intro(self):
        s, day = self.screen, self.progress["day"]
        art_scene.draw_background(s, self.t, 0.0)
        shade(s)
        panel(s, (240, 60, 800, 600))
        text(s, f"Day {day} - {D.DAY_NAMES[(day - 1) % 7]}", 54, CHARCOAL, (640, 108), "center")
        target = sim.Game(day=day, difficulty=self.progress["difficulty"]).target
        text(s, f"Earn ${target} today, after ingredient costs", 30, INK, (640, 152), "center")
        new = [r for r, v in D.RECIPES.items() if v[3] == day]
        text(s, "New on the menu" if new else "Today's menu favourites", 32, SLATE, (640, 206), "center")
        show = new or D.unlocked_recipes(day)[-3:]
        step = 780 // len(show)
        for i, r in enumerate(show):
            cx = 250 + step * i + step // 2
            art_food.draw_dish(s, r, False, cx, 306, 150)
            text(s, D.RECIPES[r][0], 28, INK, (cx, 402), "center", step - 12)
            text(s, f"${D.RECIPES[r][1]}", 26, GREEN, (cx, 428), "center")
            comps = D.components_for(r)
            for j, c in enumerate(comps):
                x = cx + (j - (len(comps) - 1) / 2) * min(50, (step - 8) // len(comps))
                state = "cooked" if D.INGREDIENTS[c][1] else "raw"
                art_food.draw_ingredient(s, c, state, x, 472, 42)
        if day == D.GF_UNLOCK_DAY:
            text(s, f"Some pizzas are now ordered gluten free: use the GF base (+${D.GF_EXTRA}).", 25, GREEN,
                 (640, 528), "center")
        self.button((270, 584, 220, 52), "Recipes", lambda: self.open_recipes("intro"))
        self.button((510, 584, 260, 52), "Open the doors", self.start_day, GREEN)
        self.button((790, 584, 220, 52), "Upgrades", lambda: self.go("shop"), GOLD)

    def draw_recipes(self):
        s = self.screen
        s.fill((214, 212, 208))
        text(s, "Recipe book", 50, CHARCOAL, (640, 40), "center")
        if self.net:
            day = self.game.day if self.game else 1
            unlock = {r: D.TEAM_UNLOCK.get(r, 1) for r in D.RECIPES}
        else:
            day, unlock = self.progress["day"], {r: v[3] for r, v in D.RECIPES.items()}
        sections = list(D.SECTIONS)[self.recipe_page * 3:][:3]
        for i, r in enumerate(r for sid in sections for r in D.SECTIONS[sid][2]):
            name, price, _, _, pizza = D.RECIPES[r]
            x, y = 24 + (i % 2) * 622, 76 + (i // 2) * 112
            sec = D.SECTIONS[D.SECTION_OF[r]]
            panel(s, (x, y, 610, 104), CREAM if unlock[r] <= day else (208, 212, 214), width=2)
            pygame.draw.rect(s, sec[3], (x + 2, y + 2, 8, 100))
            if unlock[r] > day:
                text(s, f"{sec[0]}: unlocks on day {unlock[r]}", 28, GREY, (x + 305, y + 52), "center")
                continue
            art_food.draw_dish(s, r, False, x + 56, y + 52, 90)
            text(s, name, 28, INK, (x + 112, y + 10))
            text(s, f"${price}", 28, GREEN, (x + 596, y + 10), "topright")
            for j, c in enumerate(D.components_for(r)):
                cx = x + 150 + j * 104
                art_food.draw_ingredient(s, c, "cooked" if D.INGREDIENTS[c][1] else "raw", cx, y + 54, 38)
                station = D.INGREDIENTS[c][1]
                text(s, D.INGREDIENTS[c][0], 18, INK, (cx, y + (86 if is_touch() else 80)), "center", 98)
                if station and not is_touch():
                    text(s, station, 17, RED, (cx, y + 94), "center")
            if pizza:
                text(s, "then bake", 18, RED, (x + 520, y + 24) if is_touch() else (x + 596, y + 88), "midright")
        for i in (0, 1):
            names = ", ".join(D.SECTIONS[x][0] for x in list(D.SECTIONS)[i * 3:][:3])
            self.button((24 + i * 772, 654, 460, 44), names, lambda i=i: setattr(self, "recipe_page", i),
                        GOLD if i == self.recipe_page else SLATE, 25)
        self.button((520, 654, 240, 44), "Close", lambda: self.go(self.back_to), GREEN)

    def draw_shop(self):
        s, p = self.screen, self.progress
        art_scene.draw_background(s, self.t, 0.0)
        shade(s)
        panel(s, (200, 60, 880, 600))
        text(s, "Upgrades", 50, CHARCOAL, (640, 102), "center")
        text(s, f"Bank: ${p['money']}", 32, GREEN, (640, 142), "center")
        for i, (uid, (name, desc, costs)) in enumerate(D.UPGRADES.items()):
            x, y = 226 + (i % 2) * 420, 168 + (i // 2) * 102
            pygame.draw.rect(s, (234, 226, 212), (x, y, 408, 94), border_radius=6)
            text(s, name, 30, CHARCOAL, (x + 16, y + 10))
            text(s, {"speed": "Cooks 15% faster", "patience": "Waits 15% longer"}.get(uid, "+1 cooking spot")
                 if is_touch() else desc, 20, INK, (x + 16, y + 38))
            level = p["upgrades"].get(uid, 0)
            for k in range(len(costs)):
                pygame.draw.circle(s, GOLD if k < level else (200, 190, 170), (x + 26 + k * 24, y + 72), 8)
            cost = sim.upgrade_cost(p, uid)
            if cost is None:
                text(s, "Fully upgraded", 24, GREEN, (x + 392, y + 68), "midright")
            else:
                self.button((x + 268, y + 44, 124, 40), f"${cost}", lambda u=uid: self.buy(u), GREEN, 28,
                            p["money"] >= cost)
        self.button((490, 588, 300, 50), "Done", lambda: self.go("intro"))

    # ------------------------------------------------------------- play view
    def draw_play(self):
        s, g, m = self.screen, self.game, self.mouse
        active = self.state == "play"
        length = g.length if self.net else g.config["length"]
        room, kitchen = self.play_layers(g, max(0.0, min(1.0, 1 - g.time_left / length)))
        s.blit(room, (0, 0), (0, 0, D.W, KITCHEN_Y))
        s.set_clip((0, 0, D.W, KITCHEN_Y))
        art_scene.draw_staff(s, self.t, any(slot.item for slots in g.stations.values() for slot in slots))
        for i, c in enumerate(g.customers):
            if c:
                art_scene.draw_customer(s, c.look, D.CUSTOMER_X[i], D.COUNTER_Y + 8, c.mood, c.state, self.t)
        art_scene.draw_counter(s)
        s.set_clip(None)
        s.blit(kitchen, (0, KITCHEN_Y))

        wanted = set()          # ingredients of the order under the mouse get outlined
        for i, c in enumerate(g.customers):
            if c and c.state == "waiting":
                over = hit(self.bubble(i, c), m) or hit(D.customer_rect(i), m)
                if over or is_touch() and self.focus == c.id:
                    wanted |= {x for o in c.order if not o.done and self.is_mine(o) for x in o.components}
                self.draw_bubble(i, c, over and (g.hand is not None or g.hand_board is not None))

        for name, slots in g.stations.items():
            if self.net and name not in g.open_stations:
                continue
            if any(slot.item for slot in slots):
                art_scene.draw_station(s, name, slots, self.t, len(slots))
            for i, slot in enumerate(slots):
                r = pygame.Rect(D.slot_rect(name, i))
                if slot.item:
                    art_food.draw_item(s, slot.item, r.centerx, r.centery - 6, min(r.w, r.h - 14) - 4)
            art_scene.draw_station_fg(s, name, slots, self.t)
            for i, slot in enumerate(slots):
                r = pygame.Rect(D.slot_rect(name, i))
                if slot.item:
                    self.draw_cook_bar(r, slot.progress)
                if active and r.collidepoint(m) and self.may_use(name) or self.can_cook(name, slot):
                    pygame.draw.rect(s, GOLD, r, 3, border_radius=6)

        if hit(D.TRASH_RECT, m):
            s.set_clip(D.TRASH_RECT)            # the open lid must not sit on top of the closed one
            art_scene.draw_background(s, self.t, 0)
            art_scene.draw_trash(s, True)
            s.set_clip(None)
        for i, b in enumerate(g.boards):
            r = pygame.Rect(D.BOARD_RECTS[i])
            match = g.board_match(i)
            if r.collidepoint(m) or g.hand is not None:
                art_scene.draw_board(s, i, True)
            if g.hand_board != i or is_touch():
                art_food.draw_board_items(s, b.items, r)
            if match:
                pygame.draw.rect(s, GREEN, r, 4, border_radius=6)
                tag_h = 28 if is_touch() else 17
                label = D.RECIPES[match[0]][0] + (" (GF)" if match[1] else "")
                tag = pygame.Rect(r.x + 6, r.bottom - 3 - tag_h, font(19).size(label)[0] + 12, tag_h)
                pygame.draw.rect(s, GREEN, tag, border_radius=6)
                text(s, label, 19, (255, 255, 255), tag.center, "center")
            if g.hand_board == i and is_touch():
                pygame.draw.rect(s, GOLD, r, 6, border_radius=6)

        held = g.hand.kind if is_touch() and g.hand and g.hand.state == "raw" else None
        for ing, r in self.bin_rects(g).items():
            if ing in g.unlocked:
                if hit(r, m) or ing == held:
                    self.draw_ingredient_bin(s, ing, r, True)
                if ing == held:
                    pygame.draw.rect(s, GOLD, r, 5, border_radius=4)
                if ing in wanted:
                    pygame.draw.rect(s, GREEN, r, 3, border_radius=4)

        if self.net:
            self.draw_crew(g)
        self.draw_hud(g)
        for txt, x, y, good, age in self.popups:
            w = font(25).size(txt)[0] + 20
            if is_touch() and y > 600:
                x, y = D.W // 2, 596
            cx = max(w // 2 + 6, min(D.W - w // 2 - 6, x))
            r = pygame.Rect(0, 0, w, 28)
            r.center = (cx, max(66, y - age * 24))
            pygame.draw.rect(s, GREEN if good else RED, r, border_radius=4)
            text(s, txt, 25, (255, 255, 255), r.center, "center")

        if active and not is_touch():
            if g.hand:
                art_food.draw_item(s, g.hand, m[0] + 14, m[1] + 14, 58)
            elif g.hand_board is not None:
                match = g.board_match(g.hand_board)
                if match:
                    art_food.draw_dish(s, match[0], match[1], m[0] + 12, m[1] + 12, 84)
                else:
                    art_food.draw_board_items(s, g.boards[g.hand_board].items, (m[0] - 90, m[1] - 30, 200, 70))

    @staticmethod
    def bin_rects(g):
        """Where the ingredients are. On touch screens only the usable ones are shown, as big as fits."""
        if not is_touch():
            return D.BIN_RECTS
        names = [i for i in D.ING_ORDER if i in g.unlocked]
        rows = 1 if len(names) <= 10 else 2
        cols = -(-len(names) // rows)
        w, h = min(170, 1256 // cols), 112 // rows
        left = (D.W - cols * w) // 2
        return {ing: (left + i % cols * w, 602 + i // cols * (h + 2), w - 4, h) for i, ing in enumerate(names)}

    def draw_ingredient_bin(self, s, ing, rect, hover):
        x, y, w, h = rect
        art_scene.draw_bin(s, rect, hover, False)
        name = D.INGREDIENTS[ing][0]
        if is_touch() and h < 100:
            wide = w - 62
            lines = wrap(name, 18, wide)
            if all(font(18).size(l)[0] <= wide for l in lines) and len(lines) < 3:
                art_food.draw_ingredient(s, ing, "raw", x + 28, y + h // 2, 46)
                for j, l in enumerate(lines):
                    text(s, l, 18, INK, (x + 54, y + h // 2 + (j - (len(lines) - 1) / 2) * 22), "midleft")
            else:
                art_food.draw_ingredient(s, ing, "raw", x + w // 2, y + h // 2, 48)
            return
        art_food.draw_ingredient(s, ing, "raw", x + w // 2, y + (42 if is_touch() else 20), 70 if is_touch() else 34)
        text(s, name, 18, INK, (x + w // 2, y + h - (18 if is_touch() else 11)), "center", w - 4)

    def play_layers(self, g, day_progress):
        """(room, kitchen) pictures. The kitchen never changes within a day; the view
        outside only drifts, so it is redrawn a few times a second."""
        if self.layers_for is not g:
            self.layers_for = g
            self.room = pygame.Surface((D.W, D.H)).convert()
            self.room_time = None
            full = pygame.Surface((D.W, D.H)).convert()
            art_scene.draw_background(full, self.t, day_progress)
            art_scene.draw_counter(full)
            for name, slots in g.stations.items():
                art_scene.draw_station(full, name, [], self.t, len(slots),
                                       closed=bool(self.net) and name not in g.open_stations)
            art_scene.draw_trash(full, False)
            for i in range(len(g.boards)):
                art_scene.draw_board(full, i, False)
            for ing, r in self.bin_rects(g).items():
                if ing in g.unlocked:
                    self.draw_ingredient_bin(full, ing, r, False)
                else:
                    art_scene.draw_bin(full, r, False, True)
            self.kitchen = full.subsurface((0, KITCHEN_Y, D.W, D.H - KITCHEN_Y)).copy()
        if self.room_time is None or self.t - self.room_time >= 0.05:
            self.room_time = self.t
            art_scene.draw_background(self.room, self.t, day_progress)
        return self.room, self.kitchen

    def can_cook(self, name, slot):
        g = self.game
        if slot.item or not self.may_use(name):
            return False
        if g.hand:
            return g.hand.state == "raw" and D.INGREDIENTS.get(g.hand.kind, (0, None))[1] == name
        if g.hand_board is not None and name == "oven":
            kinds = [i.kind for i in g.boards[g.hand_board].items]
            return len(kinds) > 1 and any(k in D.DOUGHS for k in kinds)
        return False

    def draw_cook_bar(self, r, p):
        s = self.screen
        bar = pygame.Rect(r.x + 5, r.bottom - 13, r.w - 10, 9)
        pygame.draw.rect(s, (40, 40, 44), bar, border_radius=4)
        if p < 1:
            frac, col = p, GOLD
        elif p < D.BURN_FACTOR:                 # drains towards burnt
            frac = 1 - (p - 1) / (D.BURN_FACTOR - 1)
            col = GREEN if frac > 0.4 or int(self.t * 6) % 2 else RED
        else:
            frac, col = 1, (90, 30, 24)
        w = int((bar.w - 2) * frac)
        if w > 0:
            pygame.draw.rect(s, col, (bar.x + 1, bar.y + 1, w, 7), border_radius=3)

    @staticmethod
    def bubble(i, c):
        x, y, w, _ = D.bubble_rect(i)
        if is_touch():
            return x - 26, y - 6, 200, 18 + 64 * len(c.order)
        return x, y, w, 23 + 53 * len(c.order)

    def draw_bubble(self, i, c, over):
        """The order; its picture is kept, as only the patience bar changes between frames."""
        x, y, w, h = self.bubble(i, c)
        key = (over, is_touch(), *((o.recipe, o.gf, o.done, self.is_mine(o)) for o in c.order))
        img = self.bubbles.get(key)
        if img is None:
            if len(self.bubbles) > 60:
                self.bubbles.clear()
            img = pygame.Surface((w + 28, h + 20), pygame.SRCALPHA)
            screen, self.screen = self.screen, img
            self.paint_bubble(c, over, (14, 2, w, h))
            self.screen = screen
            img.set_alpha(255, pygame.RLEACCEL)     # quick to draw where solid or empty
            self.bubbles[key] = img
        self.screen.blit(img, (x - 14, y - 2))
        bar = pygame.Rect(x + 8, y + h - 12, w - 16, 7)
        pygame.draw.rect(self.screen, (214, 206, 190), bar, border_radius=3)
        col = GREEN if c.mood > 0.5 else GOLD if c.mood > 0.25 else RED
        pygame.draw.rect(self.screen, col, (bar.x, bar.y, max(3, int(bar.w * c.mood)), 7), border_radius=3)

    def paint_bubble(self, c, over, rect):
        s = self.screen
        x, y, w, h = rect
        pygame.draw.polygon(s, CREAM, [(x + 4, y + h - 32), (x + 4, y + h - 12), (x - 12, y + h - 8)])
        panel(s, (x, y, w, h), CREAM, GREEN if over else CHARCOAL, 6, 4 if over else 2)
        big = is_touch()
        for j, o in enumerate(c.order):
            oy = y + 4 + j * (64 if big else 53)
            art_food.draw_dish(s, o.recipe, o.gf, x + (28 if big else 25), oy + (42 if big else 34), 42 if big else 36)
            name = D.RECIPES[o.recipe][0] + (" GF" if o.gf else "")
            text(s, name, 19, GREEN if o.done else INK, (x + 8, oy), max_w=w - 16)
            if o.done:
                text(s, "Served!", 22, GREEN, (x + 56 if big else x + 48, oy + (32 if big else 24)))
            else:
                for k, comp in enumerate(o.components):
                    state = "cooked" if D.INGREDIENTS[comp][1] else "raw"
                    art_food.draw_ingredient(s, comp, state, x + (68 + k * 35 if big else 62 + k * 26), oy + (42 if big else 34),
                                             34 if big else 25)
            if self.net and not o.done:
                self.mark_dish(o, (x + 2, oy, w - 4, 62 if big else 52))

    def draw_hud(self, g):
        s = self.screen
        pygame.draw.rect(s, CHARCOAL, (0, 0, D.W, D.HUD_H))
        cy = D.HUD_H // 2
        text(s, f"Day {g.day}  {D.DAY_NAMES[(g.day - 1) % 7]}", 28, CREAM, (16, cy), "midleft")
        if g.phase == "open":
            left = int(g.time_left)
            clock = f"Closing in {left // 60}:{left % 60:02d}"
        else:
            clock = "Doors closed - last orders"
        text(s, clock, 28, CREAM if g.time_left > 20 else GOLD, (290, cy), "midleft")
        if self.net:
            return self.draw_net_hud(g)
        bar = pygame.Rect(570, 9, 300, 28)
        pygame.draw.rect(s, (24, 25, 29), bar, border_radius=6)
        frac = max(0, min(1, g.earned / max(1, g.target)))
        if frac > 0.04:
            pygame.draw.rect(s, GREEN if g.goal_met else SLATE, (bar.x, bar.y, int(bar.w * frac), bar.h), border_radius=6)
        text(s, f"Earned {money(g.earned)} / ${g.target}", 25, (255, 255, 255), bar.center, "center")
        text(s, f"Bank {money(g.money)}", 26, GOLD, (884, cy), "midleft", 110)
        self.draw_hud_buttons("Pause")

    def draw_hud_buttons(self, menu):
        if self.state != "play":
            return
        g = self.game
        if not is_touch():
            self.button((1000, 7, 86, 29), "Recipes", lambda: self.open_recipes("play"), SLATE, 23)
            self.button((1096, 7, 86, 29), "Sound" if not self.sound.muted else "Muted", self.toggle_sound, SLATE, 23)
            self.button((1192, 7, 76, 29), menu, lambda: self.go("pause"), SLATE, 23)
            return
        self.button((1182, 3, 92, 37), "Menu", lambda: self.go("pause"), SLATE, 27)
        if g.hand or g.hand_board is not None:
            if g.hand:
                art_food.draw_item(self.screen, g.hand, 1018, 23, 42)
            self.button((1040, 3, 134, 37), "Put down", g.cancel, GOLD, 27)

    def toggle_sound(self):
        self.sound.set_muted(not self.sound.muted)

    def draw_pause(self):
        self.draw_play()
        if self.net:
            return self.draw_net_menu()
        shade(self.screen)
        panel(self.screen, (440, 130, 400, 470))
        text(self.screen, "Paused", 50, CHARCOAL, (640, 176), "center")
        self.draw_menu_rows(214, (("Resume", lambda: self.go("play"), GREEN),
                                  ("Restart day", self.start_day, SLATE),
                                  ("Quit to title", lambda: self.go("title"), GREY)))
        for i, line in enumerate(("Today's takings are only", "saved at closing")):
            text(self.screen, line, 25, INK, (640, 550 + i * 24), "center")

    def draw_menu_rows(self, y, rows):
        extra = (("Recipes", lambda: self.open_recipes("pause"), SLATE),
                 ("Turn sound on" if self.sound.muted else "Turn sound off", self.toggle_sound, SLATE))
        for i, (label, fn, colour) in enumerate(rows[:1] + extra + rows[1:]):
            self.button((490, y + i * 64, 300, 50), label, fn, colour)

    def draw_results(self):
        s, g = self.screen, self.game
        art_scene.draw_background(s, self.t, 1.0)
        shade(s)
        panel(s, (340, 70, 600, 580))
        win = g.goal_met
        head = "Goal reached!" if win else "Short of the goal"
        if win and g.day == 7:
            head = "What a week! You run George's now"
        text(s, head, 46, GREEN if win else RED, (640, 118), "center", 560)
        text(s, f"Day {g.day} - {D.DAY_NAMES[(g.day - 1) % 7]}", 28, INK, (640, 158), "center")
        st = g.day_stats
        rows = [("Customers served", st["served"]), ("Customers lost", st["lost"]), ("Wrong orders", st["wrong"]),
                ("Food sales", f"${st['revenue']}"), ("Tips", f"${st['tips']}"), ("Ingredients", f"-${st['supplies']}")]
        for i, (k, v) in enumerate(rows):
            y = 206 + i * 38
            text(s, k, 30, INK, (420, y), "midleft")
            text(s, str(v), 30, INK, (860, y), "midright")
        pygame.draw.line(s, CHARCOAL, (420, 430), (860, 430), 3)
        text(s, "Earned today", 34, CHARCOAL, (420, 458), "midleft")
        text(s, f"{money(g.earned)} / ${g.target}", 34, GREEN if win else RED, (860, 458), "midright")
        if win:
            self.button((420, 510, 210, 54), "Upgrades", lambda: self.go("shop"), GOLD)
            self.button((650, 510, 210, 54), "Next day", lambda: self.go("intro"), GREEN)
        else:
            text(s, "You keep the takings. Have another go!", 23, INK, (640, 492), "center")
            self.button((420, 516, 210, 54), "Upgrades", lambda: self.go("shop"), GOLD)
            self.button((650, 516, 210, 54), "Try again", self.start_day, GREEN)
        self.button((535, 588, 210, 42), "Title screen", lambda: self.go("title"), GREY, 25)


def main():
    App().run()
