# George's Restaurant - Apollo Bay

A pygame cooking game: cook, plate up and serve a hungry queue at George's on the Great Ocean Road.

**In a browser:** download `georges_restaurant.html` and open it. Nothing to install, and it works offline.

**With Python:**

```
pip install -r requirements.txt
python main.py
```

Python 3.10 or newer. Click ingredients, stations, boards and customers; "How to play" in the game covers the rest.
Progress is saved in `save.json` next to `main.py`. Tests: `python -m unittest`.

## What is real and what is invented

This is an unofficial fan game, not affiliated with the restaurant.

- **From public photos and listings:** the charcoal gabled front, white lettering, tartan valance, glass rail and timber
  tables; the "George" wall, menu boards, price discs, neon sign, chef statue, white brick and black chairs; staff polo
  shirts; steel platters; the dishes; gluten-free pizza bases for $2 extra. All art is drawn in code; no photo is included.
- **Invented:** every person, the recipes, the exact room layout and the prices (kept around the quoted A$20-40 per person).

## Code

`georges/data.py` menu, balance and layout; `sim.py` rules (no pygame); `app.py` screens and input;
`art_scene.py`, `art_food.py` drawing, on the `pixel.py` grid and palette; `sound.py` synthesised audio. Module interfaces are in `CONTRACT.md`.

`georges_restaurant.html` is generated: run `python web/build.py` after changing the game. It bundles
[Pyodide](https://pyodide.org) (MPL-2.0) and [pygame-ce](https://pyga.me) (LGPL-2.1). Fonts in `georges/fonts` are under the SIL Open Font License.
