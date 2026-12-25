"""Client side of multiplayer: a stand-in for sim.Game that shows the host's kitchen.

`link` is anything with send(dict) and poll() -> list of dicts; the browser one is in web/web_main.py.
"""
from . import data as D, sim


def _item(d):
    return d and sim.Item(d["kind"], d["state"], list(d["toppings"]))


class RemoteGame:
    """Same attributes and click methods as sim.Game. Clicks go to the host; its answer is the next snapshot."""

    board_match = sim.Game.board_match

    def __init__(self, link, pid, snap):
        self.link, self.pid = link, pid
        self.events = []
        self.apply(snap)

    def apply(self, s):
        self.day, self.phase, self.mode = s["day"], s["phase"], s["mode"]
        self.time_left, self.length = s["time_left"], s["length"]
        self.target, self.earned = s["target"], s["earned"]
        me = s["mine"]
        self.sections, self.unlocked = me["sections"], set(me["unlocked"])
        self.my_earned, self.money = me["earned"], me["money"]
        self.hand, self.hand_board = _item(me["hand"]), me["hand_board"]
        self.boards = [sim.Board([_item(i) for i in b]) for b in me["boards"]]
        self.workers = s["workers"]
        self.customers = [c and sim.Customer(
            c["id"], c["look"], [sim.OrderItem(o["recipe"], o["gf"], o["done"]) for o in c["order"]],
            c["patience"], c["max_patience"], c["state"], c["leave_timer"]) for c in s["customers"]]
        self.stations = {}
        for name, slots in s["stations"].items():
            self.stations[name] = [sim.CookSlot(_item(x["item"]), x["elapsed"], x["cook_time"]) for x in slots]
            for slot, x in zip(self.stations[name], slots):
                slot.owner = x["owner"]

    @property
    def goal_met(self):
        return self.earned >= self.target

    @property
    def my_stations(self):
        return {st for s in self.sections for st in D.SECTIONS[s][1]}

    @property
    def open_stations(self):
        return {st for w in self.workers for s in w["sections"] for st in D.SECTIONS[s][1]}

    def update(self, dt):
        """Keep bars moving smoothly between snapshots."""
        self.time_left = max(0.0, self.time_left - dt)
        for slots in self.stations.values():
            for slot in slots:
                if slot.item:
                    slot.elapsed += dt
        for c in self.customers:
            if c and c.state == "waiting":
                c.patience = max(0.0, c.patience - dt)

    def _act(self, cmd, *args):
        self.link.send({"t": "act", "c": cmd, "a": list(args)})
        return True

    def click_bin(self, ing):
        return self._act("bin", ing)

    def click_slot(self, station, i):
        return self._act("slot", station, i)

    def click_board(self, i):
        return self._act("board", i)

    def click_customer(self, i):
        return self._act("customer", i)

    def click_trash(self):
        return self._act("trash")

    def cancel(self):
        return self._act("cancel")
