"""Multiplayer rules on top of sim.py: one shared kitchen, split into sections.

Pure Python: no pygame and no networking. Kitchen is one day, Match is the week.
"""
from __future__ import annotations

import random

from . import data as D
from . import sim

MODES = ("shared", "mixed", "versus")
BOT_PACE = 1.1              # seconds between a bot's actions
MAX_NAME = 16


def _get(mapping, key):
    """mapping.get for keys off the network, which may be any type."""
    return mapping.get(key) if isinstance(key, str) else None


def _index(value):
    return isinstance(value, int) and not isinstance(value, bool)


# -------------------------------------------------------------------- workers
class Worker:
    def __init__(self, worker_id, sections=(), day=1):
        self.id = worker_id
        self.sections = set(sections)
        self.stations = {s for sec in sections for s in D.SECTIONS[sec][1]}
        self.unlocked = {c for sec in sections for r in D.section_recipes(sec, day)
                         for c in D.RECIPES[r][2]}
        if "dough" in self.unlocked and day >= D.GF_UNLOCK_DAY:
            self.unlocked.add("gf_dough")
        self.boards = [sim.Board() for _ in range(sim.N_BOARDS)]
        self.hand = self.hand_board = self._origin = None
        self.stats = dict(served=0, lost=0, revenue=0, tips=0, supplies=0, wrong=0)
        self.brain = None       # a Brain while a bot is in charge

    @property
    def earned(self):
        return self.stats["revenue"] + self.stats["tips"] - self.stats["supplies"]


class Brain:
    """Plays one worker's sections with the same clicks a player has."""

    def __init__(self, kitchen, worker, do, pace=BOT_PACE, seed=None):
        self.kitchen, self.worker, self.do, self.pace = kitchen, worker, do, pace
        self.rng = random.Random(seed)
        self.timer = pace
        self.queue = []
        self.jobs = {}          # board index -> (customer, order item)

    def update(self, dt):
        self.timer -= dt
        if self.timer <= 0:
            self.timer += self.pace * self.rng.uniform(0.8, 1.2)
            self.act()

    def act(self):
        """Do one click."""
        w = self.worker
        if not self.queue and (w.hand is not None or w.hand_board is not None):
            # left over from a plan that fell through, or from the player before
            if not self.do(w.id, "cancel"):
                self.do(w.id, "trash")
            return
        self.queue = self.queue or self.plan()
        if self.queue and not self.do(w.id, *self.queue.pop(0)):
            self.queue = []

    def assign(self):
        """Give each waiting dish a board, most impatient customer first."""
        k, w = self.kitchen, self.worker
        self.jobs = {b: (c, o) for b, (c, o) in self.jobs.items()
                     if c.state == "waiting" and not o.done and self.fits(b, o)}
        taken = {id(o) for _, o in self.jobs.values()}
        waiting = [c for c in k.customers if c and c.state == "waiting"]
        for c in sorted(waiting, key=lambda c: c.patience):
            for o in c.order:
                if o.done or id(o) in taken or D.SECTION_OF[o.recipe] not in w.sections:
                    continue
                free = [b for b in range(len(w.boards)) if b not in self.jobs]
                if not free:
                    return None
                fits = [b for b in free if self.fits(b, o)]
                if not fits:            # all full of leftovers
                    return [("board", free[0]), ("trash",)]
                self.jobs[max(fits, key=lambda b: len(w.boards[b].items))] = (c, o)
        return None

    def fits(self, b, o):
        items = self.worker.boards[b].items
        return ({i.kind for i in items} <= set(o.components)
                or sim._matches(items, o.recipe, o.gf))

    def plan(self):
        """The next few clicks, or an empty list when there is nothing to do."""
        k, w = self.kitchen, self.worker
        clear = self.assign()
        if clear:
            return clear
        slots = [(s, i, x) for s in sorted(w.stations) for i, x in enumerate(k.stations[s])]
        stock = sorted((x for x in slots if x[2].item and x[2].owner == w.id
                        and x[2].item.state != "burnt"), key=lambda x: -x[2].progress)
        start = assemble = None
        blocked = set()

        def claim(test):
            hit = next((x for x in stock if test(x[2].item)), None)
            if hit:
                stock.remove(hit)
            return hit

        def spot(station):
            for s, i, x in slots:
                if s == station and not x.item:
                    return i
            blocked.add(station)
            return None

        for b, (c, o) in sorted(self.jobs.items(), key=lambda j: j[1][0].patience):
            who = k.customers.index(c)
            items = w.boards[b].items
            if sim._matches(items, o.recipe, o.gf):
                return [("board", b), ("customer", who)]
            if D.RECIPES[o.recipe][4]:
                hit = claim(lambda it: it.kind == "pizza" and set(it.toppings) == set(o.components))
                if hit:
                    if hit[2].item.state == "cooked":
                        return [("slot", hit[0], hit[1]), ("customer", who)]
                    continue
            have = {it.kind for it in items}
            missing = [kind for kind in o.components if kind not in have]
            if not missing:             # an assembled pizza
                i = spot("oven")
                if i is not None and not start:
                    start = [("board", b), ("slot", "oven", i)]
            for kind in missing:
                station = D.INGREDIENTS[kind][1]
                if station is None:
                    assemble = assemble or [("bin", kind), ("board", b)]
                    continue
                hit = claim(lambda it: it.kind == kind)
                if hit:
                    if hit[2].item.state == "cooked":
                        last = ("customer", who) if len(o.components) == 1 else ("board", b)
                        return [("slot", hit[0], hit[1]), last]
                    continue
                i = spot(station)
                if i is not None and not start:
                    start = [("bin", kind), ("slot", station, i)]
        spare = [(s, i) for s, i, x in slots if x.item and x.item.state == "burnt"]
        spare += [(s, i) for s, i, x in stock if x.item.state == "cooked" and s in blocked]
        spare.sort(key=lambda x: x[0] not in blocked)
        if spare and (spare[0][0] in blocked or not (start or assemble)):
            return [("slot",) + spare[0], ("trash",)]
        return start or assemble or []


# -------------------------------------------------------------------- kitchen
def _of_actor(name):
    return property(lambda self: getattr(self._actor, name),
                    lambda self, value: setattr(self._actor, name, value))


class Kitchen(sim.Game):
    """One multiplayer day. sim.Game's click rules act on self._actor's hands."""

    hand = _of_actor("hand")
    hand_board = _of_actor("hand_board")
    _origin = _of_actor("_origin")
    boards = _of_actor("boards")
    unlocked = _of_actor("unlocked")

    COMMANDS = {        # name: (sim method, argument checks)
        "bin": ("click_bin", (lambda a: isinstance(a, str),)),
        "slot": ("click_slot", (lambda a: isinstance(a, str), _index)),
        "board": ("click_board", (_index,)),
        "customer": ("click_customer", (_index,)),
        "trash": ("click_trash", ()),
        "cancel": ("cancel", ()),
    }

    def __init__(self, day, crew, mode, difficulty="normal", upgrades=None, seed=None):
        if mode not in MODES:
            raise ValueError("unknown mode")
        if not crew or any(s not in D.SECTIONS for s in crew):
            raise ValueError("a kitchen needs at least one known section")
        self.crew, self.mode = dict(crew), mode
        self._actor = self._nobody = Worker(None)
        super().__init__(day, 0, upgrades, seed, difficulty)
        if mode == "versus":
            self.target = 0
        self.bank, self.wallets = 0, {}     # money at the start of the day, set by Match
        self.workers = {}
        for wid in crew.values():
            if wid not in self.workers:
                sections = [s for s in D.SECTIONS if crew.get(s) == wid]
                self.workers[wid] = Worker(wid, sections, self.day)
                if D.is_bot(wid):
                    self._start_bot(self.workers[wid])

    # -- what differs from the single player game
    @property
    def who(self):
        return self._actor.id

    @property
    def goal_met(self):
        return self.mode == "versus" or self.earned >= self.target

    def _day_config(self):
        return D.team_config(self.day, self.crew)

    def _emit(self, event, to=None):
        to = to or self.who
        if to is None or not self.workers[to].brain:
            self.events.append((to, event))

    def _count(self, key, n=1):
        super()._count(key, n)
        if key != "served":     # a worker's "served" counts dishes, see click_customer
            self._actor.stats[key] += n

    def _wanted(self, customer):
        return [o for o in super()._wanted(customer)
                if D.SECTION_OF[o.recipe] in self._actor.sections]

    def _lose(self, i, customer):
        self._count("lost")
        self._sound("angry")
        late = {D.SECTION_OF[o.recipe] for o in customer.order if not o.done}
        for w in self.workers.values():
            if w.sections & late:
                w.stats["lost"] += 1
                self._popup("Too slow!", self._customer_pos(i), to=w.id)

    def _new_order(self):
        cfg = self.config
        size = self.rng.choices((1, 2, 3), cfg["sizes"])[0]
        picked = []
        for section in self.rng.choices(list(cfg["weights"]), list(cfg["weights"].values()), k=size):
            menu = D.section_recipes(section, self.day)
            picked.append(self.rng.choice([r for r in menu if r not in picked] or menu))
        return [sim.OrderItem(r, D.RECIPES[r][4] and self.day >= D.GF_UNLOCK_DAY
                              and self.rng.random() < sim.GF_CHANCE) for r in picked]

    def click_bin(self, ing):
        if self.phase != "over" and ing in D.INGREDIENTS and ing not in self.unlocked:
            return self._error("Not in your section", sim._centre(D.BIN_RECTS[ing]))
        return super().click_bin(ing)

    def click_slot(self, station, i):
        if station in self.stations and station not in self._actor.stations:
            if self.phase == "over" or not 0 <= i < D.MAX_SLOTS[station]:
                return False
            return self._error("Not your station", sim._centre(D.slot_rect(station, i)))
        return super().click_slot(station, i)

    def click_customer(self, i):
        done = super().click_customer(i)
        if done:
            self._actor.stats["served"] += 1
        return done

    def _tick(self, dt):
        super()._tick(dt)
        for w in self.workers.values():
            if w.brain:
                w.brain.update(dt)

    # -- workers
    def act(self, worker_id, cmd, *args):
        """One click by a player. Any garbage is refused; never raises."""
        worker = _get(self.workers, worker_id)
        if worker is None or worker.brain:
            return False
        return self._do(worker_id, cmd, *args)

    def _do(self, worker_id, cmd, *args):
        command = _get(self.COMMANDS, cmd)
        if command is None:
            return False
        method, checks = command
        if len(args) != len(checks) or not all(ok(a) for ok, a in zip(checks, args)):
            return False
        self._actor = self.workers[worker_id]
        try:
            return getattr(self, method)(*args)
        finally:
            self._actor = self._nobody

    def _start_bot(self, worker):
        worker.brain = Brain(self, worker, self._do, seed=self.rng.random())

    def set_bot(self, worker_id, on):
        """Let a stand-in bot run a player's sections, or hand them back."""
        worker = _get(self.workers, worker_id)
        if worker is None or D.is_bot(worker_id) or not isinstance(on, bool):
            return False
        if not on:
            worker.brain = None
        elif not worker.brain:
            self._start_bot(worker)
        return True

    # -- what a player's screen shows
    def snapshot(self, worker_id):
        w = _get(self.workers, worker_id) or self._nobody
        if self.mode == "shared":
            money = self.bank + self.earned
        else:
            money = self.wallets.get(w.id, 0) + w.earned
        return {
            "day": self.day, "time_left": round(self.time_left, 2),
            "length": self.config["length"], "phase": self.phase,
            "target": self.target, "earned": self.earned, "mode": self.mode,
            "mine": {
                "sections": [s for s in D.SECTIONS if s in w.sections],
                "unlocked": [i for i in D.ING_ORDER if i in w.unlocked],
                "earned": w.earned, "money": money,
                "hand": _item(w.hand), "hand_board": w.hand_board,
                "boards": [[_item(i) for i in b.items] for b in w.boards],
            },
            "customers": [c and {
                "id": c.id, "look": c.look, "patience": round(c.patience, 2),
                "max_patience": round(c.max_patience, 2), "state": c.state,
                "leave_timer": round(c.leave_timer, 2),
                "order": [{"recipe": o.recipe, "gf": o.gf, "done": o.done,
                           "section": D.SECTION_OF[o.recipe]} for o in c.order],
            } for c in self.customers],
            "stations": {name: [{
                "item": _item(s.item), "elapsed": round(s.elapsed, 2),
                "cook_time": round(s.cook_time, 2), "owner": s.owner,
            } for s in slots] for name, slots in self.stations.items()},
            "workers": [{"id": x.id, "sections": [s for s in D.SECTIONS if s in x.sections],
                         "bot": bool(x.brain), "earned": x.earned}
                        for x in self.workers.values()],
        }


def _item(item):
    return item and {"kind": item.kind, "state": item.state, "toppings": list(item.toppings)}


# ---------------------------------------------------------------------- match
class Match:
    """The week: who is in, their money, sections, hired bots and upgrades."""

    def __init__(self, mode, difficulty="normal", start_money=150):
        if mode not in MODES:
            raise ValueError("unknown mode")
        self.mode = mode
        self.difficulty = (difficulty if isinstance(difficulty, str)
                           and difficulty in sim.DIFFICULTIES else "normal")
        self.start_money = start_money
        self.day = 1
        self.bank = start_money if mode == "shared" else 0
        self.players = {}           # pid: name
        self.wallets = {}           # pid: money (not in shared mode)
        self.week_profit = {}
        self.claims = {}            # section: pid
        self.bots = {}              # section: pid of the hirer
        self.upgrades = {}
        self.kitchen = None         # the day being played
        self._names = {}            # everyone in this day, even if they leave
        self._results = None

    # -- players
    def add_player(self, pid, name):
        """Join, or rejoin with the money they had. False when full or invalid."""
        if not isinstance(pid, str) or not pid or D.is_bot(pid):
            return False
        if pid not in self.players and len(self.players) >= D.MAX_PLAYERS:
            return False
        name = "".join(ch for ch in name if ch.isprintable()) if isinstance(name, str) else ""
        self.players[pid] = name.strip()[:MAX_NAME] or "Cook"
        self.week_profit.setdefault(pid, 0)
        if self.mode != "shared":
            self.wallets.setdefault(pid, self.start_money)
        return True

    def remove_player(self, pid):
        """Free their sections and bots. A day in progress is not affected."""
        if _get(self.players, pid) is None:
            return False
        del self.players[pid]
        self.claims = {s: p for s, p in self.claims.items() if p != pid}
        self.bots = {s: p for s, p in self.bots.items() if p != pid}
        return True

    # -- between days
    def _lobby(self, pid):
        return self.kitchen is None and _get(self.players, pid) is not None

    def _money(self, pid):
        return self.bank if self.mode == "shared" else self.wallets[pid]

    def _pay(self, pid, amount):
        if self.mode == "shared":
            self.bank = max(0, self.bank + amount)
        elif pid in self.wallets:
            self.wallets[pid] = max(0, self.wallets[pid] + amount)

    def _wages(self, pid):
        """What the payer (the bank, in shared mode) owes for bots hired so far."""
        return D.BOT_WAGE * sum(self.mode == "shared" or p == pid for p in self.bots.values())

    def claim(self, pid, section):
        if not self._lobby(pid) or _get(D.SECTIONS, section) is None or section in self.bots:
            return False
        owner = self.claims.get(section)
        if owner == pid:
            del self.claims[section]
        elif owner is None:
            self.claims[section] = pid
        else:
            return False
        return True

    def hire(self, pid, section):
        if not self._lobby(pid) or _get(D.SECTIONS, section) is None or section in self.claims:
            return False
        if section in self.bots:
            if self.mode != "shared" and self.bots[section] != pid:
                return False
            del self.bots[section]
            return True
        if self._money(pid) < self._wages(pid) + D.BOT_WAGE:
            return False
        self.bots[section] = pid
        return True

    def buy(self, pid, upgrade):
        """Money already promised to hired bots cannot be spent."""
        if not self._lobby(pid) or _get(D.UPGRADES, upgrade) is None:
            return False
        if self.mode != "shared" and upgrade in D.BASE_SLOTS and not any(
                upgrade in D.SECTIONS[s][1] for s, p in self.claims.items() if p == pid):
            return False
        cost = sim.upgrade_cost({"upgrades": self.upgrades}, upgrade)
        if cost is None or self._money(pid) < cost + self._wages(pid):
            return False
        self._pay(pid, -cost)
        self.upgrades[upgrade] = self.upgrades.get(upgrade, 0) + 1
        return True

    def _crew(self):
        crew = {}
        for section in D.SECTIONS:
            if section in self.claims:
                crew[section] = self.claims[section]
            elif section in self.bots:
                crew[section] = "bot:" + section
        return crew

    def can_start(self):
        if self.kitchen is not None:
            return False, "The day has already started"
        if not self.claims:
            return False, "Someone needs to pick a section"
        return True, ""

    # -- the day
    def start_day(self, seed=None):
        """Pay the bots and open the doors. None if can_start() says no."""
        if not self.can_start()[0]:
            return None
        k = Kitchen(self.day, self._crew(), self.mode, self.difficulty, self.upgrades, seed)
        for pid in self.bots.values():
            self._pay(pid, -D.BOT_WAGE)
        k.bank, k.wallets = self.bank, dict(self.wallets)
        k.hired = dict(self.bots)
        self._names = dict(self.players)
        self.kitchen = k
        return k

    def finish_day(self, kitchen):
        """Settle up. Asking again for a day already settled changes nothing."""
        if self.kitchen is None or kitchen is not self.kitchen:
            return self._results
        self.kitchen = None
        rows = []
        for pid in self._names:
            bots = [s for s, p in kitchen.hired.items() if p == pid]
            own = kitchen.workers.get(pid)
            team = [own] * bool(own) + [kitchen.workers["bot:" + s] for s in bots]
            if not team:
                continue
            total = {key: sum(w.stats[key] for w in team)
                     for key in ("served", "revenue", "tips", "supplies")}
            made = sum(w.earned for w in team)
            wages = D.BOT_WAGE * len(bots)
            self._pay(pid, made)
            self.week_profit[pid] = self.week_profit.get(pid, 0) + made - wages
            rows.append(dict(
                total, pid=pid, name=self._names[pid], bots=bots,
                sections=[s for s in D.SECTIONS if own and s in own.sections],
                wages=wages, profit=made - wages, week=self.week_profit[pid]))
        rows.sort(key=lambda r: -r["profit"])
        tied = len(rows) > 1 and rows[0]["profit"] == rows[1]["profit"]
        next_day = kitchen.goal_met
        self._results = {
            "day": self.day, "mode": self.mode, "target": kitchen.target,
            "earned": kitchen.earned, "goal_met": kitchen.goal_met, "next_day": next_day,
            "rows": rows, "bank": self.bank,
            "winner": None if self.mode == "shared" or tied or not rows else rows[0]["pid"],
        }
        if next_day:
            self.day = min(sim.MAX_DAY, self.day + 1)
        for section, pid in list(self.bots.items())[::-1]:      # let go of bots nobody can pay
            if pid not in self.players or self._money(pid) < self._wages(pid):
                del self.bots[section]
        return self._results

    def lobby_snapshot(self):
        crew = self._crew()
        target = 0
        if crew and self.mode != "versus":
            target = Kitchen(self.day, crew, self.mode, self.difficulty).target
        ok, reason = self.can_start()
        return {
            "day": self.day, "mode": self.mode, "difficulty": self.difficulty,
            "bank": self.bank, "wallets": dict(self.wallets), "players": dict(self.players),
            "claims": dict(self.claims), "bots": dict(self.bots),
            "upgrades": dict(self.upgrades),
            "upgrade_costs": {u: sim.upgrade_cost({"upgrades": self.upgrades}, u)
                              for u in D.UPGRADES},
            "week_profit": dict(self.week_profit), "wage": D.BOT_WAGE,
            "target": target, "can_start": ok, "reason": reason,
        }
