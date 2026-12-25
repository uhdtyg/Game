import asyncio
import json
import os
import struct
import unittest

from georges import hostlib


class FakeSock:
    backed_up = False

    def __init__(self):
        self.sent, self.closed = [], False

    def send(self, m):
        self.sent.append(json.loads(json.dumps(m)))

    def close(self):
        self.closed = True

    def last(self, kind):
        return next((m for m in reversed(self.sent) if m["t"] == kind), None)


class RoomTest(unittest.TestCase):
    def setUp(self):
        self.room = hostlib.Room()

    def join(self, name="Ann", token=None, local=False):
        s = FakeSock()
        return self.room.join(s, name, token, local), s

    def test_full_names_and_boss(self):
        people = [self.join("Ann")[0] for _ in range(6)]
        self.assertIsNone(self.join("Bob")[0])
        self.assertEqual(len({p.name for p in people}), 6)
        self.assertEqual(self.room.boss, people[0].pid)

    def test_host_computer_is_boss(self):
        self.join("Far")
        near, _ = self.join("Near", local=True)
        self.assertEqual(self.room.boss, near.pid)

    def test_only_boss_sets_up_and_starts(self):
        a, _ = self.join("A")
        b, _ = self.join("B")
        self.room.handle(b, {"t": "claim", "s": "grill"})
        self.room.handle(b, {"t": "setup", "mode": "versus", "difficulty": "hard"})
        self.room.handle(b, {"t": "start"})
        self.assertEqual((self.room.match.mode, self.room.phase), ("mixed", "lobby"))
        self.room.handle(a, {"t": "setup", "mode": "versus", "difficulty": "hard"})
        self.assertEqual(self.room.match.mode, "versus")
        self.assertEqual(self.room.match.claims, {"grill": b.pid})     # picks survive a change of settings
        self.room.handle(a, {"t": "start"})
        self.assertEqual(self.room.phase, "play")

    def test_start_needs_a_section(self):
        a, s = self.join()
        self.room.handle(a, {"t": "start"})
        self.assertEqual(self.room.phase, "lobby")
        self.assertTrue(s.last("error"))

    def test_leave_and_return_keeps_station(self):
        a, _ = self.join("A")
        b, sb = self.join("B")
        self.room.handle(b, {"t": "claim", "s": "grill"})
        self.room.handle(a, {"t": "claim", "s": "fryers"})
        self.room.handle(a, {"t": "start"})
        self.room.leave(b, sb)
        self.assertTrue(self.room.kitchen.workers[b.pid].brain)
        again, s2 = self.join("B", token=b.token)
        self.assertIs(again, b)
        self.assertFalse(self.room.kitchen.workers[b.pid].brain)
        self.room.leave(b, sb)              # the old connection closing late changes nothing
        self.assertTrue(b.online)
        self.room.leave(b, s2)
        self.assertIs(self.join("B")[0], b)  # by name, after closing the browser
        self.assertIsNot(self.join("A")[0], a)  # but never someone who is still here

    def test_whole_day_reaches_results_then_lobby(self):
        a, s = self.join("A")
        self.room.handle(a, {"t": "claim", "s": "salads"})
        self.room.handle(a, {"t": "start"})
        self.room.handle(a, {"t": "act", "c": "bin", "a": ["lettuce"]})
        self.assertEqual(s.last("play")["snap"]["mine"]["hand"]["kind"], "lettuce")
        late, sl = self.join("Late")
        self.assertTrue(sl.last("watch"))
        for _ in range(5000):
            self.room.tick(0.1)
        self.assertEqual(self.room.phase, "results")
        self.assertTrue(s.last("results")["results"]["rows"])
        self.room.handle(late, {"t": "lobby"})
        self.assertEqual(self.room.phase, "results")
        self.room.handle(a, {"t": "lobby"})
        self.assertEqual(self.room.phase, "lobby")

    def test_day_waits_when_everyone_is_gone(self):
        a, s = self.join()
        self.room.handle(a, {"t": "claim", "s": "grill"})
        self.room.handle(a, {"t": "start"})
        self.room.leave(a, s)
        before = self.room.kitchen.time_left
        self.room.tick(1)
        self.assertEqual(self.room.kitchen.time_left, before)

    def test_garbage_is_ignored(self):
        a, _ = self.join()
        junk = [None, 3, "x", [], {}, {"t": []}, {"t": "claim"}, {"t": "claim", "s": {}}, {"t": "buy", "u": [1]},
                {"t": "hire", "s": 5}, {"t": "setup", "mode": [], "difficulty": None}, {"t": "act", "c": {}, "a": [{}]},
                {"t": "act", "c": "__init__", "a": []}, {"t": "act", "c": "slot", "a": ["grill", 1e400]},
                {"t": "act", "c": "slot", "a": "ab"}]
        for m in junk:
            self.room.handle(a, m)
        self.room.handle(a, {"t": "claim", "s": "grill"})
        self.room.handle(a, {"t": "start"})
        for m in junk:
            self.room.handle(a, m)
        self.assertEqual(self.room.phase, "play")


class ServerTest(unittest.TestCase):
    def request(self, text, frames=()):
        """Real sockets on this machine; returns everything the server answered."""
        async def go():
            srv = hostlib.Server(hostlib.Room(), b"<head></head>page")
            server = await asyncio.start_server(srv.client, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.write(text.replace("PORT", str(port)).encode())
            for f in frames:
                w.write(f)
            out = b""
            try:
                while True:
                    part = await asyncio.wait_for(r.read(65536), 0.4)
                    if not part:
                        break
                    out += part
            except asyncio.TimeoutError:
                pass
            w.close()
            server.close()
            return out
        return asyncio.run(go())

    UPGRADE = ("GET /ws HTTP/1.1\r\nHost: 127.0.0.1:PORT\r\nUpgrade: websocket\r\nOrigin: {}\r\n"
               "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")

    @staticmethod
    def frame(data, masked=True):
        key = os.urandom(4)
        head = bytes([0x81]) + (bytes([128 * masked | len(data)]) if len(data) < 126
                                else bytes([128 * masked | 126]) + struct.pack("!H", len(data)))
        return head + (key + bytes(c ^ key[i % 4] for i, c in enumerate(data)) if masked else data)

    def test_serves_only_the_page(self):
        out = self.request("GET / HTTP/1.1\r\nHost: 127.0.0.1:PORT\r\n\r\n")
        self.assertIn(b"200 OK", out)
        self.assertIn(b"GEORGES_HOST", out)
        for path in ("/../host.py", "/etc/passwd", "/georges/team.py"):
            self.assertIn(b"404", self.request(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:PORT\r\n\r\n"))

    def test_other_sites_are_refused(self):
        self.assertIn(b"403", self.request("GET / HTTP/1.1\r\nHost: evil.example\r\n\r\n"))
        self.assertIn(b"403", self.request(self.UPGRADE.format("http://evil.example")))

    def test_join_over_websocket(self):
        out = self.request(self.UPGRADE.format("http://127.0.0.1:PORT"), [self.frame(b'{"t":"join","name":"Ann"}')])
        self.assertIn(b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", out)     # the example key from RFC 6455
        self.assertIn(b'"hello"', out)
        self.assertIn(b'"lobby"', out)

    def test_bad_frames_end_quietly(self):
        up = self.UPGRADE.format("http://127.0.0.1:PORT")
        for bad in (self.frame(b"{}", masked=False), self.frame(b"x" * 5000), self.frame(b"\xff\xfe"),
                    self.frame(b"not json"), self.frame(b"[" * 4000), os.urandom(50)):
            self.assertIn(b"101", self.request(up, [bad])[:20])


if __name__ == "__main__":
    unittest.main()
