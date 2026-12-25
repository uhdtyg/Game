"""Shared game data and layout. Every other module builds on this file."""

TITLE = "George's Restaurant - Apollo Bay"
W, H = 1280, 720
FPS = 60

# ---------------------------------------------------------------- ingredients
# id: (label, station that cooks it or None, cook seconds, supply cost $)
INGREDIENTS = {
    "fish":      ("Fish",       "fryer", 7.0, 3),
    "chips":     ("Chips",      "fryer", 5.0, 1),
    "patty":     ("Beef patty", "grill", 6.0, 2),
    "steak":     ("Steak",      "grill", 7.0, 4),
    "lamb":      ("Lamb",       "grill", 7.0, 3),
    "roast":     ("Whole chook", "oven", 10.0, 4),
    "pasta":     ("Pasta",      "pot",   7.0, 1),
    "dough":     ("Pizza base", None, 0, 1),
    "gf_dough":  ("GF base",    None, 0, 2),
    "prawns":    ("Prawns",     None, 0, 3),
    "chicken":   ("BBQ chicken", None, 0, 2),
    "ham":       ("Ham",        None, 0, 1),
    "pineapple": ("Pineapple",  None, 0, 1),
    "bun":       ("Burger bun", None, 0, 1),
    "bread":     ("Toast",      None, 0, 1),
    "pita":      ("Pita",       None, 0, 1),
    "lettuce":   ("Lettuce",    None, 0, 0),
    "tomato":    ("Tomato",     None, 0, 0),
    "cheese":    ("Cheese",     None, 0, 1),
    "lemon":     ("Lemon",      None, 0, 0),
    "olives":    ("Olives",     None, 0, 1),
    "feta":      ("Feta",       None, 0, 1),
    "tzatziki":  ("Tzatziki",   None, 0, 0),
    "cream":     ("Cream sauce", None, 0, 1),
    "coffee":    ("Coffee",     "coffee", 4.0, 1),
    "milk":      ("Milk",       "coffee", 4.0, 1),
    "choc":      ("Choc powder", None, 0, 0),
    "cup":       ("Cup",        None, 0, 0),
}
ING_ORDER = list(INGREDIENTS)
DOUGHS = ("dough", "gf_dough")
PIZZA_BAKE = 9.0        # seconds for an assembled pizza in the oven
BURN_FACTOR = 2.0       # item burns at cook_time * BURN_FACTOR

# -------------------------------------------------------------------- recipes
# id: (menu name, price $, [components], unlock day, is_pizza)
# Dishes are ones diners mention at the real George's. Prices are made up to sit
# around the A$20-40 per person that listings quote; they are not the real menu's.
RECIPES = {
    "fish_chips":    ("Fish & Chips",      22, ["fish", "chips", "lemon"], 1, False),
    "burger":        ("Angus Burger",      20, ["bun", "patty", "cheese", "lettuce"], 1, False),
    "souvlaki":      ("Lamb Souvlaki",     21, ["pita", "lamb", "tomato", "tzatziki"], 2, False),
    "greek_salad":   ("Greek Salad",       18, ["lettuce", "tomato", "olives", "feta"], 2, False),
    "hawaiian":      ("Hawaiian Pizza",    24, ["dough", "cheese", "ham", "pineapple"], 3, True),
    "bbq_pizza":     ("BBQ Chicken Pizza", 26, ["dough", "cheese", "chicken"], 3, True),
    "steak_sanga":   ("Steak Sandwich",    24, ["bread", "steak", "lettuce", "tomato"], 4, False),
    "seafood_pizza": ("Seafood Pizza",     29, ["dough", "cheese", "prawns", "lemon"], 5, True),
    "pasta":         ("Creamy Pasta",      23, ["pasta", "cream", "cheese"], 5, False),
    "roast_chicken": ("Roast Chicken",     27, ["roast", "lettuce", "tomato"], 6, False),
    "bowl_chips":    ("Bowl of Chips",     11, ["chips"], 2, False),
    "seafood_basket": ("Seafood Basket",   30, ["fish", "chips", "prawns"], 5, False),
    "chicken_salad": ("Chicken Salad",     20, ["lettuce", "tomato", "chicken"], 3, False),
    "dips":          ("Dips & Pita",       16, ["pita", "tzatziki", "olives"], 4, False),
    "flat_white":    ("Flat White",        10, ["cup", "coffee", "milk"], 2, False),
    "cappuccino":    ("Cappuccino",        11, ["cup", "coffee", "milk", "choc"], 3, False),
    "hot_choc":      ("Hot Chocolate",     10, ["cup", "milk", "choc"], 4, False),
}
GF_UNLOCK_DAY = 4       # from here some pizzas are ordered gluten free ...
GF_EXTRA = 2            # ... for an extra $2, as at the real place


# ------------------------------------------------------------------- sections
# Multiplayer: each section is run by one player or bot. id: (name, stations, dishes, colour)
SECTIONS = {
    "fryers": ("Fryers",         ("fryer",),       ("fish_chips", "bowl_chips", "seafood_basket"), (224, 164, 74)),
    "grill":  ("Grill",          ("grill",),       ("burger", "souvlaki", "steak_sanga"),          (196, 62, 56)),
    "salads": ("Salads",         (),               ("greek_salad", "chicken_salad", "dips"),       (84, 158, 74)),
    "pizza":  ("Pizza",          ("oven",),        ("hawaiian", "bbq_pizza", "seafood_pizza"),     (222, 112, 54)),
    "hot":    ("Pasta & Roasts", ("pot", "oven"),  ("pasta", "roast_chicken"),                     (128, 86, 152)),
    "coffee": ("Coffee",         ("coffee",),      ("flat_white", "cappuccino", "hot_choc"),       (142, 96, 62)),
}
SECTION_OF = {dish: sid for sid, v in SECTIONS.items() for dish in v[2]}
# Multiplayer opens every section on day 1, so dishes unlock on other days there.
TEAM_UNLOCK = {"seafood_basket": 3, "steak_sanga": 3, "souvlaki": 2, "chicken_salad": 2, "dips": 3,
               "bbq_pizza": 2, "seafood_pizza": 3, "roast_chicken": 2, "cappuccino": 2, "hot_choc": 3}


def section_recipes(section, day):
    """A section's dishes on a multiplayer day."""
    return [r for r in SECTIONS[section][2] if TEAM_UNLOCK.get(r, 1) <= day]


def components_for(recipe_id, gf=False):
    """Component ids needed for a dish, swapping the base when gluten free."""
    return ["gf_dough" if gf and c == "dough" else c for c in RECIPES[recipe_id][2]]


def unlocked_recipes(day):
    return [r for r, v in RECIPES.items() if v[3] <= day]


def unlocked_ingredients(day):
    need = {c for r in unlocked_recipes(day) for c in RECIPES[r][2]}
    if day >= GF_UNLOCK_DAY:
        need.add("gf_dough")
    return [i for i in ING_ORDER if i in need]


# ----------------------------------------------------------------------- days
# 7 story days (Mon-Sun); day 8+ repeats day 7 a bit harder.
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_LENGTH = 150.0      # seconds of open doors; people already queued still get served

DAY_TARGETS = [130, 170, 220, 260, 310, 355, 390]


def day_config(day):
    d = max(1, day)
    c = min(d, 7)
    return {
        "length": DAY_LENGTH,
        "spawn_every": max(6.0, 15.0 - c * 1.1 - max(0, d - 7) * 0.4),
        "patience": max(42.0, 78.0 - c * 3.0 - max(0, d - 7) * 1.5),
        "two_dish_chance": min(0.6, 0.0 if c == 1 else 0.1 + 0.08 * c),
        "target": DAY_TARGETS[d - 1] if d <= 7 else min(490, 390 + 20 * (d - 7)),
    }


# --------------------------------------------------------------- multiplayer
MAX_PLAYERS = 6
BOT_WAGE = 55           # per hired bot per day
BOT_LOAD = 0.45         # orders a hired bot's section draws, next to a player's 1
EXTRA_LOAD = 0.75       # orders each extra section adds for a player running several
EXTRA_GOAL = 0.4        # ... and how much each adds to the team target
DISH_VALUE = 22.0       # sections with cheaper dishes than this get more orders ...
MAX_POPULARITY = 2.1    # ... up to this many times as many


def is_bot(worker_id):
    return worker_id.startswith("bot:")


def section_value(section, day):
    """Average profit on one dish of a section, with a typical tip."""
    dishes = section_recipes(section, day)
    return sum(RECIPES[r][1] * 1.15 - sum(INGREDIENTS[c][3] for c in RECIPES[r][2])
               for r in dishes) / len(dishes)


def team_config(day, crew):
    """day_config for a multiplayer kitchen; crew = {section: worker id}.
    A section's orders depend on who runs it, not on what the others do."""
    d = max(1, day)
    c = min(d, 7)
    held = {w: list(crew.values()).count(w) for w in crew.values()}
    dishes = (7.0 + 0.6 * (c - 1) + min(2.0, 0.2 * (d - c)))    # a day, per full section
    dishes *= 1 - 0.03 * (len(crew) - 1)                        # a big team shares 4 places
    weights, goal = {}, 0.0
    for section, w in crew.items():
        n, value = held[w], section_value(section, day)
        popularity = min(MAX_POPULARITY, DISH_VALUE / value)
        weights[section] = popularity * (BOT_LOAD if is_bot(w) else (1 + EXTRA_LOAD * (n - 1)) / n)
        share = BOT_LOAD if is_bot(w) else (1 + EXTRA_GOAL * (n - 1)) / n
        goal += dishes * popularity * value * share
    many = min(0.6, 0.1 + 0.07 * c)
    if len(crew) >= 4:
        sizes = [1 - many, many * 0.55, many * 0.45]            # chance of 1, 2, 3 dishes
    elif len(crew) > 1:
        sizes = [1 - many, many, 0.0]
    else:
        sizes = [1 - many / 2, many / 2, 0.0]
    mean = sum((i + 1) * p for i, p in enumerate(sizes))
    return {
        "length": DAY_LENGTH,
        "spawn_every": mean * DAY_LENGTH / (dishes * sum(weights.values())),
        "patience": day_config(day)["patience"] * 0.85,
        "sizes": sizes,
        "weights": weights,
        "target": 5 * round(goal * (0.64 + 0.015 * c) / 5),
    }


# ------------------------------------------------------------------- upgrades
# id: (name, description, [cost of each level])
UPGRADES = {
    "fryer":    ("Bigger fryer",   "+1 fryer basket",            [120]),
    "grill":    ("Longer grill",   "+1 grill spot per level",    [100, 180]),
    "oven":     ("Pizza oven",     "+1 oven shelf",              [180]),
    "pot":      ("Second pot",     "+1 pasta pot",               [130]),
    "coffee":   ("Bigger coffee machine", "+1 coffee machine group", [110]),
    "speed":    ("Hotter burners", "Food cooks 15% faster",      [150, 250]),
    "patience": ("Ocean-view seats", "Customers wait 15% longer", [140, 240]),
}
# The same in a word or two, for small screens.
UPGRADE_SHORT = {"speed": "Faster", "patience": "Patient"}     # the rest add a cooking spot
BASE_SLOTS = {"fryer": 2, "grill": 3, "oven": 2, "pot": 1, "coffee": 2}
MAX_SLOTS = {"fryer": 3, "grill": 5, "oven": 3, "pot": 2, "coffee": 3}

# --------------------------------------------------------------------- layout
# All rects are (x, y, w, h) tuples on the 1280x720 screen.
HUD_H = 46
COUNTER_Y, COUNTER_H = 312, 36         # serving counter; customers stand behind it
CUSTOMER_X = [110, 425, 740, 1055]     # centre x of the 4 queue positions
CUSTOMER_W, CUSTOMER_H = 120, 190      # drawn standing with bottom at COUNTER_Y + 8
BUBBLE_W, BUBBLE_H = 158, 128
STATION_RECTS = {
    "fryer":  (12, 354, 214, 146),
    "grill":  (232, 354, 312, 146),
    "oven":   (550, 354, 232, 146),
    "pot":    (788, 354, 152, 146),
    "coffee": (946, 354, 232, 146),
}
TRASH_RECT = (1184, 354, 84, 146)
BOARD_RECTS = [(12 + i * 315, 506, 305, 90) for i in range(4)]
BIN_RECTS = {ing: (12 + (i % 14) * 90, 602 + (i // 14) * 58, 86, 54)
             for i, ing in enumerate(ING_ORDER)}


def slot_rect(station, i):
    """Clickable cooking slot i of a station (laid out for MAX_SLOTS)."""
    x, y, w, h = STATION_RECTS[station]
    n = MAX_SLOTS[station]
    sw = (w - 12) // n
    return (x + 6 + i * sw + 2, y + 30, sw - 4, h - 38)


def customer_rect(i):
    return (CUSTOMER_X[i] - CUSTOMER_W // 2, COUNTER_Y + 8 - CUSTOMER_H, CUSTOMER_W, CUSTOMER_H)


def bubble_rect(i):
    return (CUSTOMER_X[i] + 48, 56, BUBBLE_W, BUBBLE_H)
