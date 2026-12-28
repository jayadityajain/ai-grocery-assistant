"""What the AI can do. It proposes dishes and passes on what the customer said; the services do all the sums.

Every tool answers in plain text for the AI, with the new facts in it, so it never has to work anything out itself.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlmodel import Session, select

from app.food import names, units
from app.food.diet import DIETS
from app.models import Change, Meal, Recipe
from app.services import clock, household, kitchen, meals, shopping
from app.services.household import AppError, Log


@dataclass
class Ctx:
    session: Session
    change: Change | None = None  # everything this turn changed: one undo
    dishes: list[int] = field(default_factory=list)  # recipe ids shown as cards this turn
    open_recipe: int | None = None  # the dish the customer has on the screen


class Dish(BaseModel):
    title: str = Field(max_length=120)
    why: str = Field(default="", description="One short line: why this dish for this household now, e.g. 'Uses the spinach before Friday'. Must make sense on its own, without the other dishes")
    minutes: int = Field(ge=1, le=1440, description="Total time in minutes")
    servings: int | None = Field(default=None, ge=1, le=30, description="Leave out for the usual number of people")
    ingredients: list[str] = Field(min_length=1, max_length=40, description=(
        "ALL ingredients for these servings, one short line each: '300 g spinach', '2 onions', '1 can chickpeas', '2 tbsp olive oil', 'salt'. "
        "Metric units, no notes on how to cut it."))


class SuggestDishes(BaseModel):
    """Show dish ideas as cards. Does not change the week. Use it whenever you propose something to cook and the customer has not asked you to plan it."""

    dishes: list[Dish] = Field(min_length=1, max_length=4)


class PlannedMeal(BaseModel):
    day: str = Field(description="YYYY-MM-DD")
    recipe_id: int | None = Field(default=None, description="A dish that exists already (from the lists above). Otherwise give `dish`")
    dish: Dish | None = None
    servings: int | None = Field(default=None, ge=1, le=30)
    replace: bool = Field(default=False, description="true: takes the place of what is planned on that day")


class PlanMeals(BaseModel):
    """Put dinners into the week. The shopping list updates by itself."""

    meals: list[PlannedMeal] = Field(min_length=1, max_length=7)


class WeekEdit(BaseModel):
    meal_id: int
    do: Literal["move", "remove", "servings"]
    day: str | None = Field(default=None, description="For move: YYYY-MM-DD. If that day is taken, the two dinners swap")
    servings: int | None = Field(default=None, ge=1, le=30)


class EditWeek(BaseModel):
    """Move or remove planned dinners, or change for how many people they are."""

    edits: list[WeekEdit] = Field(min_length=1, max_length=10)


class NewItem(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _just_text(cls, v):
        return {"item": v} if isinstance(v, str) else v  # the small model sometimes sends "6 eggs" instead of {"item": "6 eggs"}

    item: str = Field(max_length=120, description="In English: '500 g spinach', '6 eggs', or just 'olive oil' when no amount was said. Never invent an amount")
    place: Literal["fridge", "freezer", "cupboard"] | None = Field(default=None, description="Only when the customer said it")
    use_by: str | None = Field(default=None, description="YYYY-MM-DD, only when the customer said a date")


class ItemEdit(BaseModel):
    id: int
    amount: str | None = Field(default=None, description="The amount that is there NOW, e.g. '200 g' or '2'")
    place: Literal["fridge", "freezer", "cupboard"] | None = None
    use_by: str | None = Field(default=None, description="YYYY-MM-DD")


class UpdateKitchen(BaseModel):
    """Record what is at home. `add` is for things not in the kitchen yet or newly bought (amounts are added up); `change` sets what is left of an item; `remove` when it is gone."""

    add: list[NewItem] = Field(default_factory=list, max_length=60)
    change: list[ItemEdit] = Field(default_factory=list, max_length=60)
    remove: list[int] = Field(default_factory=list, max_length=60, description="Kitchen ids")


class EditList(BaseModel):
    """Change the shopping list by hand. What the planned dinners need is on it already: never add that yourself."""

    add: list[str] = Field(default_factory=list, max_length=40, description="In English: '2 l milk', 'kitchen roll'")
    remove: list[str] = Field(default_factory=list, max_length=40, description="Names on the list that need not be bought")
    have_already: list[str] = Field(default_factory=list, max_length=40, description="Names on the list that are at home after all")
    bought: list[str] = Field(default_factory=list, max_length=40, description="Names on the list to tick as bought")


class PutAway(BaseModel):
    """Back from the shop: moves what was bought from the list into the kitchen."""

    everything: bool = Field(description="true: all of the list was bought. false: only what is ticked")


class Cooked(BaseModel):
    """A dish was cooked: takes what it used out of the kitchen."""

    meal_id: int | None = Field(default=None, description="The planned dinner")
    recipe_id: int | None = Field(default=None, description="Only for a dish that was not planned")
    servings: int | None = Field(default=None, ge=1, le=30, description="Only when it was a different number than planned")


class UpdateHousehold(BaseModel):
    """People, way of eating, allergies and food they do not eat, and lasting tastes. Only what the customer said."""

    people: int | None = Field(default=None, ge=1, le=20)
    diet: Literal[tuple(DIETS)] | None = None  # type: ignore[valid-type]
    avoid_add: list[str] = Field(default_factory=list, max_length=20, description=(
        "Every food somebody at the table is allergic to, hates or does not eat, in English, one plain word each: 'nuts', 'dairy', 'mushrooms', 'coriander'. "
        "Only this list is checked in every dish"))
    avoid_remove: list[str] = Field(default_factory=list, max_length=20, description="Only when the customer clearly says it is fine again")
    notes: str | None = Field(default=None, max_length=400, description=(
        "Other lasting tastes and habits ('quick dinners on Tuesdays', 'likes it spicy'), in short English, old ones included (this replaces the old note). "
        "Food that somebody hates or does not eat goes into avoid_add, not here"))


class SaveRecipe(BaseModel):
    """Keep the customer's own recipe that they pasted or told you, exactly as they gave it."""

    title: str = Field(max_length=120)
    minutes: int = Field(ge=1, le=1440)
    servings: int = Field(ge=1, le=30)
    ingredients: list[str] = Field(min_length=1, max_length=60)
    steps: list[str] = Field(default_factory=list, max_length=40)


def read_day(text: str) -> date:
    """"2026-12-24", and "friday" or "tomorrow" in case the model does not keep to the format."""
    word, today = text.strip().lower(), clock.today()
    if word in ("today", "tonight", "tomorrow"):
        return today + timedelta(days=word == "tomorrow")
    for n in range(7):
        if f"{today + timedelta(days=n):%A}".lower() == word:
            return today + timedelta(days=n)
    try:
        return date.fromisoformat(word)
    except ValueError:
        raise AppError(f"'{text}' is not a date. Use YYYY-MM-DD.") from None


def _shopping_words(session: Session) -> str:
    buy, check, _ = shopping.work_out(session)
    out = "Shopping list now: " + (", ".join(f"{l.label} {l.name}".strip() for l in buy if not l.ticked) or "nothing to buy") + "."
    if check:
        out += " To check at home first: " + ", ".join(f"{l.name} ({l.note})" for l in check) + "."
    return out


def _make(ctx: Ctx, d: Dish, servings: int | None = None) -> Recipe:
    bad = meals.conflicts(ctx.session, meals.read_ingredients(d.ingredients))
    if bad:
        raise AppError(f"REFUSED '{d.title}': this household does not eat {', '.join(bad)}. Use another ingredient or another dish.")
    people = household.get(ctx.session).people
    return meals.create_recipe(ctx.session, d.title, d.ingredients, d.servings or servings or people, d.minutes, d.why)


def suggest_dishes(ctx: Ctx, a: SuggestDishes, log: Log) -> str:
    out = []
    for d in a.dishes:
        try:
            r = _make(ctx, d)
        except AppError as e:
            out.append(e.message)
            continue
        ctx.dishes.append(r.id)
        needs = shopping.dish_needs(ctx.session, r, r.servings)
        missing = [n.name for n in needs if n.status == "missing"]
        check = [n.name for n in needs if n.status == "check"]
        out.append(f"Shown: [recipe {r.id}] {r.title}. To buy: {', '.join(missing) or 'nothing'}." + (f" To check at home: {', '.join(check)}." if check else ""))
    return "\n".join(out) + "\nThe customer sees the cards with time and ingredients: do not repeat them."


def plan_meals(ctx: Ctx, a: PlanMeals, log: Log) -> str:
    s, out = ctx.session, []
    for m in a.meals:
        try:
            day = read_day(m.day)
            if m.recipe_id is not None:
                recipe = meals.get_recipe(s, m.recipe_id)
                bad = meals.conflicts(s, recipe.ingredients)
                if bad and not recipe.saved:
                    raise AppError(f"REFUSED '{recipe.title}': this household does not eat {', '.join(bad)}.")
                if bad:
                    out.append(f"WARNING, tell the customer: {recipe.title} contains {', '.join(bad)}.")
            elif m.dish is not None:
                recipe = _make(ctx, m.dish, m.servings)
            else:
                raise AppError("Give either recipe_id or dish.")
            if recipe.id in ctx.dishes:
                ctx.dishes.remove(recipe.id)  # shown as an idea a moment ago, in the week now: one card is enough
            meal = meals.plan(s, log, recipe, day, m.servings or (m.dish.servings if m.dish else None), m.replace)
        except AppError as e:
            out.append(f"NOT planned ({m.day}): {e.message}")
            continue
        same = s.exec(select(Meal).where(Meal.day == day, Meal.cooked_at == None)).all()  # noqa: E711
        out.append(f"Planned [meal {meal.id}] {recipe.title}, {day:%A} {day.isoformat()}, for {meal.servings}."
                   + (f" NOTE: that day now has {len(same)} dishes." if len(same) > 1 else ""))
    return "\n".join([*out, _shopping_words(s)])


def edit_week(ctx: Ctx, a: EditWeek, log: Log) -> str:
    for e in a.edits:
        if e.do == "move":
            if not e.day:
                raise AppError("Give the day to move it to.")
            meals.move(ctx.session, log, e.meal_id, read_day(e.day))
        elif e.do == "servings":
            if not e.servings:
                raise AppError("Give the number of servings.")
            meals.set_servings(ctx.session, log, e.meal_id, e.servings)
        else:
            meals.unplan(ctx.session, log, e.meal_id)
        ctx.session.flush()
    return _done(log) + " " + _shopping_words(ctx.session)


def _missing_words(ctx: Ctx, gone: list[str]) -> str:
    """Something ran out that the dish on the screen needs: they may be at the stove, so they need a substitute and not a new dish."""
    recipe = ctx.session.get(Recipe, ctx.open_recipe) if ctx.open_recipe else None
    if not recipe or not gone:
        return ""
    left = [i.key for i in kitchen.items(ctx.session)]
    short = [i["name"] for i in recipe.ingredients
             if any(names.covers(k, i["key"]) for k in gone) and not any(names.covers(k, i["key"]) for k in left)]
    if not short:
        return ""
    home = household.get(ctx.session)
    return (f" The dish they have open, {recipe.title}, needs {', '.join(dict.fromkeys(short))}. Unless it is cooked already, say in your answer what to use instead "
            f"in this dish (best something from the kitchen list; way of eating: {home.diet}; never: {', '.join(home.avoid) or 'nothing named'}) "
            "or that it can be left out. Do not offer another dish.")


def update_kitchen(ctx: Ctx, a: UpdateKitchen, log: Log) -> str:
    if not (a.add or a.change or a.remove):
        raise AppError("Nothing to change was given.")
    before = {i.key for i in kitchen.items(ctx.session)}
    for item_id in dict.fromkeys(a.remove):
        kitchen.remove(ctx.session, log, item_id)
    for e in a.change:
        fields: dict = {}
        if e.amount:
            amount, unit, _ = units.parse_line(f"{e.amount} x")  # "200 g" + a stand-in for the name
            if amount is None and e.amount.strip().lower() in ("0", "none", "nothing"):
                amount = 0
            if amount is None:
                raise AppError(f"I can't read the amount '{e.amount}'.")
            fields.update(amount=amount, unit=unit)
        if e.place:
            fields["place"] = e.place
        if e.use_by:
            fields["use_by"] = read_day(e.use_by)
        kitchen.change_item(ctx.session, log, e.id, **fields)
    for n in a.add:
        amount, unit, name = units.parse_line(n.item)
        kitchen.add(ctx.session, log, name, amount, unit, n.place, read_day(n.use_by) if n.use_by else None)
    gone = sorted(before - {i.key for i in kitchen.items(ctx.session)})
    return _done(log) + " " + _shopping_words(ctx.session) + _missing_words(ctx, gone)


def _find(ctx: Ctx, name: str) -> str:
    buy, check, _ = shopping.work_out(ctx.session)
    key = names.key_of(name)
    lines = [*buy, *check]
    hit = next((l for l in lines if l.key == key), None) or next((l for l in lines if names.covers(l.key, key) or names.covers(key, l.key)), None)
    if hit is None:
        raise AppError(f"'{name}' is not on the shopping list.")
    return hit.key


def edit_list(ctx: Ctx, a: EditList, log: Log) -> str:
    if not (a.add or a.remove or a.have_already or a.bought):
        raise AppError("Nothing to change was given.")
    for name in a.remove:
        shopping.take_off(ctx.session, log, _find(ctx, name))
    for name in a.have_already:
        shopping.have_it(ctx.session, log, _find(ctx, name))
    for line in a.add:
        amount, unit, name = units.parse_line(line)
        shopping.add(ctx.session, log, name, amount, unit)
    for name in a.bought:
        shopping.tick(ctx.session, log, _find(ctx, name), True)
    return _done(log) + " " + _shopping_words(ctx.session)


def put_away(ctx: Ctx, a: PutAway, log: Log) -> str:
    if a.everything:
        buy, _, _ = shopping.work_out(ctx.session)
        quiet = Log()  # ticking is only the way there, not news
        for line in buy:
            if not line.ticked:
                shopping.tick(ctx.session, quiet, line.key, True)
        ctx.session.flush()
    count = shopping.put_away(ctx.session, log)
    return f"{count} things moved into the kitchen, with estimated use-by dates. " + _shopping_words(ctx.session)


def cooked(ctx: Ctx, a: Cooked, log: Log) -> str:
    if a.meal_id is not None:
        meal = meals.get_meal(ctx.session, a.meal_id)
    elif a.recipe_id is not None:
        meals.get_recipe(ctx.session, a.recipe_id)
        meal = meals.open_meal(ctx.session, a.recipe_id)  # it was planned after all: mark that dinner, or its food would go out twice
    else:
        raise AppError("Give meal_id or recipe_id.")
    recipe = meals.get_recipe(ctx.session, meal.recipe_id if meal else a.recipe_id)
    servings = a.servings or (meal.servings if meal else household.get(ctx.session).people)
    shopping.cooked(ctx.session, log, recipe, servings, meal)
    return _done(log) + " Things without a known amount were left as they are."


# a note that sounds like "somebody does not eat this": that belongs in the list the code checks
_DISLIKES = re.compile(r"\b(hate|hates|dislikes?|allerg\w*|intoleran\w*|never|avoids?|without|no|not|don't|doesn't|can't|cannot|won't|hasst|mag|kein\w*|ohne|nicht)\b", re.I)


def update_household(ctx: Ctx, a: UpdateHousehold, log: Log) -> str:
    home = household.get(ctx.session)
    if a.people and a.people != home.people:
        home.people = a.people
        log.note("home", "change", f"{a.people} {'person' if a.people == 1 else 'people'}")
    if a.diet and a.diet != home.diet:
        home.diet = a.diet
        log.note("home", "change", f"Eating: {a.diet}")
    gone = {names.key_of(x) for x in a.avoid_remove}
    keep = [x for x in home.avoid if names.key_of(x) not in gone]
    new = [x.strip().lower()[:40] for x in a.avoid_add if x.strip()]
    avoid = list(dict.fromkeys([*keep, *new]))
    if avoid != home.avoid:
        for x in avoid:
            if x not in home.avoid:
                log.note("home", "add", f"No {x}")
        for x in home.avoid:
            if x not in avoid:
                log.note("home", "remove", f"{x} is fine again".capitalize())
        home.avoid = avoid
    before = home.notes
    if a.notes is not None and a.notes.strip() != home.notes:
        home.notes = a.notes.strip()
        log.note("home", "change", f"Noted: {home.notes}")
    unlisted = a.notes is not None and not a.avoid_add and _DISLIKES.search(a.notes) and a.notes.strip() != before
    home.set_up = True
    ctx.session.add(home)
    ctx.session.flush()
    out = _done(log) if log else "It was already so."
    if unlisted:
        out += (" NOT CHECKED YET: a note is not checked in dishes. If it names a food that somebody hates or does not eat and that is not under Never "
                f"({', '.join(home.avoid) or 'empty'}), call update_household again now with it in avoid_add.")
    planned = [(m, meals.get_recipe(ctx.session, m.recipe_id)) for m in shopping.upcoming(ctx.session)]
    clash = [f"[meal {m.id}] {r.title}: {', '.join(bad)}" for m, r in planned if (bad := meals.conflicts(ctx.session, r.ingredients))]
    return out + (" These planned dinners no longer fit, offer to replace them: " + "; ".join(clash) + "." if clash else "")


def save_recipe(ctx: Ctx, a: SaveRecipe, log: Log) -> str:
    r = meals.create_recipe(ctx.session, a.title, a.ingredients, a.servings, a.minutes, "Your own recipe", a.steps, saved=True)
    ctx.dishes.append(r.id)
    bad = meals.conflicts(ctx.session, r.ingredients)
    return f"Saved as [recipe {r.id}], not planned yet." + (f" WARNING, tell the customer: it contains {', '.join(bad)}." if bad else "")


def _done(log: Log) -> str:
    return "Done: " + "; ".join(f"{l['area']} {l['op']} {l['text']}" for l in log) + "."


# tool -> (what it takes, what it does, what the screen says meanwhile)
TOOLS: dict[str, tuple[type[BaseModel], Callable[[Ctx, BaseModel, Log], str], str]] = {
    "suggest_dishes": (SuggestDishes, suggest_dishes, "Thinking of dishes"),
    "plan_meals": (PlanMeals, plan_meals, "Planning dinners"),
    "edit_week": (EditWeek, edit_week, "Changing the week"),
    "update_kitchen": (UpdateKitchen, update_kitchen, "Updating the kitchen"),
    "edit_list": (EditList, edit_list, "Updating the list"),
    "put_away": (PutAway, put_away, "Putting things away"),
    "cooked": (Cooked, cooked, "Taking out what you used"),
    "update_household": (UpdateHousehold, update_household, "Noting that down"),
    "save_recipe": (SaveRecipe, save_recipe, "Saving the recipe"),
}


def spec_of(name: str, model: type[BaseModel]) -> dict:
    """The OpenAI description of a tool, with the nested parts written out in place."""
    schema = model.model_json_schema()
    parts = schema.pop("$defs", {})

    def flat(node):
        if isinstance(node, list):
            return [flat(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return flat({**parts[node["$ref"].rsplit("/", 1)[-1]], **{k: v for k, v in node.items() if k != "$ref"}})
        if "anyOf" in node:  # "X or null": the field can simply be left out
            real = [n for n in node["anyOf"] if n.get("type") != "null"]
            return flat({**real[0], **{k: v for k, v in node.items() if k not in ("anyOf", "default")}})
        return {k: flat(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))}

    schema = flat(schema)
    return {"type": "function", "function": {"name": name, "description": schema.pop("description", ""), "parameters": schema}}


def specs() -> list[dict]:
    return [spec_of(name, model) for name, (model, _, _) in TOOLS.items()]


def _not_english(a: BaseModel) -> list[str]:
    """New food names in another script ("दूध"). They would match no recipe and no allergy check, so they never get in.
    Only what is added: something like that already on the list can still be ticked or taken off."""
    if isinstance(a, UpdateKitchen):
        food = [n.item for n in a.add]
    elif isinstance(a, EditList):
        food = a.add
    elif isinstance(a, UpdateHousehold):
        food = a.avoid_add
    elif isinstance(a, SaveRecipe):
        food = a.ingredients
    else:
        dishes = a.dishes if isinstance(a, SuggestDishes) else [m.dish for m in a.meals if m.dish] if isinstance(a, PlanMeals) else []
        food = [i for d in dishes for i in d.ingredients]
    return [f for f in food if any(c.isalpha() and c > "\u024f" for c in f)]


def run(ctx: Ctx, name: str, args: dict) -> str:
    """Runs one tool as one change: it either happens completely or not at all."""
    if name not in TOOLS:
        return f"Error: there is no tool called {name}."
    model, fn, _ = TOOLS[name]
    shown = list(ctx.dishes)
    try:
        given = model.model_validate(args)
        if foreign := _not_english(given):
            return f"Error, nothing was changed: write food names in English and call again: {', '.join(foreign[:10])}."
        with household.change(ctx.session, join=ctx.change) as log:
            answer = fn(ctx, given, log)
    except ValidationError as e:
        first = e.errors()[0]
        return f"Error, nothing was changed: {'.'.join(str(p) for p in first['loc'])}: {first['msg']}."
    except AppError as e:
        ctx.dishes[:] = shown
        return f"Error, nothing was changed: {e.message}"
    ctx.change = log.change or ctx.change
    return answer
