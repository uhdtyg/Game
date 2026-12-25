# George's Restaurant - Apollo Bay

A pygame cooking game: cook, plate up and serve a hungry queue at George's on the Great Ocean Road.

**In a browser:** open `site/georges_restaurant.html`, on a computer, phone or tablet. Nothing to install; playing alone works offline.

**Together online, 1-6 players:** choose "Play together", then "Host a kitchen", and share the room code or invite link.
The host's browser runs the kitchen, so it must stay open. Browsers connect to each other directly (WebRTC), which means
players' devices can see each other's IP address; the free [PeerJS](https://peerjs.com) service introduces them and relays
where a direct connection is not possible.

**On Vercel:** import this repository; `vercel.json` publishes the `site` folder and nothing else.

**With Python:**

```
pip install -r requirements.txt
python main.py
```

**Together on one Wi-Fi without internet:** one person downloads `georges_multiplayer.pyz` and runs
`python3 georges_multiplayer.pyz` (Python 3.9 or newer, nothing to install). It opens the game and prints the address
the others type into their browsers. On a Mac it also makes a "Play Georges" icon to double-click next time. Pick one section or several, hire bots for the rest, or leave them closed.
Money can be a team goal with own profits, one shared bank, or versus. If someone drops out, a bot covers until they return.
Anyone on the same network can join while it runs, so host at home rather than on public Wi-Fi.

Python 3.10 or newer for `main.py`. Click ingredients, stations, boards and customers; "How to play" in the game covers the rest.
Progress is saved in `save.json` next to `main.py`. Tests: `python -m unittest`.

## What is real and what is invented

This is an unofficial fan game, not affiliated with the restaurant.

- **From public photos and listings:** the charcoal gabled front, white lettering, tartan valance, glass rail and timber
  tables; the "George" wall, menu boards, price discs, neon sign, chef statue, white brick and black chairs; staff polo
  shirts; steel platters; the dishes; gluten-free pizza bases for $2 extra. All art is drawn in code; no photo is included.
- **Invented:** every person, the recipes, the exact room layout and the prices (kept around the quoted A$20-40 per person).

## Code

`georges/data.py` menu, balance and layout; `sim.py` rules (no pygame); `app.py` screens and input;
`art_scene.py`, `art_food.py` drawing, on the `pixel.py` grid and palette; `sound.py` synthesised audio.
Multiplayer: `team.py` rules and bots, `room.py` lobby and day, `hostlib.py` Wi-Fi server, `web/` online rooms, `net.py` client, `multi.py` screens; `python host.py` runs it from source. Module interfaces are in `CONTRACT.md`.

`site/georges_restaurant.html` and `georges_multiplayer.pyz` are generated: run `python web/build.py` after changing the game. It bundles
[Pyodide](https://pyodide.org) (MPL-2.0), [PeerJS](https://peerjs.com) (MIT) and [pygame-ce](https://pyga.me) (LGPL-2.1). Fonts in `georges/fonts` are under the SIL Open Font License.
