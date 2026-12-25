"""Host a multiplayer kitchen for everyone on your Wi-Fi:  python3 host.py"""
import pathlib
import pkgutil
import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer. You have " + sys.version.split()[0])

from georges import hostlib  # noqa: E402

if __name__ == "__main__":
    built = pathlib.Path(__file__).with_name("georges_restaurant.html")
    page = built.read_bytes() if built.exists() else pkgutil.get_data("georges", "page.html")  # packed in the .pyz
    hostlib.main(page, open_browser="--no-browser" not in sys.argv)
