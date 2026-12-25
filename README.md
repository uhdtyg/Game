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

- **From public listings and review summaries:** 111 Great Ocean Road location, cafeteria feel, ordering at a counter,
  outdoor tables, fish and chips, Angus burger, lamb souvlaki, Greek salad, Hawaiian, BBQ chicken and seafood pizzas,
  steak sandwich, creamy pasta, roast chicken, and gluten-free pizza bases for $2 extra.
- **Invented:** recipes, individual prices (kept around the quoted A$20-40 per person), sign, colours and layout.
  No photos or itemised price list could be found.

## Code

`georges/data.py` menu, balance and layout; `sim.py` rules (no pygame); `app.py` screens and input;
`art_scene.py`, `art_food.py` drawing; `sound.py` synthesised audio. Module interfaces are in `CONTRACT.md`.

`georges_restaurant.html` is generated: run `python web/build.py` after changing the game. It bundles
[Pyodide](https://pyodide.org) (MPL-2.0) and [pygame-ce](https://pyga.me) (LGPL-2.1).
