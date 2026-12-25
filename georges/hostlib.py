"""Same-Wi-Fi multiplayer host: serves the game page and runs the kitchen for up to six players.

Standard library only, Python 3.9+. The host owns every rule (team.py); browsers only draw what
they are sent and report clicks, so nothing a browser sends is trusted.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import socket
import struct
import sys
import time
import webbrowser

from .room import Room

MAX_MESSAGE = 4096          # nothing a player sends is longer than this
TICK = 1 / 30
WS_KEY = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# ------------------------------------------------------------------ websocket
class Socket:
    """The small part of RFC 6455 this game needs."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.open = True

    def _frame(self, op, data):
        n = len(data)
        if n < 126:
            head = struct.pack("!BB", 0x80 | op, n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x80 | op, 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | op, 127, n)
        if self.open:
            self.writer.write(head + data)

    @property
    def backed_up(self):
        return self.writer.transport.get_write_buffer_size() > 200_000

    def send(self, message):
        self._frame(1, json.dumps(message, separators=(",", ":")).encode())

    def close(self):
        if self.open:
            self._frame(8, b"")
            self.open = False
            self.writer.close()

    async def receive(self):
        """Next text message, or None when the connection ends or misbehaves."""
        parts = b""
        while True:
            try:
                b0, b1 = await self.reader.readexactly(2)
                n = b1 & 127
                if n == 126:
                    n = struct.unpack("!H", await self.reader.readexactly(2))[0]
                elif n == 127:
                    n = struct.unpack("!Q", await self.reader.readexactly(8))[0]
                if not b1 & 128 or n + len(parts) > MAX_MESSAGE:
                    return None
                mask = await self.reader.readexactly(4)
                body = bytes(c ^ mask[i & 3] for i, c in enumerate(await self.reader.readexactly(n)))
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                return None
            op = b0 & 15
            if op == 8:
                return None
            if op == 9:
                self._frame(10, body)
            elif op in (0, 1):
                parts += body
                if b0 & 128:
                    try:
                        return parts.decode()
                    except UnicodeDecodeError:
                        return None


# --------------------------------------------------------------------- server
class Server:
    def __init__(self, room, page):
        self.room = room
        # Tells the page it came from a host, so it offers to join instead of explaining how to.
        self.page = page.replace(b"<head>", b"<head><script>window.GEORGES_HOST = true;</script>", 1)

    @staticmethod
    def allowed_host(host):
        """Only plain addresses and local names: stops other websites reaching this host by DNS tricks."""
        name = host.rsplit(":", 1)[0].strip("[]").lower() if host else ""
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return name == "localhost" or name.endswith(".local")

    async def client(self, reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            lines = head.decode("latin-1").split("\r\n")
            method, path = lines[0].split(" ")[:2]
            fields = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:] if l)}
            host = fields.get("host", "")
            if not self.allowed_host(host):
                self.reply(writer, "403 Forbidden", b"")
            elif path == "/ws" and fields.get("upgrade", "").lower() == "websocket":
                if fields.get("origin", "").split("://")[-1] != host or "sec-websocket-key" not in fields:
                    self.reply(writer, "403 Forbidden", b"")
                else:
                    accept = base64.b64encode(hashlib.sha1(fields["sec-websocket-key"].encode() + WS_KEY).digest())
                    writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                                 b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n")
                    await self.play(Socket(reader, writer))
            elif method == "GET" and path.split("?")[0] == "/":
                self.reply(writer, "200 OK", self.page)
            else:
                self.reply(writer, "404 Not Found", b"")
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError,
                ConnectionError, OSError, ValueError):
            pass
        finally:
            writer.close()

    @staticmethod
    def reply(writer, status, body):
        writer.write((f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
                      f"Content-Length: {len(body)}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n").encode())
        writer.write(body)

    async def play(self, sock):
        peer = sock.writer.get_extra_info("peername")
        local = bool(peer) and ipaddress.ip_address(peer[0].split("%")[0]).is_loopback
        player = None
        try:
            while True:
                text = await sock.receive()
                if text is None:
                    return
                try:
                    msg = json.loads(text)
                except (ValueError, RecursionError):
                    return
                if player:
                    self.room.handle(player, msg)
                elif isinstance(msg, dict) and msg.get("t") == "join":
                    player = self.room.join(sock, msg.get("name", ""), msg.get("token"), local)
                    if player is None:
                        sock.send({"t": "error", "text": "This kitchen is full (6 players)", "fatal": True})
                        return
        finally:
            if player:
                self.room.leave(player, sock)
            sock.close()

    async def clock(self):
        last = time.monotonic()
        while True:
            await asyncio.sleep(TICK)
            now = time.monotonic()
            self.room.tick(min(now - last, 0.25))
            last = now

    async def run(self, port, ready):
        for p in range(port, port + 20):
            try:
                server = await asyncio.start_server(self.client, "0.0.0.0", p, limit=65536)
                break
            except OSError:
                if p == port + 19:
                    raise
        ready(p)
        async with server:
            await self.clock()


def lan_address():
    """This computer's address on the Wi-Fi. Opens a UDP socket but sends nothing."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.255.255", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main(page, port=8000, open_browser=True):
    room = Room()

    def ready(p):
        room.address = f"http://{lan_address()}:{p}"
        print("\n  GEORGE'S is open!\n")
        print(f"  You:                     http://localhost:{p}")
        print(f"  Others on your Wi-Fi:    {room.address}\n")
        print("  Keep this window open while you play. Press Control-C to close the kitchen.\n", flush=True)
        if open_browser:
            webbrowser.open(f"http://localhost:{p}")

    try:
        asyncio.run(Server(room, page).run(port, ready))
    except KeyboardInterrupt:
        print("\n  Kitchen closed. Thanks for playing!")
        sys.exit(0)
