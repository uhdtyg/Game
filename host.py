"""Host a multiplayer kitchen for everyone on your Wi-Fi:  python3 host.py"""
import pathlib
import pkgutil
import shlex
import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer. You have " + sys.version.split()[0])

from georges import hostlib  # noqa: E402


def make_launcher(program):
    """A Mac icon beside the game that starts it with a double-click. Made here, so macOS trusts it."""
    icon = program.parent / "Play Georges.command"
    script = f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(program))}\n"
    try:
        if not icon.exists() or icon.read_text("utf-8") != script:
            icon.write_text(script, "utf-8")
            icon.chmod(0o755)
        print(f'\n  Next time, just double-click "{icon.name}" in the folder "{program.parent.name}".')
    except (OSError, UnicodeError):
        pass                    # read-only folder: starting from Terminal still works


if __name__ == "__main__":
    if sys.platform == "darwin":
        make_launcher(pathlib.Path(sys.argv[0]).resolve())
    built = pathlib.Path(__file__).with_name("site") / "georges_restaurant.html"
    page = built.read_bytes() if built.exists() else pkgutil.get_data("georges", "page.html")  # packed in the .pyz
    hostlib.main(page, open_browser="--no-browser" not in sys.argv)
