import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from georges import data as D
from georges.sim import Customer, Item, OrderItem
from georges.team import Brain, Kitchen, Match, MODES

ALL = list(D.SECTIONS)
ONE_EACH = {s: "p" + s for s in ALL}
GARBAGE = [None, True, -1, 99, 10 ** 40, 1.0, float("nan"), "", "zz", "bot:grill", b"x",
           [], ["fish"], {}, {"a": 1}, (1,), object()]


def quiet(crew, mode="shared", day=7, **kw):
    """A kitchen nobody walks into."""
    k = Kitchen(day, crew, mode, seed=1, **kw)
    k._spawn_timer = 1e9
    return k


def seat(k, *recipes, i=0, patience=1000.0):
    c = Customer(9, 0, [OrderItem(r) for r in recipes], patience, patience)
    k.customers[i] = c
    return c


def do(test, k, who, *clicks):
    for click in clicks:
        test.assertTrue(k.act(who, *click), click)


def run(k, pace=0.55, seed=0, script=None):
    """Play a day out, every human worker clicking once per `pace` seconds."""
    people = [Brain(k, w, k.act, pace, seed) for w in k.workers.values() if not D.is_bot(w.id)]
    t = 0.0
    while k.phase != "over":
        k.update(0.05)
        k.events.clear()
        t += 0.05
        assert t < 600, "day never ended"
        if script:
            script(k, t)
        for p in people:
            if not p.worker.brain:
                p.update(0.05)
    return k


def finished(m, **stats):
    """Start and settle a day with made-up takings {worker id: revenue}."""
    k = m.start_day(seed=1)
    for w, revenue in stats.items():
        w = w.replace("bot_", "bot:")
        k.workers[w].stats["revenue"] += revenue
        k.day_stats["revenue"] += revenue
    k.phase = "over"
    return m.finish_day(k)


class Rules(unittest.TestCase):
    def test_only_open_sections_are_ordered(self):
        for day in (1, 3, 4, 7, 12):
            for crew in ({"coffee": "a"}, {"pizza": "a", "salads": "b"}, ONE_EACH):
                k = Kitchen(day, crew, "shared", seed=day)
                allowed = {r for s in crew for r in D.section_recipes(s, day)}
                orders = [k._new_order() for _ in range(400)]
                self.assertEqual({o.recipe for os_ in orders for o in os_}, allowed)
                self.assertEqual(max(map(len, orders)), 3 if len(crew) >= 4 else 2)
                gf = any(o.gf for os_ in orders for o in os_)
                self.assertEqual(gf, day >= D.GF_UNLOCK_DAY and "pizza" in crew)
                for os_ in orders:
                    for o in os_:
                        w = k.workers[crew[D.SECTION_OF[o.recipe]]]
                        self.assertLessEqual(set(o.components), w.unlocked)

    def test_own_bins_stations_and_dishes_only(self):
        k = quiet({"grill": "a", "salads": "b"})
        self.assertFalse(k.act("a", "bin", "olives"))
        self.assertFalse(k.act("a", "slot", "fryer", 0))
        self.assertFalse(k.act("b", "slot", "grill", 0))
        c = seat(k, "greek_salad")
        do(self, k, "a", ("bin", "lettuce"), ("board", 0), ("board", 0))
        self.assertFalse(k.act("a", "customer", 0))         # no dish of theirs: no penalty
        self.assertEqual((k.day_stats["wrong"], c.mood), (0, 1))
        self.assertEqual({w for w, _ in k.events}, {"a", "b"})

    def test_hands_and_boards_are_separate(self):
        k = quiet({"grill": "a", "salads": "b"})
        do(self, k, "a", ("bin", "bun"))
        do(self, k, "b", ("bin", "feta"), ("board", 0))
        self.assertEqual(k.workers["a"].hand.kind, "bun")
        self.assertEqual(k.workers["a"].boards[0].items, [])
        self.assertEqual((k.workers["a"].earned, k.workers["b"].earned, k.earned), (0, -1, -1))
        self.assertIsNone(k.hand)

    def test_shared_customer_pays_whoever_serves(self):
        k = quiet({"grill": "a", "salads": "b"})
        c = seat(k, "greek_salad", "burger")
        for x in ("lettuce", "tomato", "olives", "feta"):
            do(self, k, "b", ("bin", x), ("board", 1))
        do(self, k, "b", ("board", 1), ("customer", 0))
        self.assertEqual(c.state, "waiting")
        do(self, k, "a", ("bin", "patty"), ("slot", "grill", 0))
        k.update(6.2)
        do(self, k, "a", ("slot", "grill", 0), ("board", 0))
        for x in ("bun", "cheese", "lettuce"):
            do(self, k, "a", ("bin", x), ("board", 0))
        do(self, k, "a", ("board", 0), ("customer", 0))
        self.assertEqual((c.state, k.day_stats["served"]), ("happy", 1))
        a, b = k.workers["a"].stats, k.workers["b"].stats
        self.assertEqual((a["revenue"], b["revenue"], a["served"], b["served"]), (20, 18, 1, 1))
        self.assertEqual(k.earned, k.workers["a"].earned + k.workers["b"].earned)

    def test_slot_owner(self):
        k = quiet({"pizza": "a", "hot": "b"})
        do(self, k, "b", ("bin", "roast"), ("slot", "oven", 0))
        slot = k.stations["oven"][0]
        self.assertEqual(slot.owner, "b")
        k.update(10.2)
        self.assertIn(("b", ("sound", "ding")), k.events)
        self.assertFalse(k.act("a", "slot", "oven", 0))
        do(self, k, "b", ("slot", "oven", 0), ("cancel",))
        self.assertEqual(slot.owner, "b")
        k.update(11)
        self.assertEqual(slot.item.state, "burnt")
        do(self, k, "a", ("slot", "oven", 0), ("trash",))
        self.assertIsNone(slot.owner)

    def test_lost_customer_tells_those_who_were_late(self):
        k = quiet({"grill": "a", "salads": "b", "coffee": "c"})
        c = seat(k, "greek_salad", "burger", patience=1.0)
        c.order[0].done = True
        k.update(1.2)
        lost = {w.id: w.stats["lost"] for w in k.workers.values()}
        self.assertEqual((k.day_stats["lost"], lost), (1, {"a": 1, "b": 0, "c": 0}))
        self.assertEqual([w for w, e in k.events if e[0] == "popup"], ["a"])
        self.assertIn((None, ("sound", "angry")), k.events)

    def test_garbage_changes_nothing(self):
        k = quiet({"grill": "a", "pizza": "b"})
        seat(k, "burger")
        before = json.dumps(k.snapshot("a"))
        rng = random.Random(4)
        for bad in GARBAGE:
            self.assertFalse(k.act(bad, "bin", "bun"))
            self.assertFalse(k.act("a", bad))
            self.assertFalse(k.act("a", bad, bad))
            self.assertFalse(k.set_bot(bad, True))
            self.assertFalse(k.set_bot("a", 1))
            for cmd in ("bin", "board", "customer"):
                self.assertFalse(k.act("a", cmd, bad), (cmd, bad))
            self.assertFalse(k.act("a", "slot", bad, 0))
            self.assertFalse(k.act("a", "slot", "grill", bad))
            json.dumps(k.snapshot(bad))
        for _ in range(3000):
            args = [rng.choice(GARBAGE) for _ in range(rng.randrange(4))]
            self.assertFalse(k.act("a", rng.choice(list(k.COMMANDS)), *args), args)
        self.assertEqual(json.dumps(k.snapshot("a")), before)

    def test_random_valid_clicks_never_break_the_books(self):
        k = Kitchen(7, ONE_EACH, "mixed", seed=2)
        rng = random.Random(1)
        while k.phase != "over":
            k.update(0.05)
            for w in list(k.workers):
                cmd = rng.choice(list(k.COMMANDS))
                args = {"bin": [rng.choice(D.ING_ORDER)], "board": [rng.randrange(4)],
                        "slot": [rng.choice(list(D.BASE_SLOTS)), rng.randrange(5)],
                        "customer": [rng.randrange(4)]}.get(cmd, [])
                k.act(w, cmd, *args)
        self.assertEqual(k.earned, sum(w.earned for w in k.workers.values()))

    def test_snapshot_is_complete_and_json_safe(self):
        k = Kitchen(5, {"grill": "a", "pizza": "a", "coffee": "bot:coffee"}, "mixed", seed=1)
        k.wallets = {"a": 70}
        k.update(30)
        do(self, k, "a", ("bin", "dough"), ("board", 2), ("bin", "patty"))
        s = k.snapshot("a")
        self.assertEqual(json.loads(json.dumps(s, allow_nan=False)), s)
        self.assertEqual(set(s), {"day", "time_left", "length", "phase", "target", "earned",
                                  "mode", "mine", "customers", "stations", "workers"})
        self.assertEqual(set(s["mine"]), {"sections", "unlocked", "earned", "money", "hand",
                                          "hand_board", "boards"})
        self.assertEqual((s["mine"]["sections"], s["mine"]["money"]), (["grill", "pizza"], 69))
        self.assertEqual(s["mine"]["hand"], {"kind": "patty", "state": "raw", "toppings": []})
        self.assertEqual(s["mine"]["boards"][2][0]["kind"], "dough")
        self.assertEqual(len(s["customers"]), 4)
        c = next(c for c in s["customers"] if c)
        self.assertEqual(set(c), {"id", "look", "patience", "max_patience", "state",
                                  "leave_timer", "order"})
        self.assertEqual(set(c["order"][0]), {"recipe", "gf", "done", "section"})
        self.assertEqual(set(s["stations"]), set(D.BASE_SLOTS))
        self.assertEqual(set(s["stations"]["grill"][0]), {"item", "elapsed", "cook_time", "owner"})
        self.assertEqual([(w["id"], w["bot"]) for w in s["workers"]],
                         [("a", False), ("bot:coffee", True)])


class Bots(unittest.TestCase):
    def test_every_section_bot_earns(self):
        for s in ALL:
            for day in (1, 7):
                k = run(Kitchen(day, {s: "bot:" + s}, "shared", seed=3))
                self.assertGreater(k.earned, 40, (s, day))
                self.assertLessEqual(k.day_stats["lost"], 1, (s, day))
                self.assertFalse(k.act("bot:" + s, "cancel"))
                self.assertFalse(k.set_bot("bot:" + s, False))

    def test_stand_in_takes_over_any_mess_and_hands_back(self):
        for seed in range(12):
            rng = random.Random(seed)
            k = Kitchen(7, {"pizza": "a", "hot": "a", "grill": "a", "salads": "b"}, "shared",
                        seed=seed)
            k.update(5)
            w = k.workers["a"]
            for b in w.boards:                  # junk on every board and in every slot
                kinds = rng.sample(sorted(w.unlocked), 3)
                b.items = [Item(x, "cooked" if D.INGREDIENTS[x][1] else "raw") for x in kinds]
            for s in w.stations:
                for slot in k.stations[s]:
                    slot.item, slot.cook_time, slot.owner = Item("patty"), 5.0, "a"
            if seed % 3 == 0:
                w.hand = Item("lamb", "cooked")
                w._origin = ("grill", 0, 7.0, 7.0, "a")
            elif seed % 3 == 1:
                w.hand_board = 1
            else:
                w.hand = Item("bun")
            self.assertTrue(k.set_bot("a", True) and k.set_bot("b", True))
            self.assertFalse(k.act("a", "cancel"))
            k.events.clear()
            for _ in range(1800):
                k.update(0.05)
            self.assertGreaterEqual(w.stats["served"], 3, seed)    # not stuck
            self.assertNotIn("a", [to for to, _ in k.events])
            self.assertTrue(k.set_bot("a", False) and k.set_bot("b", False))
            before = w.stats["served"]
            run(k)
            self.assertGreater(w.stats["served"], before)

    def test_player_dropping_in_and_out_all_day(self):
        def flicker(k, t):
            k.set_bot("a", int(t / 7) % 2 == 1)
        k = run(Kitchen(5, {"pizza": "a", "coffee": "b"}, "shared", seed=5), script=flicker)
        self.assertLessEqual(k.day_stats["lost"], 2)
        self.assertGreater(k.workers["a"].earned, 100)


class Lobby(unittest.TestCase):
    def match(self, mode="shared", n=2, **kw):
        m = Match(mode, **kw)
        for p in "abcdef"[:n]:
            self.assertTrue(m.add_player(p, p.upper()))
        return m

    def test_players(self):
        m = self.match("mixed", 6)
        self.assertFalse(m.add_player("g", "G"))
        for bad in GARBAGE[:3] + GARBAGE[8:]:
            if bad != "zz":
                self.assertFalse(m.add_player(bad, "x"))
                self.assertFalse(m.remove_player(bad))
        self.assertTrue(m.add_player("a", None))
        self.assertEqual(m.players["a"], "Cook")
        m.add_player("a", "x\n" * 50)
        self.assertEqual(len(m.players["a"]), 16)
        m.claim("a", "grill"); m.hire("a", "pizza")
        m.wallets["a"] = 77
        self.assertTrue(m.remove_player("a"))
        self.assertEqual((m.claims, m.bots), ({}, {}))
        m.add_player("a", "A")
        self.assertEqual(m.wallets["a"], 77)            # no fresh money for leaving

    def test_claims(self):
        m = self.match()
        self.assertFalse(m.can_start()[0])
        self.assertIsNone(m.start_day())
        self.assertTrue(m.claim("a", "grill"))
        self.assertTrue(m.claim("a", "coffee"))
        self.assertFalse(m.claim("b", "grill"))
        self.assertTrue(m.hire("b", "pizza"))
        self.assertFalse(m.claim("b", "pizza"))
        self.assertFalse(m.hire("b", "grill"))
        self.assertTrue(m.claim("a", "coffee"))
        self.assertEqual(m.claims, {"grill": "a"})
        self.assertEqual(m.can_start(), (True, ""))

    def test_hire_limits(self):
        m = self.match(start_money=2 * D.BOT_WAGE + 5)
        m.claim("a", "grill")
        self.assertTrue(m.hire("a", "pizza"))
        self.assertTrue(m.hire("b", "salads"))
        self.assertFalse(m.hire("b", "coffee"))
        self.assertTrue(m.hire("a", "salads"))          # shared: anyone may let a bot go
        m = self.match("versus", start_money=D.BOT_WAGE)
        self.assertTrue(m.hire("a", "pizza"))
        self.assertFalse(m.hire("a", "salads"))
        self.assertTrue(m.hire("b", "salads"))
        self.assertFalse(m.hire("b", "pizza"))
        self.assertEqual(m.wallets, {"a": D.BOT_WAGE, "b": D.BOT_WAGE})
        m.claim("a", "grill")
        m.start_day()
        self.assertEqual(m.wallets, {"a": 0, "b": 0})

    def test_buy(self):
        m = self.match("mixed", start_money=200)
        m.claim("a", "grill")
        self.assertFalse(m.buy("b", "grill"))
        self.assertTrue(m.buy("a", "grill"))
        self.assertFalse(m.buy("a", "grill"))
        self.assertTrue(m.buy("b", "speed"))
        self.assertEqual((m.wallets, m.upgrades), ({"a": 100, "b": 50}, {"grill": 1, "speed": 1}))
        self.assertEqual(len(m.start_day().stations["grill"]), 4)
        m = self.match(start_money=150)
        self.assertTrue(m.hire("a", "coffee"))
        self.assertFalse(m.buy("a", "coffee"))          # would spend the bot's wage
        m.bank = 110 + D.BOT_WAGE
        self.assertTrue(m.buy("b", "coffee"))
        self.assertEqual(m.bank, D.BOT_WAGE)

    def test_garbage_and_running_day(self):
        m = self.match("mixed")
        m.claim("a", "grill")
        before = json.dumps(m.lobby_snapshot())
        for bad in GARBAGE:
            for call in (m.claim, m.hire, m.buy):
                self.assertFalse(call(bad, "pizza"))
                self.assertFalse(call("a", bad))
        self.assertEqual(json.dumps(m.lobby_snapshot(), allow_nan=False), before)
        k = m.start_day()
        for call, x in ((m.claim, "pizza"), (m.hire, "pizza"), (m.buy, "patience")):
            self.assertFalse(call("a", x))
        self.assertIsNone(m.start_day())
        self.assertIs(m.kitchen, k)
        for bad in ("x", None, []):
            self.assertRaises(ValueError, Match, bad)
        self.assertEqual(Match("shared", ["hard"]).difficulty, "normal")

    def test_lobby_target_is_the_days_target(self):
        for mode in MODES:
            m = self.match(mode, difficulty="hard")
            self.assertEqual(m.lobby_snapshot()["target"], 0)
            m.claim("a", "grill"); m.hire("b", "coffee")
            target = m.lobby_snapshot()["target"]
            self.assertEqual(target == 0, mode == "versus")
            self.assertEqual(m.start_day().target, target)


class Money(unittest.TestCase):
    def setup_match(self, mode):
        m = Match(mode, start_money=150)
        for p in "abc":
            m.add_player(p, p.upper())
        m.claim("a", "grill"); m.claim("b", "salads"); m.hire("b", "coffee")
        return m

    def test_shared(self):
        m = self.setup_match("shared")
        r = finished(m, a=300, b=100, bot_coffee=80)
        json.dumps(r, allow_nan=False)
        self.assertEqual(m.bank, 150 - D.BOT_WAGE + 480)
        self.assertEqual((r["bank"], r["winner"], r["next_day"], m.day), (m.bank, None, True, 2))
        self.assertEqual([x["pid"] for x in r["rows"]], ["a", "b"])

    def test_mixed(self):
        m = self.setup_match("mixed")
        r = finished(m, a=300, b=100, bot_coffee=80)
        self.assertEqual(m.wallets, {"a": 450, "b": 150 - D.BOT_WAGE + 180, "c": 150})
        b = r["rows"][1]
        self.assertEqual((b["profit"], b["wages"], b["revenue"], b["sections"], b["bots"]),
                         (180 - D.BOT_WAGE, D.BOT_WAGE, 180, ["salads"], ["coffee"]))
        self.assertEqual((r["winner"], b["week"]), ("a", b["profit"]))
        self.assertEqual(set(b), {"pid", "name", "sections", "bots", "served", "revenue", "tips",
                                  "supplies", "wages", "profit", "week"})
        r = finished(m, a=5)                            # goal missed: same day, takings kept
        self.assertEqual((r["goal_met"], r["next_day"], m.day), (False, False, 2))
        self.assertEqual(m.wallets["a"], 455)
        self.assertEqual(r["rows"][0]["week"], 305)

    def test_versus_always_moves_on(self):
        m = self.setup_match("versus")
        r = finished(m, a=10, b=5)
        self.assertEqual((r["next_day"], r["target"], m.day, r["winner"]), (True, 0, 2, "a"))

    def test_settles_once_and_survives_leavers(self):
        m = self.setup_match("mixed")
        k = m.start_day()
        k.workers["b"].stats["revenue"] = 90
        m.remove_player("b")
        first = m.finish_day(k)
        self.assertIs(m.finish_day(k), first)
        self.assertEqual(m.wallets["b"], 150 - D.BOT_WAGE + 90)
        self.assertEqual(m.bots, {})
        self.assertEqual({r["name"] for r in first["rows"]}, {"A", "B"})

    def test_unaffordable_bots_are_let_go(self):
        m = Match("versus", start_money=2 * D.BOT_WAGE)
        m.add_player("a", "A")
        m.claim("a", "grill"); m.hire("a", "pizza"); m.hire("a", "coffee")
        finished(m, a=D.BOT_WAGE)
        self.assertEqual(m.bots, {"pizza": "a"})


class Balance(unittest.TestCase):
    SEEDS = range(6)

    def days(self, crew, day, mode="shared"):
        return [run(Kitchen(day, crew, mode, seed=s), seed=s) for s in self.SEEDS]

    def test_crews_can_win_but_must_work(self):
        crews = [("1 player, " + s, {s: "a"}) for s in ALL] + [
            ("2 players x3", {s: "ab"[i % 2] for i, s in enumerate(ALL)}),
            ("6 players x1", ONE_EACH)]
        for name, crew in crews:
            for day in (1, 4, 7):
                games = self.days(crew, day)
                mean = sum(k.earned for k in games) / len(games)
                if os.environ.get("BALANCE"):
                    print(f"{name}, day {day}: {mean:.0f}/{games[0].target}")
                self.assertGreaterEqual(sum(k.goal_met for k in games), len(games) - 1, (name, day))
                self.assertLess(mean, games[0].target * 2.2, (name, day))

    def test_more_sections_more_profit_more_lost(self):
        few, many = self.days({"grill": "a"}, 7), self.days(dict.fromkeys(ALL, "a"), 7)
        def mean(games, f):
            return sum(map(f, games)) / len(games)
        self.assertGreater(mean(many, lambda k: k.earned), 1.5 * mean(few, lambda k: k.earned))
        self.assertGreater(mean(many, lambda k: k.day_stats["lost"]),
                           mean(few, lambda k: k.day_stats["lost"]))

    def test_versus_sections_are_even(self):
        total = dict.fromkeys(ALL, 0)
        for day in (1, 4, 7):
            for k in self.days(ONE_EACH, day, "versus"):
                for s in ALL:
                    total[s] += k.workers["p" + s].earned
        self.assertGreater(min(total.values()), 0.65 * max(total.values()), total)

    def test_hired_bot_is_a_small_net_gain(self):
        net = [k.workers["bot:" + s].earned - D.BOT_WAGE for s in ALL for day in (1, 4, 7)
               for k in self.days({"grill" if s != "grill" else "salads": "a", s: "bot:" + s}, day)]
        self.assertTrue(0 < sum(net) / len(net) < 50, sum(net) / len(net))
        self.assertGreater(sum(n > 0 for n in net), len(net) * 0.6)

    def test_full_weeks(self):
        shapes = [["fryers grill salads pizza hot coffee".split()],
                  [["grill"], ["pizza", "coffee"]], [["fryers"]], [[s] for s in ALL]]
        for mode in MODES:
            for shape in shapes:
                m = Match(mode)
                for i, sections in enumerate(shape):
                    m.add_player(str(i), "P")
                    for s in sections:
                        self.assertTrue(m.claim(str(i), s))
                    for s in ALL:
                        if not any(s in x for x in shape) and m.hire(str(i), s):
                            break
                played = 0
                while m.day <= 7:
                    self.assertTrue(m.can_start()[0])
                    before = m.bank + sum(m.wallets.values())
                    k = m.start_day(seed=played)
                    run(k, seed=played)
                    r = m.finish_day(k)
                    self.assertEqual(m.bank + sum(m.wallets.values()) - before,
                                     sum(x["profit"] for x in r["rows"]))
                    self.assertEqual(r["earned"], sum(x["profit"] + x["wages"] for x in r["rows"]))
                    json.dumps([r, m.lobby_snapshot()], allow_nan=False)
                    for u in ("speed", "grill", "patience"):
                        m.buy("0", u)
                    played += 1
                    self.assertLess(played, 12, (mode, shape))


if __name__ == "__main__":
    unittest.main()
