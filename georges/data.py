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
    "roast_chicken": ("Roast Chicken",     27, ["roast", "chips", "lettuce"], 6, False),
}
GF_UNLOCK_DAY = 4       # from here some pizzas are ordered gluten free ...
GF_EXTRA = 2            # ... for an extra $2, as at the real place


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


def day_config(day):
    d = max(1, day)
    c = min(d, 7)
    return {
        "length": DAY_LENGTH,
        "spawn_every": max(6.0, 15.0 - c * 1.1 - max(0, d - 7) * 0.4),
        "patience": max(42.0, 78.0 - c * 3.0 - max(0, d - 7) * 1.5),
        "two_dish_chance": min(0.6, 0.0 if c == 1 else 0.08 * c),
        "target": 130 + 45 * (d - 1) if d <= 7 else min(500, 400 + 20 * (d - 7)),
    }


# ------------------------------------------------------------------- upgrades
# id: (name, description, [cost of each level])
UPGRADES = {
    "fryer":    ("Bigger fryer",   "+1 fryer basket",            [120]),
    "grill":    ("Longer grill",   "+1 grill spot per level",    [100, 180]),
    "oven":     ("Pizza oven",     "+1 oven shelf",              [180]),
    "pot":      ("Second pot",     "+1 pasta pot",               [130]),
    "speed":    ("Hotter burners", "Food cooks 15% faster",      [150, 250]),
    "patience": ("Ocean-view seats", "Customers wait 15% longer", [140, 240]),
}
BASE_SLOTS = {"fryer": 2, "grill": 3, "oven": 2, "pot": 1}
MAX_SLOTS = {"fryer": 3, "grill": 5, "oven": 3, "pot": 2}

# --------------------------------------------------------------------- layout
# All rects are (x, y, w, h) tuples on the 1280x720 screen.
HUD_H = 46
COUNTER_Y, COUNTER_H = 312, 36         # serving counter; customers stand behind it
CUSTOMER_X = [110, 425, 740, 1055]     # centre x of the 4 queue positions
CUSTOMER_W, CUSTOMER_H = 120, 190      # drawn standing with bottom at COUNTER_Y + 8
BUBBLE_W, BUBBLE_H = 158, 128
STATION_RECTS = {
    "fryer": (12, 354, 290, 146),
    "grill": (312, 354, 390, 146),
    "oven":  (712, 354, 270, 146),
    "pot":   (992, 354, 180, 146),
}
TRASH_RECT = (1182, 354, 86, 146)
BOARD_RECTS = [(12 + i * 315, 506, 305, 90) for i in range(4)]
BIN_RECTS = {ing: (12 + (i % 12) * 105, 602 + (i // 12) * 58, 101, 54)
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
