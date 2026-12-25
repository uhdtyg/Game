"""Pack the whole game into one page:  python web/build.py  ->  site/georges_restaurant.html

The page needs no server, install or internet: Python (Pyodide), pygame-ce, the game and its
rendered sounds are all inside it. Downloads are cached in web/cache and checked by hash.
"""
import array
import base64
import gzip
import hashlib
import io
import json
import struct
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
VERSION = "0.29.0"
WHEEL = "pygame_ce-2.5.6.dev2-cp313-cp313-pyodide_2025_0_wasm32.whl"
SOURCES = {
    f"pyodide-{VERSION}.tgz": (f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz",
                               "52ea0e976b6e8373ef911f21cb3751ea50b03eb423b093fbfa21ffc27e842f01"),
    "peerjs-1.5.5.tgz": ("https://registry.npmjs.org/peerjs/-/peerjs-1.5.5.tgz", "6fa731967a78df79e6f6a94b5e4339765e2eebadd911b3d981c9606d0a8903d0"),
    WHEEL: (f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/{WHEEL}",
            "f1f347c4ccd9a4ec1978e4aea247ccb65f0f90a395f75d6e190efdcf170ef480"),
}


def fetch(name):
    url, sha = SOURCES[name]
    path = HERE / "cache" / name
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(url) as r:
            path.write_bytes(r.read())
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise SystemExit(f"{path} does not match its expected hash; delete it and try again")
    return data


def sounds():
    from georges import sound
    clips = {name: sound._finish(buf, peak) for name, peak, buf in sound._effects()}
    music, peak = sound._render_music()
    top = max(max(music), -min(music))
    clips["music"] = [s * peak / top for s in music]
    head, pcm = {}, array.array("h")
    for name, buf in clips.items():
        head[name] = [len(pcm), len(buf)]
        pcm.extend(int(s * 32767) for s in buf)
    text = json.dumps(head).encode()
    text += b" " * (-(4 + len(text)) % 4)
    return struct.pack("<I", len(text)) + text + pcm.tobytes()


def game_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for p in sorted((ROOT / "georges").glob("*.py")):
            z.write(p, f"georges/{p.name}")
        for p in sorted((ROOT / "georges/fonts").iterdir()):
            z.write(p, f"georges/fonts/{p.name}")
        z.write(HERE / "web_main.py", "web_main.py")
    return out.getvalue()


def main():
    with tarfile.open(fileobj=io.BytesIO(fetch(f"pyodide-{VERSION}.tgz"))) as tar:
        parts = {n: tar.extractfile(f"package/{n}").read() for n in
                 ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")}
    with tarfile.open(fileobj=io.BytesIO(fetch("peerjs-1.5.5.tgz"))) as tar:
        parts["peerjs.min.js"] = tar.extractfile("package/dist/peerjs.min.js").read()
    parts[WHEEL] = fetch(WHEEL)
    parts["game.zip"] = game_zip()
    parts["sounds.bin"] = sounds()
    packed = {n: base64.b64encode(gzip.compress(d, 9, mtime=0)).decode() for n, d in parts.items()}
    page = (HERE / "page.html").read_text("utf-8").replace("WHEEL", WHEEL)
    page = page.replace("/*FILES*/{}", json.dumps(packed))
    out = ROOT / "site/georges_restaurant.html"
    out.write_text(page, "utf-8")
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB)")
    # The multiplayer host as one runnable file: python3 georges_multiplayer.pyz
    host = ROOT / "georges_multiplayer.pyz"
    with zipfile.ZipFile(host, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("__init__", "data", "sim", "team", "room", "hostlib"):
            z.write(ROOT / f"georges/{name}.py", f"georges/{name}.py")
        z.write(ROOT / "host.py", "__main__.py")
        z.write(out, "georges/page.html")
    print(f"{host} ({host.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
