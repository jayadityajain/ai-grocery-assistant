"""The shopping list = what the planned dinners need, minus what is at home, plus what was written by hand.

It is worked out fresh each time, so moving a dinner, eating the spinach or cooking a dish changes the list at once.
The same sums say what a dish still needs, and what cooking it uses up.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlmodel import Session, delete, select

from app.food import aisles, names, units
from app.food.units import Qty
from app.models import KitchenItem, ListItem, ListMark, Meal, Recipe
from app.services import clock, kitchen
from app.services.household import AppError, Log

NEAR = kitchen.NEARLY_NOTHING
# every kitchen has these; when the salt does run out, it can still be put on the list by hand
NOT_BOUGHT = {"water", "ice", "hot water", "ice cube", "boiling water", "salt", "black pepper"}


@dataclass
class Shelf:
    """A kitchen item while we hand out its amount to the dinners."""

    item: KitchenItem
    left: Qty | None
    used_by: list[int] = field(default_factory=list)  # meal ids


@dataclass
class Need:
    name: str
    key: str
    status: str  # have / check / missing
    missing: Qty | None = None  # None with status "missing" = needed, amount not said
    note: str = ""


def shelves(session: Session) -> list[Shelf]:
    return [Shelf(i, kitchen.qty(i)) for i in kitchen.items(session)]  # the soonest use-by date first


def scaled(recipe: Recipe, servings: int) -> list[dict]:
    factor = servings / max(1, recipe.servings)
    return [{**i, "amount": i["amount"] * factor if i.get("amount") is not None else None} for i in recipe.ingredients]


def is_basic(key: str) -> bool:
    return aisles.aisle_of(key) in aisles.BASIC_AISLES


def take(stock: list[Shelf], ingredient: dict, meal_id: int = 0) -> tuple[Need, list[tuple[Shelf, Qty]]]:
    """Takes one ingredient from the shelves. Returns what is still needed, and what was taken from where."""
    key, name = ingredient["key"], ingredient["name"]
    want = units.to_qty(ingredient.get("amount"), ingredient.get("unit"))
    if key in NOT_BOUGHT:
        return Need(name, key, "have"), []
    # the exact same name first, then a more exact one ("basmati rice" for "rice")
    found = [s for s in stock if s.item.key == key] + [s for s in stock if s.item.key != key and names.covers(s.item.key, key)]
    taken: list[tuple[Shelf, Qty]] = []
    unsure: Shelf | None = None
    for s in found:
        if want is None or want.amount <= 0:
            break
        if s.left is None:
            unsure = unsure or s
            continue
        same = units.convert(s.left, want.dim, key)
        if same is None:
            unsure = unsure or s
            continue
        if same.amount <= 0:
            continue
        part = min(want.amount, same.amount)
        used = Qty(s.left.amount * part / same.amount, s.left.dim)
        s.left = Qty(s.left.amount - used.amount, s.left.dim)
        want = Qty(want.amount - part, want.dim)
        taken.append((s, used))
        s.used_by.append(meal_id)
    if want is None and found:  # the recipe gives no amount ("coriander, to serve"): having some is enough
        found[0].used_by.append(meal_id)
        return Need(name, key, "have"), []
    whole = units.to_qty(ingredient.get("amount"), ingredient.get("unit"))
    if want is not None and want.amount <= whole.amount * NEAR:
        return Need(name, key, "have"), taken
    if unsure is not None:
        unsure.used_by.append(meal_id)
        if is_basic(key):  # nobody counts the salt
            return Need(name, key, "have"), taken
        have = units.amount_label(unsure.item.amount, unsure.item.unit) or "some"
        return Need(name, key, "check", want, f"you have {have}"), taken
    note = "you have " + ", ".join(units.label(q) for _, q in taken) if taken else ""
    return Need(name, key, "missing", want, note), taken


def upcoming(session: Session) -> list[Meal]:
    return list(session.exec(select(Meal).where(Meal.day >= clock.today(), Meal.cooked_at == None).order_by(Meal.day, Meal.id)).all())  # noqa: E711


def _shown_amount(key: str, amounts: list[Qty]) -> str:
    """"600 g", "2 bunches", or nothing for spices and spoons of sauce: you buy the jar, not two teaspoons."""
    if is_basic(key):
        return ""
    return " + ".join(units.label(units.round_up(q)) for q in amounts)


@dataclass
class Line:
    key: str
    name: str
    aisle: str
    amounts: list[Qty] = field(default_factory=list)
    label: str = ""
    meals: list[int] = field(default_factory=list)  # the dinners it is for
    item_id: int | None = None  # written by hand
    note: str = ""
    ticked: bool = False


def work_out(session: Session) -> tuple[list[Line], list[Line], list[Shelf]]:
    """(to buy, to check at home, the shelves with what each dinner uses)."""
    stock = shelves(session)
    buy: dict[str, Line] = {}
    check: dict[str, Line] = {}
    for meal in upcoming(session):
        recipe = session.get(Recipe, meal.recipe_id)
        for ing in scaled(recipe, meal.servings):
            need, _ = take(stock, ing, meal.id)
            if need.status == "have":
                continue
            into = buy if need.status == "missing" else check
            line = into.setdefault(need.key, Line(need.key, names.pretty(need.name), aisles.aisle_of(need.key)))
            if need.missing:
                line.amounts = units.add_all([*line.amounts, need.missing], need.key)
            if meal.id not in line.meals:
                line.meals.append(meal.id)
            line.note = line.note or need.note
    for item in session.exec(select(ListItem).order_by(ListItem.id)).all():
        line = buy.setdefault(item.key, Line(item.key, item.name, aisles.aisle_of(item.key)))
        line.item_id = item.id
        q = units.to_qty(item.amount, item.unit)
        if q:
            line.amounts = units.add_all([*line.amounts, q], item.key)
        check.pop(item.key, None)
    marks = {m.key: m.label for m in session.exec(select(ListMark)).all()}
    for line in [*buy.values(), *check.values()]:
        line.label = _shown_amount(line.key, line.amounts)
        line.ticked = marks.get(line.key) == line.label
    order = {a: i for i, a in enumerate(aisles.AISLES)}
    lines = sorted(buy.values(), key=lambda l: (order[l.aisle], l.name.lower()))
    return lines, sorted(check.values(), key=lambda l: l.name.lower()), stock


def dish_needs(session: Session, recipe: Recipe, servings: int) -> list[Need]:
    """What one dish needs, set against the whole kitchen."""
    stock = shelves(session)
    return [take(stock, i)[0] for i in scaled(recipe, servings)]


def add(session: Session, log: Log, name: str, amount: float | None = None, unit: str | None = None) -> None:
    key = names.key_of(name)
    if not key:
        raise AppError("What should I write down?")
    row = session.exec(select(ListItem).where(ListItem.key == key)).first()
    q = units.to_qty(amount, unit)
    if row is None:
        row = ListItem(name=names.pretty(name), key=key, amount=amount, unit=unit)
    elif q:
        have = units.to_qty(row.amount, row.unit)
        same = units.convert(q, have.dim, key) if have else None
        if have and same:
            row.amount, row.unit = have.amount + same.amount, have.dim
        else:
            row.amount, row.unit = amount, unit
    session.add(row)
    session.flush()
    log.note("list", "add", f"{units.amount_label(amount, unit)} {name}".strip())


def _line(session: Session, key: str) -> Line:
    buy, check, _ = work_out(session)
    line = next((l for l in [*buy, *check] if l.key == key), None)
    if line is None:
        raise AppError("That is not on your list.", 404)
    return line


def tick(session: Session, log: Log, key: str, ticked: bool) -> None:
    line = _line(session, key)
    session.exec(delete(ListMark).where(ListMark.key == key))
    if ticked:
        session.add(ListMark(key=key, label=line.label))
    log.note("list", "change", f"{line.name} {'ticked' if ticked else 'not ticked'}")


def take_off(session: Session, log: Log, key: str) -> None:
    """"I don't need to buy that." Hand-written: rubbed out. For a planned dinner: we take it that there is some at home."""
    line = _line(session, key)
    if line.item_id is not None:
        session.delete(session.get(ListItem, line.item_id))
        session.flush()
    if line.meals:
        have_it(session, log, key)
    else:
        log.note("list", "remove", line.name)


def have_it(session: Session, log: Log, key: str) -> None:
    """"I have that already": enough of it for the planned dinners goes into the kitchen, so it leaves the list."""
    line = _line(session, key)
    own = session.get(ListItem, line.item_id) if line.item_id is not None else None
    if own:
        session.delete(own)
        session.flush()
        line = next((l for l in [*work_out(session)[0], *work_out(session)[1]] if l.key == key), Line(key, line.name, line.aisle))
    for q in line.amounts or [None]:
        kitchen.add(session, log, line.name, q.amount if q else None, q.dim if q else None)


def buy_checked(session: Session, log: Log, key: str) -> None:
    """"I looked, there is not enough": from "check at home" to the list."""
    line = _line(session, key)
    for q in line.amounts or [None]:
        add(session, log, line.name, q.amount if q else None, q.dim if q else None)


def put_away(session: Session, log: Log) -> int:
    """Back from the shop: everything ticked moves into the kitchen, with an estimated use-by date."""
    buy, check, _ = work_out(session)
    bought = [l for l in [*buy, *check] if l.ticked]
    if not bought:
        raise AppError("Nothing is ticked yet. Tick what you bought first.")
    for line in bought:
        if line.item_id is not None:
            session.delete(session.get(ListItem, line.item_id))
        for q in (units.round_up(q) for q in line.amounts) if line.amounts and not is_basic(line.key) else [None]:
            kitchen.add(session, log, line.name, q.amount if q else None, q.dim if q else None)
    session.exec(delete(ListMark))
    return len(bought)


def cooked(session: Session, log: Log, recipe: Recipe, servings: int, meal: Meal | None = None) -> None:
    """Takes what the dish used out of the kitchen. Things without a known amount stay: only the cook knows."""
    if meal is not None and meal.cooked_at is not None:
        raise AppError(f"{recipe.title} is already marked as cooked.", 409)
    stock = shelves(session)
    for ing in scaled(recipe, servings):
        take(stock, ing)
    log.note("week", "change", f"Cooked {recipe.title}")
    for s in stock:
        before = kitchen.qty(s.item)
        if before is None or s.left is None or s.left.amount == before.amount:
            continue
        if s.left.amount <= before.amount * NEAR:
            session.delete(s.item)
            log.note("kitchen", "remove", f"{s.item.name}, used up")
        else:
            s.item.amount, s.item.unit = round(s.left.amount, 2), s.left.dim
            session.add(s.item)
            log.note("kitchen", "change", f"{kitchen.words(s.item)} left")
    if meal is not None:
        meal.cooked_at = clock.now()
        session.add(meal)
