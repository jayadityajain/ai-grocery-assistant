"""The whole household as one JSON answer. Every endpoint returns it after a change, so the screen is always right."""

from datetime import timedelta

from sqlmodel import Session, col, select

from app.assistant import llm
from app.food import units
from app.food.diet import DIETS
from app.models import Meal, Recipe
from app.services import clock, household, kitchen, meals, shopping

SOON = 2  # days: "use this first"


def _meal(m: Meal) -> dict:
    return {"id": m.id, "day": m.day.isoformat(), "recipe_id": m.recipe_id, "servings": m.servings, "cooked": m.cooked_at is not None}


def recipe_view(session: Session, r: Recipe, servings: int | None = None) -> dict:
    servings = servings or r.servings
    needs = shopping.dish_needs(session, r, servings)
    rows = shopping.scaled(r, servings)
    return {
        "id": r.id, "title": r.title, "why": r.why, "servings": servings, "minutes": r.minutes, "saved": r.saved, "steps": r.steps,
        "ingredients": [{"name": i["name"], "amount": units.amount_label(i["amount"], i["unit"]), "status": n.status, "note": n.note}
                        for i, n in zip(rows, needs, strict=True)],
        "missing": [n.name for n in needs if n.status == "missing"],
        "check": [n.name for n in needs if n.status == "check"],
        "warnings": meals.conflicts(session, r.ingredients),
    }


def _line(l: shopping.Line) -> dict:
    return {"key": l.key, "name": l.name, "amount": l.label, "aisle": l.aisle, "meals": l.meals, "by_hand": l.item_id is not None,
            "note": l.note, "ticked": l.ticked}


def state(session: Session) -> dict:
    today = clock.today()
    home = household.get(session)
    ahead, unanswered = meals.recent(session)
    buy, check, shelves = shopping.work_out(session)
    days = [today + timedelta(days=n) for n in range(meals.DAYS_SHOWN)]
    days += sorted({m.day for m in ahead} - set(days))
    wanted = {m.recipe_id for m in [*ahead, *unanswered]}
    newest = session.exec(select(Recipe).order_by(col(Recipe.id).desc()).limit(60)).all()
    saved = meals.saved_recipes(session)
    recipes = {r.id: r for r in [*newest, *saved, *(session.get(Recipe, i) for i in wanted)]}
    return {
        "today": today.isoformat(),
        "home": {"people": home.people, "diet": home.diet, "avoid": home.avoid, "notes": home.notes, "set_up": home.set_up},
        "diets": list(DIETS),
        "kitchen": [{
            "id": s.item.id, "name": s.item.name, "amount": s.item.amount, "unit": s.item.unit, "label": units.amount_label(s.item.amount, s.item.unit),
            "place": s.item.place, "use_by": s.item.use_by.isoformat() if s.item.use_by else None, "guess": s.item.use_by_guess,
            "days_left": (s.item.use_by - today).days if s.item.use_by else None,
            "soon": s.item.use_by is not None and (s.item.use_by - today).days <= SOON,
            "meals": list(dict.fromkeys(s.used_by)),
        } for s in shelves],
        "week": [{"day": d.isoformat(), "meals": [_meal(m) for m in ahead if m.day == d]} for d in days],
        "unanswered": [_meal(m) for m in unanswered],
        "list": {"lines": [_line(l) for l in buy], "check": [_line(l) for l in check]},
        "recipes": {str(i): recipe_view(session, r) for i, r in recipes.items()},
        "saved": [r.id for r in saved],
        "undo": household.undoable(session),
        "chat_ready": llm.ready(),
    }
