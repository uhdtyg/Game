import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from georges import data as D
from georges import sim
from georges.sim import Customer, Game, Item, OrderItem


class Bot:
    """Greedy player using only the click API, one click per `pace` seconds."""

    def __init__(self, game, pace=0.55):
        self.g, self.pace, self.queue, self.jobs = game, pace, [], {}

    def play(self):
        ticks = 0
        while self.g.phase != "over":
            self.g.update(self.pace)
            self.act()
            ticks += 1
            assert ticks < 5000, "day never ended"
        return self.g

    def act(self):
        g = self.g
        if self.queue:
            name, args = self.queue.pop(0)
            if not getattr(g, name)(*args):
                self.queue = []
            return
        if g.hand is not None or g.hand_board is not None:
            if not g.cancel():
                g.click_trash()
            return
        plan = self.plan()
        if plan:
            self.queue = plan[1:]
            getattr(g, plan[0][0])(*plan[0][1])

    def plan(self):
        """jobs: board index -> (customer, order item)."""
        g = self.g
        waiting = sorted((c for c in g.customers if c and c.state == "waiting"),
                         key=lambda c: c.patience)
        self.jobs = {b: (c, o) for b, (c, o) in self.jobs.items()
                     if c.state == "waiting" and not o.done}
        taken = {id(o) for _, o in self.jobs.values()}
        for c in waiting:
            for o in c.order:
                if o.done or id(o) in taken:
                    continue
                free = [b for b in range(4) if b not in self.jobs]
                fits = [b for b in free if self.fits(g.boards[b], o)]
                if fits:
                    b = max(fits, key=lambda b: len(g.boards[b].items))
                    self.jobs[b] = (c, o)
                elif free:
                    return [("click_board", (free[0],)), ("click_trash", ())]
        jobs = sorted(self.jobs.items(), key=lambda j: j[1][0].patience)
        slots = [(s, i, x) for s, xs in g.stations.items() for i, x in enumerate(xs)]
        stock = [x for x in slots if x[2].item]
        used, start = set(), None

        def claim(test):
            for s, i, x in sorted(stock, key=lambda x: -x[2].progress):
                if (s, i) not in used and x.item.state != "burnt" and test(x.item):
                    used.add((s, i))
                    return s, i, x
            return None

        assemble = None
        for b, (c, o) in jobs:
            who = g.customers.index(c)
            if g.board_match(b) == (o.recipe, o.gf):
                return [("click_board", (b,)), ("click_customer", (who,))]
            if D.RECIPES[o.recipe][4]:
                hit = claim(lambda it: it.kind == "pizza" and set(it.toppings) == set(o.components))
                if hit:
                    if hit[2].item.state == "cooked":
                        return [("click_slot", hit[:2]), ("click_customer", (who,))]
                    continue
            have = {it.kind for it in g.boards[b].items}
            missing = [k for k in o.components if k not in have]
            if not missing:                      # assembled pizza, needs the oven
                spot = self.free("oven")
                if spot is not None and not start:
                    start = [("click_board", (b,)), ("click_slot", ("oven", spot))]
                continue
            for k in missing:
                station = D.INGREDIENTS[k][1]
                if station is None:
                    assemble = assemble or [("click_bin", (k,)), ("click_board", (b,))]
                    continue
                hit = claim(lambda it: it.kind == k)
                if hit:
                    if hit[2].item.state == "cooked":
                        return [("click_slot", hit[:2]), ("click_board", (b,))]
                elif not start and self.free(station) is not None:
                    start = [("click_bin", (k,)), ("click_slot", (station, self.free(station)))]
        if start or assemble:
            return start or assemble
        for s, i, x in stock:
            if (s, i) not in used and x.item.state == "burnt":
                return [("click_slot", (s, i)), ("click_trash", ())]
        return None

    def free(self, station):
        return next((i for i, s in enumerate(self.g.stations[station]) if not s.item), None)

    @staticmethod
    def fits(board, o):
        return {i.kind for i in board.items} <= set(o.components)


def quiet_game(day=7, **kw):
    """A game with one patient customer in place 0 and nobody else coming."""
    g = Game(day=day, seed=1, **kw)
    g._spawn_timer = 1e9
    g.events.clear()
    return g


def seat(g, *order, i=0, patience=1000.0):
    c = Customer(99, 0, [OrderItem(*o) if isinstance(o, tuple) else OrderItem(o) for o in order],
                 patience, patience)
    g.customers[i] = c
    return c


def sounds(g):
    return [e[1] for e in g.events if e[0] == "sound"]


def add(g, board, *kinds):
    for k in kinds:
        assert g.click_bin(k) and g.click_board(board), k


def cook(g, kind, board):
    station = D.INGREDIENTS[kind][1]
    assert g.click_bin(kind) and g.click_slot(station, 0)
    g.update(D.INGREDIENTS[kind][2] + 0.2)
    assert g.click_slot(station, 0) and g.click_board(board)


class Cooking(unittest.TestCase):
    def test_bin_pick_put_back_and_cost(self):
        g = quiet_game(day=1)
        self.assertFalse(g.click_bin("pasta"))
        self.assertTrue(g.click_bin("fish"))
        self.assertFalse(g.click_bin("chips"))
        self.assertTrue(g.click_bin("fish"))
        self.assertIsNone(g.hand)
        self.assertEqual(g.day_stats["supplies"], 0)
        g.click_bin("fish")
        self.assertFalse(g.click_slot("grill", 0))
        self.assertTrue(g.click_slot("fryer", 0))
        self.assertEqual((g.day_stats["supplies"], g.money, g.earned), (3, -3, -3))

    def test_cook_ding_burn_once(self):
        g = quiet_game()
        g.click_bin("fish"); g.click_slot("fryer", 0)
        self.assertFalse(g.click_slot("fryer", 0))
        g.update(7.1)
        self.assertEqual(g.stations["fryer"][0].item.state, "cooked")
        g.update(20)
        self.assertEqual(g.stations["fryer"][0].item.state, "burnt")
        self.assertEqual((sounds(g).count("ding"), sounds(g).count("burn")), (1, 1))
        self.assertTrue(g.click_slot("fryer", 0))
        self.assertFalse(g.click_board(0))
        self.assertTrue(g.click_trash())
        self.assertIsNone(g.hand)

    def test_board_rejections(self):
        g = quiet_game()
        g.click_bin("fish")
        self.assertFalse(g.click_board(0))
        self.assertTrue(g.cancel())
        self.assertEqual(g.day_stats["supplies"], 0)
        add(g, 0, "lettuce")
        g.click_bin("lettuce")
        self.assertFalse(g.click_board(0))
        g.cancel()
        add(g, 0, "tomato", "cheese", "lemon", "olives", "feta")
        g.click_bin("bun")
        self.assertFalse(g.click_board(0))

    def test_locked_and_bad_indexes(self):
        g = quiet_game()
        for ok in (g.click_slot("oven", 2), g.click_slot("oven", -1), g.click_slot("x", 0),
                   g.click_board(9), g.click_customer(-1), g.click_customer(0),
                   g.click_bin("zzz"), g.click_trash(), g.cancel()):
            self.assertFalse(ok)

    def test_cancel_keeps_cooked_food(self):
        g = quiet_game()
        g.click_bin("fish"); g.click_slot("fryer", 0); g.update(7.2)
        g.click_slot("fryer", 0)
        self.assertTrue(g.cancel())
        slot = g.stations["fryer"][0]
        self.assertEqual(slot.item.state, "cooked")
        self.assertGreaterEqual(slot.progress, 1)
        g.click_slot("fryer", 0)
        slot.item, slot.cook_time = Item("chips"), 5
        self.assertFalse(g.cancel())
        self.assertEqual(g.hand.kind, "fish")


class Serving(unittest.TestCase):
    def test_plate_dish(self):
        g = quiet_game()
        c = seat(g, "burger")
        add(g, 1, "bun", "lettuce", "cheese")
        self.assertIsNone(g.board_match(1))
        cook(g, "patty", 1)
        self.assertEqual(g.board_match(1), ("burger", False))
        g.click_board(1)
        self.assertEqual((g.hand, g.hand_board), (None, 1))
        self.assertTrue(g.click_board(1))
        self.assertIsNone(g.hand_board)
        g.click_board(1)
        self.assertTrue(g.click_customer(0))
        self.assertEqual((c.state, g.boards[1].items, g.hand_board), ("happy", [], None))
        s = g.day_stats
        self.assertEqual((s["served"], s["revenue"], s["tips"]), (1, 20, 5))
        self.assertEqual(g.money, g.earned)
        g.update(2)
        self.assertIsNone(g.customers[0])

    def test_wrong_plate_kept(self):
        g = quiet_game()
        c = seat(g, "burger")
        add(g, 0, "lettuce")
        g.click_board(0)
        self.assertFalse(g.click_customer(0))
        self.assertEqual((g.day_stats["wrong"], g.hand_board, len(g.boards[0].items)), (1, 0, 1))
        self.assertLess(c.mood, 1)

    def bake(self, g, *kinds):
        add(g, 0, *kinds)
        self.assertTrue(g.click_board(0))
        self.assertTrue(g.click_slot("oven", 0))
        self.assertEqual(g.boards[0].items, [])
        g.update(D.PIZZA_BAKE + 0.2)
        self.assertTrue(g.click_slot("oven", 0))

    def test_pizza_via_board_and_two_dishes(self):
        g = quiet_game()
        c = seat(g, ("hawaiian", True), "greek_salad")
        self.bake(g, "cheese", "gf_dough", "pineapple", "ham")
        add_to = 2
        self.assertTrue(g.click_board(add_to))
        self.assertEqual(g.board_match(add_to), ("hawaiian", True))
        g.click_bin("ham")
        self.assertFalse(g.click_board(add_to))
        g.cancel()
        g.click_board(add_to)
        self.assertTrue(g.click_customer(0))
        self.assertEqual((c.state, g.day_stats["revenue"]), ("waiting", 26))
        add(g, 0, "lettuce", "tomato", "olives", "feta")
        g.click_board(0)
        self.assertTrue(g.click_customer(0))
        self.assertEqual((c.state, g.day_stats["served"]), ("happy", 1))

    def test_pizza_from_hand_and_wrong_base(self):
        g = quiet_game()
        seat(g, ("bbq_pizza", True), i=0)
        seat(g, "bbq_pizza", i=1)
        self.bake(g, "dough", "cheese", "chicken")
        self.assertFalse(g.click_customer(0))
        self.assertTrue(g.click_customer(1))
        self.assertIsNone(g.hand)

    def test_bake_rejections(self):
        g = quiet_game()
        add(g, 0, "dough")
        g.click_bin("gf_dough")
        self.assertFalse(g.click_board(0))
        g.cancel()
        g.click_board(0)
        self.assertFalse(g.click_slot("oven", 0))
        self.assertFalse(g.click_slot("grill", 0))
        self.assertTrue(g.click_trash())
        self.assertEqual(g.boards[0].items, [])
        add(g, 0, "lettuce")
        g.click_board(0)
        self.assertFalse(g.click_slot("oven", 0))


class Day(unittest.TestCase):
    def test_flow_without_playing(self):
        g = Game(seed=3)
        g.update(2)
        self.assertEqual(sum(c is not None for c in g.customers), 1)
        g.update(D.DAY_LENGTH - 1.9)
        self.assertEqual((g.phase, g.time_left), ("closing", 0))
        seen = g._next_id
        g.update(200)
        self.assertEqual((g.phase, g._next_id), ("over", seen))
        self.assertGreater(g.day_stats["lost"], 5)
        self.assertFalse(g.goal_met)
        self.assertFalse(g.click_bin("fish"))
        self.assertEqual(g.save_dict()["day"], 1)

    def test_gf_only_on_pizza_from_unlock_day(self):
        for day in range(1, 9):
            g = Game(day=day, seed=day)
            orders = [o for _ in range(300) for o in g._new_order()]
            for o in orders:
                self.assertLessEqual(set(o.components), g.unlocked)
                self.assertTrue(not o.gf or D.RECIPES[o.recipe][4])
            self.assertEqual(any(o.gf for o in orders), day >= D.GF_UNLOCK_DAY)

    def test_difficulty_and_upgrades(self):
        e, n, h = (Game(difficulty=d) for d in ("easy", "normal", "hard"))
        self.assertTrue(e.target < n.target < h.target)
        self.assertTrue(e._patience > n._patience > h._patience)
        g = quiet_game(upgrades={"grill": 2, "speed": 1, "patience": 1})
        self.assertEqual(len(g.stations["grill"]), 5)
        self.assertGreater(g._patience, quiet_game()._patience)
        g.click_bin("fish"); g.click_slot("fryer", 0)
        self.assertAlmostEqual(g.stations["fryer"][0].cook_time, 7 * 0.85)


class Progress(unittest.TestCase):
    def test_bad_saves(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.json")
            self.assertEqual(sim.load_progress(path), sim.fresh_progress())
            for text in ("", "{", "[]", "null", "3", '{"day": "x", "money": null, "upgrades": [1]}',
                         '{"day": NaN, "money": -Infinity, "difficulty": ["a"], "best_day": true}',
                         '{"upgrades": {"grill": "2", "zz": 4}, "day": -5}', "[" * 100000):
                with open(path, "w") as f:
                    f.write(text)
                self.assertEqual(sim.load_progress(path), sim.fresh_progress(), text[:40])
            with open(path, "wb") as f:
                f.write(b"\xff\xfe\x00")
            self.assertEqual(sim.load_progress(path), sim.fresh_progress())
            p = {"day": 3, "money": 50, "upgrades": {"grill": 9}, "difficulty": "hard"}
            self.assertTrue(sim.save_progress(path, p))
            got = sim.load_progress(path)
            self.assertEqual((got["day"], got["best_day"], got["upgrades"]), (3, 3, {"grill": 2}))
            self.assertEqual(Game.from_save(got).save_dict(), got)
            json.dumps(got)

    def test_upgrades(self):
        p = sim.fresh_progress()
        self.assertFalse(sim.buy_upgrade(p, "grill"))
        p["money"] = 300
        self.assertTrue(sim.buy_upgrade(p, "grill"))
        self.assertTrue(sim.buy_upgrade(p, "grill"))
        self.assertEqual((p["money"], p["upgrades"]), (20, {"grill": 2}))
        self.assertIsNone(sim.upgrade_cost(p, "grill"))
        self.assertIsNone(sim.upgrade_cost(p, "nope"))
        self.assertFalse(sim.buy_upgrade(p, "grill"))


class Balance(unittest.TestCase):
    SEEDS = range(8)

    def run_days(self, pace, days=range(1, 8), **kw):
        return {d: [Bot(Game(day=d, seed=s, **kw), pace).play() for s in self.SEEDS] for d in days}

    def test_story_days_winnable_not_trivial(self):
        """No upgrades: a quick player wins, a very slow one loses the later days."""
        quick, slow = self.run_days(0.55), self.run_days(1.8, (5, 6, 7))
        for d, games in quick.items():
            wins = sum(g.goal_met for g in games)
            mean = sum(g.earned for g in games) / len(games)
            if os.environ.get("BALANCE"):
                print(f"day {d}: earned {mean:.0f} target {games[0].target} wins {wins}/{len(games)}"
                      f" lost {sum(g.day_stats['lost'] for g in games) / len(games):.1f}")
            self.assertGreaterEqual(wins, len(games) - 1, f"day {d}")
            self.assertLess(mean, games[0].target * 2, f"day {d} is trivial")
        for d, games in slow.items():
            self.assertLess(sum(g.goal_met for g in games), len(games) / 2, f"day {d}")

    def test_campaign_advances(self):
        p = sim.fresh_progress()
        for d in range(1, 8):
            self.assertEqual(p["day"], d)
            before = p["money"]
            g = Bot(Game.from_save(p, seed=d)).play()
            p = g.save_dict()
            self.assertEqual(p["money"], before + g.earned)


if __name__ == "__main__":
    unittest.main()
