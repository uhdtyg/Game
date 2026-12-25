"""Pure game logic for George's Restaurant. No pygame in here."""
from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass, field

from . import data as D

N_CUSTOMERS = len(D.CUSTOMER_X)
N_BOARDS = len(D.BOARD_RECTS)
MAX_BOARD_ITEMS = 6
STEP = 0.1                  # longest internal time step
FIRST_CUSTOMER = 1.0        # seconds until the first customer
LEAVE_TIME = 1.4            # how long a happy/angry customer lingers
TIP_RATE = 0.25             # tip at full patience, as a share of the price
WRONG_PENALTY = 0.08        # share of max patience lost on a wrong dish
EXTRA_DISH_PATIENCE = 0.25  # bigger orders wait a bit longer, per extra dish
GF_CHANCE = 0.3
DIFFICULTIES = {            # name: (patience factor, target factor)
    "easy": (1.35, 0.7),
    "normal": (1.0, 1.0),
    "hard": (0.82, 1.2),
}
MAX_DAY = 9999
MAX_MONEY = 10 ** 9


# --------------------------------------------------------------------- pieces
@dataclass
class Item:
    kind: str
    state: str = "raw"
    toppings: list = field(default_factory=list)

    @property
    def label(self):
        return "Pizza" if self.kind == "pizza" else D.INGREDIENTS[self.kind][0]

    @property
    def station(self):
        return "oven" if self.kind == "pizza" else D.INGREDIENTS[self.kind][1]


@dataclass
class CookSlot:
    item: Item | None = None
    elapsed: float = 0.0
    cook_time: float = 0.0
    owner: str | None = None    # who started it; only used in multiplayer

    @property
    def progress(self):
        if self.item is None or self.cook_time <= 0:
            return 0.0
        return self.elapsed / self.cook_time

    def clear(self):
        self.item, self.elapsed, self.cook_time, self.owner = None, 0.0, 0.0, None


@dataclass
class Board:
    items: list = field(default_factory=list)

    @property
    def is_raw_pizza(self):
        return any(i.kind in D.DOUGHS for i in self.items)


@dataclass
class OrderItem:
    recipe: str
    gf: bool = False
    done: bool = False

    @property
    def components(self):
        return D.components_for(self.recipe, self.gf)

    @property
    def label(self):
        return ("GF " if self.gf else "") + D.RECIPES[self.recipe][0]

    @property
    def price(self):
        return D.RECIPES[self.recipe][1] + (D.GF_EXTRA if self.gf else 0)


@dataclass
class Customer:
    id: int
    look: int
    order: list
    patience: float
    max_patience: float
    state: str = "waiting"
    leave_timer: float = 0.0

    @property
    def mood(self):
        return max(0.0, min(1.0, self.patience / self.max_patience))


def _matches(items, recipe, gf):
    """Do these finished items make up exactly this dish?"""
    want = set(D.components_for(recipe, gf))
    if D.RECIPES[recipe][4]:
        return (len(items) == 1 and items[0].kind == "pizza"
                and items[0].state == "cooked" and set(items[0].toppings) == want)
    if {i.kind for i in items} != want:
        return False
    return all(i.state == ("cooked" if i.station else "raw") for i in items)


def _centre(rect):
    return rect[0] + rect[2] // 2, rect[1] + rect[3] // 2


# ----------------------------------------------------------------------- game
class Game:
    who = None      # the acting worker; multiplayer (team.py) overrides this

    def __init__(self, day=1, money=0, upgrades=None, seed=None, difficulty="normal"):
        self.day = max(1, int(day))
        self.start_money = self.money = money
        self.upgrades = dict(upgrades or {})
        self.difficulty = difficulty if difficulty in DIFFICULTIES else "normal"
        self.best_day = self.day
        self.rng = random.Random(seed)
        patience_mult, target_mult = DIFFICULTIES[self.difficulty]
        self.config = self._day_config()
        self.target = int(round(self.config["target"] * target_mult))
        self.time_left = float(self.config["length"])
        self.phase = "open"
        self._patience = (self.config["patience"] * patience_mult
                          * (1 + 0.15 * self._level("patience")))
        self._speed = 0.85 ** self._level("speed")
        self.unlocked = set(D.unlocked_ingredients(self.day))
        self.recipes = D.unlocked_recipes(self.day)
        self.customers = [None] * N_CUSTOMERS
        self.stations = {
            s: [CookSlot() for _ in range(min(D.MAX_SLOTS[s], n + self._level(s)))]
            for s, n in D.BASE_SLOTS.items()}
        self.boards = [Board() for _ in range(N_BOARDS)]
        self.hand = None
        self.hand_board = None
        self._origin = None         # (station, i, elapsed, cook_time, owner) of a held cooked item
        self.day_stats = dict(served=0, lost=0, revenue=0, tips=0, supplies=0, wrong=0)
        self.events = []
        self._spawn_timer = FIRST_CUSTOMER
        self._next_id = 1

    # -- small helpers
    def _level(self, uid):
        return int(self.upgrades.get(uid, 0))

    def _day_config(self):
        return D.day_config(self.day)

    def _emit(self, event, to=None):
        """Queue an event for the UI. `to` is a worker id, used in multiplayer."""
        self.events.append(event)

    def _sound(self, name, to=None):
        self._emit(("sound", name), to)

    def _popup(self, text, pos, good=False, to=None):
        self._emit(("popup", text, pos[0], pos[1], good), to)

    def _count(self, key, n=1):
        self.day_stats[key] += n

    def _wanted(self, customer):
        """Dishes of this order still to come which the acting worker makes."""
        return [o for o in customer.order if not o.done]

    def _error(self, text, pos):
        self._sound("error")
        self._popup(text, pos)
        return False

    def _charge(self, kind):
        cost = D.INGREDIENTS[kind][3]
        self._count("supplies", cost)
        self.money -= cost

    def _drop_hand(self):
        self.hand = self.hand_board = self._origin = None

    @property
    def earned(self):
        s = self.day_stats
        return s["revenue"] + s["tips"] - s["supplies"]

    @property
    def goal_met(self):
        return self.earned >= self.target

    def board_match(self, i):
        """(recipe_id, gf) of the finished dish on board i, or None."""
        if not 0 <= i < len(self.boards) or not self.boards[i].items:
            return None
        items = self.boards[i].items
        for recipe, info in D.RECIPES.items():
            for gf in ((False, True) if info[4] else (False,)):
                if _matches(items, recipe, gf):
                    return recipe, gf
        return None

    # -- time
    def update(self, dt):
        dt = max(0.0, dt)
        while dt > 0 and self.phase != "over":
            step = min(dt, STEP)
            dt -= step
            self._tick(step)

    def _tick(self, dt):
        if self.phase == "open":
            self.time_left = max(0.0, self.time_left - dt)
            if self.time_left < 1e-6:
                self.time_left = 0.0
                self.phase = "closing"
        self._cook(dt)
        for i, c in enumerate(self.customers):
            if c is None:
                continue
            if c.state == "waiting":
                c.patience = max(0.0, c.patience - dt)
                if c.patience <= 0:
                    c.state, c.leave_timer = "angry", LEAVE_TIME
                    self._lose(i, c)
            else:
                c.leave_timer -= dt
                if c.leave_timer <= 0:
                    self.customers[i] = None
        if self.phase == "open":
            self._spawn_timer -= dt
            if self._spawn_timer <= 0:
                self._spawn()
        elif not any(self.customers):
            self.phase = "over"

    def _lose(self, i, customer):
        self._count("lost")
        self._sound("angry")
        self._popup("Too slow!", self._customer_pos(i))

    def _cook(self, dt):
        for station, slots in self.stations.items():
            for i, slot in enumerate(slots):
                if slot.item is None:
                    continue
                slot.elapsed += dt
                if slot.item.state == "raw" and slot.progress >= 1:
                    slot.item.state = "cooked"
                    self._sound("ding", slot.owner)
                if slot.item.state == "cooked" and slot.progress >= D.BURN_FACTOR:
                    slot.item.state = "burnt"
                    self._sound("burn", slot.owner)
                    self._popup("Burnt!", _centre(D.slot_rect(station, i)), to=slot.owner)

    def _new_order(self):
        meals = [r for r in self.recipes if D.SECTION_OF[r] != "coffee"]
        weights = [2 if D.RECIPES[r][3] == self.day else 1 for r in meals]
        order = [self.rng.choices(meals, weights)[0]]
        if self.rng.random() < self.config["two_dish_chance"]:      # hot drinks are extras
            extras = [r for r in self.recipes if r != order[0]]
            weights = [1 if r in meals else 2 for r in extras]
            order.append(self.rng.choices(extras, weights)[0])
        return [OrderItem(r, D.RECIPES[r][4] and self.day >= D.GF_UNLOCK_DAY
                          and self.rng.random() < GF_CHANCE) for r in order]

    def _spawn(self):
        free = [i for i, c in enumerate(self.customers) if c is None]
        if not free:
            self._spawn_timer = 1.0
            return
        order = self._new_order()
        patience = self._patience * (1 + EXTRA_DISH_PATIENCE * (len(order) - 1))
        self.customers[self.rng.choice(free)] = Customer(
            self._next_id, self.rng.randrange(1 << 30), order, patience, patience)
        self._next_id += 1
        self._spawn_timer = self.config["spawn_every"] * self.rng.uniform(0.75, 1.25)
        self._sound("bell")

    # -- positions for popups
    def _customer_pos(self, i):
        return D.CUSTOMER_X[i], D.COUNTER_Y - 110

    # -- clicks
    def click_bin(self, ing):
        if self.phase == "over" or ing not in D.INGREDIENTS:
            return False
        pos = _centre(D.BIN_RECTS[ing])
        if ing not in self.unlocked:
            return self._error("Not on the menu yet", pos)
        if self.hand_board is not None:
            return self._error("You're carrying a plate", pos)
        if self.hand is None:
            self.hand = Item(ing)
            self._sound("pickup")
            return True
        if self.hand.kind == ing and self.hand.state == "raw":
            self._drop_hand()
            self._sound("place")
            return True
        return self._error("Your hands are full", pos)

    def click_slot(self, station, i):
        if self.phase == "over" or station not in self.stations:
            return False
        if not 0 <= i < D.MAX_SLOTS[station]:
            return False
        pos = _centre(D.slot_rect(station, i))
        slots = self.stations[station]
        if i >= len(slots):
            return self._error("Buy an upgrade to unlock", pos)
        slot = slots[i]
        if self.hand_board is not None:
            return self._bake(station, slot, pos)
        if self.hand is None:
            if slot.item is None:
                return False
            if slot.item.state == "raw":
                return self._error("Still cooking", pos)
            if slot.item.state == "cooked" and slot.owner != self.who:
                return self._error("That's someone else's", pos)
            self.hand = slot.item
            self._origin = (station, i, slot.elapsed, slot.cook_time, slot.owner)
            slot.clear()
            self._sound("pickup")
            return True
        if self.hand.station is None:
            return self._error("That doesn't need cooking", pos)
        if self.hand.state != "raw":
            return self._error("Bin it, it's burnt" if self.hand.state == "burnt"
                               else "Already cooked - plate it up", pos)
        if self.hand.station != station:
            return self._error(f"{self.hand.label} goes in the {self.hand.station}"
                               if self.hand.station != "grill"
                               else f"{self.hand.label} goes on the grill", pos)
        if slot.item is not None:
            return self._error("That spot is taken", pos)
        self._start(slot, self.hand, D.INGREDIENTS[self.hand.kind][2])
        self._charge(self.hand.kind)
        self._drop_hand()
        return True

    def _start(self, slot, item, seconds):
        slot.item, slot.elapsed, slot.cook_time = item, 0.0, seconds * self._speed
        slot.owner = self.who
        self._sound("sizzle")

    def _bake(self, station, slot, pos):
        board = self.boards[self.hand_board]
        if station != "oven" or not board.is_raw_pizza:
            return self._error("Only an unbaked pizza goes in the oven", pos)
        if len(board.items) < 2:
            return self._error("Add some toppings first", pos)
        if slot.item is not None:
            return self._error("That spot is taken", pos)
        self._start(slot, Item("pizza", "raw", [i.kind for i in board.items]), D.PIZZA_BAKE)
        board.items = []
        self._drop_hand()
        return True

    def click_board(self, i):
        if self.phase == "over" or not 0 <= i < len(self.boards):
            return False
        board, pos = self.boards[i], _centre(D.BOARD_RECTS[i])
        if self.hand_board is not None:
            if i == self.hand_board:            # put it back
                self._drop_hand()
                self._sound("place")
            elif board.items:                   # pick that plate up instead
                self.hand_board = i
                self._sound("pickup")
            else:                               # move the food to the empty board
                source = self.boards[self.hand_board]
                board.items, source.items = source.items, []
                self._drop_hand()
                self._sound("place")
            return True
        if self.hand is None:
            if not board.items:
                return False
            self.hand_board = i
            self._sound("pickup")
            return True
        item = self.hand
        if item.state == "burnt":
            return self._error("Burnt! Put it in the bin", pos)
        if item.station and item.state != "cooked":
            return self._error(f"Cook the {item.label.lower()} first", pos)
        if item.kind == "pizza":
            if board.items:
                return self._error("Pizza needs an empty tray", pos)
        elif any(x.kind == "pizza" for x in board.items):
            return self._error("That pizza is finished", pos)
        elif len(board.items) >= MAX_BOARD_ITEMS:
            return self._error("That plate is full", pos)
        elif any(x.kind == item.kind for x in board.items):
            return self._error(f"Already has {item.label.lower()}", pos)
        elif item.kind in D.DOUGHS and board.is_raw_pizza:
            return self._error("Already has a pizza base", pos)
        if item.station is None:
            self._charge(item.kind)
        board.items.append(item)
        self._drop_hand()
        self._sound("place")
        if self.board_match(i):
            self._emit(("dish_ready", i))
        return True

    def click_customer(self, i):
        if self.phase == "over" or not 0 <= i < len(self.customers):
            return False
        c = self.customers[i]
        if c is None or c.state != "waiting":
            return False
        pos = self._customer_pos(i)
        if self.hand_board is not None:
            items = self.boards[self.hand_board].items
        elif self.hand is not None:
            items = [self.hand]
        else:
            return False
        wanted = self._wanted(c)
        if not wanted:
            return self._error("Nothing from your section", pos)
        dish = next((o for o in wanted if _matches(items, o.recipe, o.gf)), None)
        if dish is None:
            if self.hand is not None:
                if self.hand.state == "burnt":
                    return self._error("Burnt! Put it in the bin", pos)
                if self.hand.kind != "pizza":
                    return self._error("Plate it up first", pos)
            self._count("wrong")
            c.patience = max(0.0, c.patience - c.max_patience * WRONG_PENALTY)
            raw_pizza = any(x.kind in D.DOUGHS for x in items)
            return self._error("Bake it first!" if raw_pizza else "I didn't order that!", pos)
        tip = int(round(dish.price * TIP_RATE * c.mood))
        dish.done = True
        self._count("revenue", dish.price)
        self._count("tips", tip)
        self.money += dish.price + tip
        if self.hand_board is not None:
            self.boards[self.hand_board].items = []
        self._drop_hand()
        self._sound("serve")
        self._sound("cash")
        self._popup(f"+${dish.price + tip}", pos, True)
        if all(o.done for o in c.order):
            c.state, c.leave_timer = "happy", LEAVE_TIME
            self._count("served")
        return True

    def click_trash(self):
        if self.phase == "over" or (self.hand is None and self.hand_board is None):
            return False
        if self.hand_board is not None:
            self.boards[self.hand_board].items = []
        self._drop_hand()
        self._sound("trash")
        return True

    def cancel(self):
        """Put down whatever is held without wasting food that was paid for."""
        if self.phase == "over" or (self.hand is None and self.hand_board is None):
            return False
        if self.hand is not None and self.hand.state != "raw":
            station, i, elapsed, cook_time, owner = self._origin
            slot = self.stations[station][i]
            if slot.item is not None:
                return self._error("No room to put it back", _centre(D.slot_rect(station, i)))
            slot.item, slot.elapsed, slot.cook_time = self.hand, elapsed, cook_time
            slot.owner = owner
        self._drop_hand()
        self._sound("place")
        return True

    # -- saving
    def save_dict(self):
        """Progress to store. Mid-day this is the start of the day; once the day
        is over it holds the money made, and the next day if the goal was met."""
        over = self.phase == "over"
        day = min(MAX_DAY, self.day + (1 if over and self.goal_met else 0))
        return {
            "day": day,
            "money": max(0, self.money if over else self.start_money),
            "upgrades": dict(self.upgrades),
            "best_day": max(day, self.best_day),
            "difficulty": self.difficulty,
        }

    @classmethod
    def from_save(cls, save, seed=None):
        p = clean_progress(save)
        game = cls(p["day"], p["money"], p["upgrades"], seed, p["difficulty"])
        game.best_day = p["best_day"]
        return game


# ------------------------------------------------------------------- progress
def fresh_progress():
    return {"day": 1, "money": 0, "upgrades": {}, "best_day": 1, "difficulty": "normal"}


def _int(value, default, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    if isinstance(value, float) and not math.isfinite(value):
        return default
    return max(low, min(high, int(value)))


def clean_progress(raw):
    """A valid progress dict from anything at all; bad fields get defaults."""
    p = fresh_progress()
    if not isinstance(raw, dict):
        return p
    p["day"] = _int(raw.get("day"), 1, 1, MAX_DAY)
    p["money"] = _int(raw.get("money"), 0, 0, MAX_MONEY)
    p["best_day"] = max(p["day"], _int(raw.get("best_day"), 1, 1, MAX_DAY))
    upgrades = raw.get("upgrades")
    if isinstance(upgrades, dict):
        for uid, (_, _, costs) in D.UPGRADES.items():
            level = _int(upgrades.get(uid), 0, 0, len(costs))
            if level:
                p["upgrades"][uid] = level
    if isinstance(raw.get("difficulty"), str) and raw["difficulty"] in DIFFICULTIES:
        p["difficulty"] = raw["difficulty"]
    return p


def load_progress(path):
    try:
        with open(path, encoding="utf-8") as f:
            return clean_progress(json.load(f))
    except (OSError, ValueError, RecursionError):
        return fresh_progress()


def save_progress(path, progress):
    """Write the save atomically. Returns False if it could not be written."""
    tmp = f"{path}.tmp"
    try:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean_progress(progress), f, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def upgrade_cost(progress, uid):
    """Price of the next level, or None when maxed out or unknown."""
    if uid not in D.UPGRADES:
        return None
    costs = D.UPGRADES[uid][2]
    level = progress.get("upgrades", {}).get(uid, 0)
    return costs[level] if level < len(costs) else None


def buy_upgrade(progress, uid):
    cost = upgrade_cost(progress, uid)
    if cost is None or progress["money"] < cost:
        return False
    progress["money"] -= cost
    upgrades = progress.setdefault("upgrades", {})
    upgrades[uid] = upgrades.get(uid, 0) + 1
    return True
