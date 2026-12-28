"""Amounts and units. Pure functions: no database, no AI.

A recipe says "2 tbsp" or "300 g" or "3"; the kitchen says "1 kg" or "a bunch". This file reads those, adds them up and
says honestly when two amounts cannot be compared (grams and bunches), instead of guessing.
"""

import math
import re
from dataclasses import dataclass

# unit -> (dimension, factor to that dimension's base unit). Mass is in g, volume in ml; every other unit is its own kind.
UNITS: dict[str, tuple[str, float]] = {
    "g": ("g", 1), "kg": ("g", 1000), "ml": ("ml", 1), "l": ("ml", 1000), "tsp": ("ml", 5), "tbsp": ("ml", 15), "cup": ("ml", 240),
    "piece": ("piece", 1), "clove": ("clove", 1), "head": ("head", 1), "bunch": ("bunch", 1), "can": ("can", 1),
    "jar": ("jar", 1), "pack": ("pack", 1), "slice": ("slice", 1), "handful": ("handful", 1), "pinch": ("pinch", 1),
    "stick": ("stick", 1), "portion": ("portion", 1), "loaf": ("loaf", 1), "bottle": ("bottle", 1),
}
SPOONS = {"tsp", "tbsp", "pinch"}

_ALIASES = {
    "g": "g gm gms gr gram grams gramme grammes", "kg": "kg kgs kilo kilos kilogram kilograms",
    "ml": "ml milliliter milliliters millilitre millilitres", "l": "l ltr liter liters litre litres",
    "tsp": "tsp tsps teaspoon teaspoons tl", "tbsp": "tbsp tbsps tbs tablespoon tablespoons el", "cup": "cup cups",
    "piece": "piece pieces pc pcs x", "clove": "clove cloves", "head": "head heads", "bunch": "bunch bunches",
    "can": "can cans tin tins", "jar": "jar jars", "pack": "pack packs packet packets package packages bag bags box boxes carton cartons tub tubs pot pots block blocks",
    "slice": "slice slices", "handful": "handful handfuls", "pinch": "pinch pinches dash", "stick": "stick sticks stalk stalks",
    "portion": "portion portions serving servings", "loaf": "loaf loaves", "bottle": "bottle bottles",
}
_LOOKUP = {word: unit for unit, words in _ALIASES.items() for word in words.split()}
_PLURAL = {"loaf": "loaves", "bunch": "bunches", "pinch": "pinches"}


def normalize_unit(word: str | None) -> str | None:
    return _LOOKUP.get((word or "").strip().lower().rstrip("."))


@dataclass(frozen=True)
class Qty:
    """An amount in a base unit: Qty(1500, "g"), Qty(3, "piece")."""

    amount: float
    dim: str


def to_qty(amount: float | None, unit: str | None) -> Qty | None:
    """(1.5, "kg") -> Qty(1500, "g"). No amount = None (we do not know how much there is)."""
    if amount is None:
        return None
    dim, factor = UNITS.get(unit or "piece", ("piece", 1))
    return Qty(amount * factor, dim)


# Rough kitchen weights, so "3 onions" can be set against "500 g onions". Only for things where it is common knowledge.
PIECE_GRAMS = {
    "onion": 110, "red onion": 110, "shallot": 30, "potato": 150, "sweet potato": 200, "carrot": 75, "tomato": 100, "cherry tomato": 15,
    "bell pepper": 160, "courgette": 200, "aubergine": 300, "cucumber": 350, "cauliflower": 700, "broccoli": 400, "cabbage": 900,
    "leek": 150, "lemon": 100, "lime": 65, "orange": 180, "apple": 170, "banana": 120, "avocado": 170, "mango": 300, "beetroot": 120,
    "chicken breast": 170, "chicken thigh": 120, "salmon fillet": 130, "sausage": 90, "mushroom": 18, "green chili": 5, "chili": 5, "egg": 55,
}
_UNIT_GRAMS = {("garlic", "clove"): 5, ("garlic", "head"): 50, ("garlic", "piece"): 50, ("bread", "slice"): 40, ("bread", "loaf"): 500, ("butter", "pack"): 250}
_CANNED = {"tomato", "chopped tomato", "canned tomato", "chickpea", "kidney bean", "black bean", "white bean", "bean", "lentil", "coconut milk", "sweetcorn"}
# grams in 1 ml
DENSITY = {
    "milk": 1.03, "yogurt": 1.03, "cream": 1.0, "coconut milk": 1.0, "water": 1.0, "stock": 1.0, "olive oil": 0.92, "oil": 0.92, "sunflower oil": 0.92,
    "ghee": 0.91, "butter": 0.95, "flour": 0.55, "rice": 0.82, "sugar": 0.85, "honey": 1.4, "tomato paste": 1.1, "oat": 0.38, "lentil": 0.8, "peanut butter": 1.05,
}


def _grams(q: Qty, key: str) -> float | None:
    if q.dim == "g":
        return q.amount
    if q.dim == "ml":
        d = DENSITY.get(key) or DENSITY.get(key.split(" ")[-1])
        return q.amount * d if d else None
    if (key, q.dim) in _UNIT_GRAMS:
        return q.amount * _UNIT_GRAMS[(key, q.dim)]
    if q.dim == "piece" and key in PIECE_GRAMS:
        return q.amount * PIECE_GRAMS[key]
    if q.dim == "can" and key in _CANNED:
        return q.amount * 400
    return None


def convert(q: Qty, dim: str, key: str) -> Qty | None:
    """The same amount in another dimension, or None when that would be a guess. `key` is the ingredient ("onion")."""
    if q.dim == dim:
        return q
    grams = _grams(q, key)
    one = _grams(Qty(1, dim), key)
    if grams is None or not one:
        return None
    return Qty(grams / one, dim)


def add_all(amounts: list[Qty], key: str) -> list[Qty]:
    """Adds amounts that can be added. What cannot be compared stays apart: [500 g, 1 bunch]."""
    out: list[Qty] = []
    for q in amounts:
        for i, have in enumerate(out):
            same = convert(q, have.dim, key)
            if same:
                out[i] = Qty(have.amount + same.amount, have.dim)
                break
        else:
            out.append(q)
    return out


def _num(v: float) -> str:
    r = round(v, 2)
    whole, frac = int(r), round(r - int(r), 2)
    nice = {0.5: "½", 0.25: "¼", 0.75: "¾", 0.33: "⅓", 0.67: "⅔"}.get(frac)
    if nice:
        return f"{whole or ''}{nice}"
    return f"{r:g}"


def label(q: Qty | None) -> str:
    """Qty(1500, "g") -> "1.5 kg"; Qty(2, "bunch") -> "2 bunches"; pieces are just the number."""
    if q is None:
        return ""
    if q.dim in ("g", "ml"):
        big = "kg" if q.dim == "g" else "l"
        if q.amount >= 1000:
            return f"{round(q.amount / 1000, 2):g} {big}"
        return f"{max(1, round(q.amount))} {q.dim}"
    if q.dim == "piece":
        return _num(q.amount)
    word = q.dim if q.amount <= 1 else _PLURAL.get(q.dim, q.dim + "s")
    return f"{_num(q.amount)} {word}"


def amount_label(amount: float | None, unit: str | None) -> str:
    """As the cook wrote it: (2, "tbsp") -> "2 tbsp" (not "30 ml")."""
    if amount is None:
        return ""
    if unit in ("tsp", "tbsp"):
        return f"{_num(amount)} {unit}"
    return label(to_qty(amount, unit))


def round_up(q: Qty) -> Qty:
    """For the shopping list: nobody buys 367 g or 2.4 onions."""
    if q.dim in ("g", "ml"):
        step = 10 if q.amount < 250 else 50
        return Qty(math.ceil(round(q.amount / step, 3)) * step, q.dim)
    return Qty(math.ceil(round(q.amount, 2)), q.dim)


# --- reading "300 g chickpeas" ----------------------------------------------------------------------------

_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125}
_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "dozen": 12, "half": 0.5}
_NUMBER = r"\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?\s*[½¼¾⅓⅔⅛]?|[½¼¾⅓⅔⅛]"
_LINE = re.compile(rf"^\s*(?:(?P<num>{_NUMBER})(?:\s*(?:-|–|to)\s*(?P<high>{_NUMBER}))?|(?P<word>{'|'.join(_WORDS)})\b)\s*(?P<rest>.*)$", re.I)


def _number(text: str) -> float:
    text = text.strip().replace(",", ".")
    total = 0.0
    for part in re.findall(r"\d+/\d+|\d+(?:\.\d+)?|[½¼¾⅓⅔⅛]", text):
        if "/" in part:
            a, b = part.split("/")
            total += int(a) / (int(b) or 1)
        else:
            total += _FRACTIONS.get(part) or float(part)
    return total


# Garlic is counted in cloves or heads, and people write that word anywhere: "2 garlic cloves", "2 large cloves of garlic", "1 bulb of garlic"
_GARLIC = re.compile(r"\b(cloves?|heads?|bulbs?)\b(?:\s+of\b)?", re.I)


def parse_line(line: str) -> tuple[float | None, str | None, str]:
    """"300 g chickpeas, drained" -> (300, "g", "chickpeas"); "salt" -> (None, None, "salt"); "3 onions" -> (3, "piece", "onions")."""
    text = re.sub(r"\([^)]*\)", " ", line or "")
    text = re.split(r",(?!\d)|;| - ", text)[0]
    text = re.sub(r"\s+", " ", text).strip(" .-•*")
    m = _LINE.match(text)
    if not m:
        name = re.sub(r"^(some|a little|a few|plenty of|a bit of)\s+", "", text, flags=re.I)
        return None, None, name
    # "1-2 onions": plan for the larger number, so the list never comes up short
    amount = _WORDS[m["word"].lower()] if m["word"] else _number(m["high"] or m["num"])
    rest = re.sub(r"^an?\s+", "", m["rest"].strip(), flags=re.I)  # "half a cabbage"
    first, _, after = rest.partition(" ")
    unit = normalize_unit(first)
    if unit and after:
        return amount, unit, re.sub(r"^of\s+", "", after.strip(), flags=re.I)
    if not rest:
        return None, None, text
    if re.search(r"\bgarlic\b", rest, re.I) and (part := _GARLIC.search(rest)):
        name = re.sub(r"\s+", " ", rest[: part.start()] + " " + rest[part.end():]).strip()
        return amount, "clove" if part[1].lower().startswith("clove") else "head", name
    return amount, "piece", re.sub(r"^of\s+", "", rest, flags=re.I)
