"""Dishes and the week."""

from datetime import date, timedelta

from sqlmodel import Session, col, select

from app.food import diet, names, units
from app.models import Meal, Recipe
from app.services import clock
from app.services.household import AppError, Log
from app.services import household

DAYS_SHOWN = 7
DAYS_AHEAD = 21


def day_words(d: date) -> str:
    n = (d - clock.today()).days
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(n, f"{d:%A}" if 0 < n < 7 else f"{d:%A} {d.day} {d:%B}")


def get_recipe(session: Session, recipe_id: int) -> Recipe:
    row = session.get(Recipe, recipe_id)
    if row is None:
        raise AppError("I can't find that dish any more.", 404)
    return row


def get_meal(session: Session, meal_id: int) -> Meal:
    row = session.get(Meal, meal_id)
    if row is None:
        raise AppError("That dinner is no longer in your week.", 404)
    return row


def read_ingredients(lines: list[str]) -> list[dict]:
    """["300 g chickpeas", "salt"] -> structured. The same food twice is added up when it can be."""
    out: list[dict] = []
    for line in lines:
        amount, unit, name = units.parse_line(line)
        key = names.key_of(name)
        if not key:
            continue
        twin = next((i for i in out if i["key"] == key and i["unit"] == unit and i["amount"] and amount), None)
        if twin:
            twin["amount"] += amount
        else:
            out.append({"name": name, "key": key, "amount": amount, "unit": unit})
    return out


def conflicts(session: Session, ingredients: list[dict]) -> list[str]:
    home = household.get(session)
    return diet.conflicts([i["name"] for i in ingredients], home.diet, home.avoid)


def create_recipe(session: Session, title: str, ingredients: list[str], servings: int, minutes: int, why: str = "",
                  steps: list[str] | None = None, saved: bool = False) -> Recipe:
    rows = read_ingredients(ingredients)
    if not title.strip() or not rows:
        raise AppError("A dish needs a name and at least one ingredient.")
    recipe = Recipe(title=title.strip()[:90], why=why.strip()[:160], servings=servings, minutes=minutes, ingredients=rows,
                    steps=[{"text": s.strip(), "minutes": None} for s in steps or [] if s.strip()], saved=saved)
    session.add(recipe)
    session.flush()
    return recipe


def _check_day(day: date) -> None:
    if not 0 <= (day - clock.today()).days <= DAYS_AHEAD:
        raise AppError(f"I can plan from today up to {DAYS_AHEAD} days ahead.")


def plan(session: Session, log: Log, recipe: Recipe, day: date, servings: int | None = None, replace: bool = False) -> Meal:
    _check_day(day)
    if replace:
        for old in session.exec(select(Meal).where(Meal.day == day, Meal.cooked_at == None)).all():  # noqa: E711
            log.note("week", "remove", f"{session.get(Recipe, old.recipe_id).title}, {day_words(day)}")
            session.delete(old)
        session.flush()
    twin = session.exec(select(Meal).where(Meal.day == day, Meal.recipe_id == recipe.id, Meal.cooked_at == None)).first()  # noqa: E711
    if twin:  # a double tap, or asked again: the same dish twice on one day is never meant, only for more people
        if servings and servings != twin.servings:
            set_servings(session, log, twin.id, servings)
        return twin
    meal = Meal(day=day, recipe_id=recipe.id, servings=servings or household.get(session).people)
    session.add(meal)
    session.flush()
    log.note("week", "add", f"{recipe.title}, {day_words(day)}")
    return meal


def move(session: Session, log: Log, meal_id: int, day: date) -> None:
    """To another day. If a dinner is planned there already, the two change places."""
    meal = get_meal(session, meal_id)
    _check_day(day)
    if meal.day == day:
        return
    others = session.exec(select(Meal).where(Meal.day == day, Meal.cooked_at == None)).all()  # noqa: E711
    for o in others:
        if meal.day >= clock.today():
            o.day = meal.day
            session.add(o)
            log.note("week", "change", f"{session.get(Recipe, o.recipe_id).title} to {day_words(o.day)}")
    meal.day = day
    session.add(meal)
    log.note("week", "change", f"{session.get(Recipe, meal.recipe_id).title} to {day_words(day)}")


def set_servings(session: Session, log: Log, meal_id: int, servings: int) -> None:
    meal = get_meal(session, meal_id)
    meal.servings = servings
    session.add(meal)
    log.note("week", "change", f"{session.get(Recipe, meal.recipe_id).title} for {servings}")


def unplan(session: Session, log: Log, meal_id: int) -> None:
    meal = get_meal(session, meal_id)
    log.note("week", "remove", f"{session.get(Recipe, meal.recipe_id).title}, {day_words(meal.day)}")
    session.delete(meal)


def recent(session: Session) -> tuple[list[Meal], list[Meal]]:
    """(from today on, the last three days not marked as cooked: "did you cook this?")"""
    today = clock.today()
    rows = session.exec(select(Meal).where(Meal.day >= today - timedelta(days=3)).order_by(Meal.day, Meal.id)).all()
    return [m for m in rows if m.day >= today], [m for m in rows if m.day < today and m.cooked_at is None]


def open_meal(session: Session, recipe_id: int) -> Meal | None:
    """The planned dinner that is meant by "we cooked it": today's or an earlier one before a later one."""
    ahead, unanswered = recent(session)
    rows = [m for m in ahead if m.recipe_id == recipe_id and m.cooked_at is None]
    late = [m for m in unanswered if m.recipe_id == recipe_id]
    today = [m for m in rows if m.day == clock.today()]
    return next(iter([*today, *reversed(late), *rows]), None)


def saved_recipes(session: Session) -> list[Recipe]:
    return list(session.exec(select(Recipe).where(Recipe.saved == True).order_by(col(Recipe.id).desc())).all())  # noqa: E712
