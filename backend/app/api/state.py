"""Everything a button on the screen can do. Same services as the chat, so both always agree."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.db import get_session
from app.food import units
from app.food.diet import DIETS
from app.services import example, household, kitchen, meals, shopping
from app.services.household import AppError, change
from app.view import recipe_view, state

router = APIRouter(prefix="/api", tags=["household"])
Db = Depends(get_session)


def _answer(session: Session, log: household.Log) -> dict:
    return {"state": state(session), "change": {"id": log.change.id, "lines": log.change.lines} if log.change else None}


@router.get("/state")
def get_state(session: Session = Db):
    return state(session)


@router.post("/undo")
def undo(session: Session = Db):
    row = household.undo(session)
    return {"state": state(session), "undone": row.id}


class HomeIn(BaseModel):
    people: int = Field(ge=1, le=20)
    diet: str
    avoid: list[str] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=400)


@router.put("/home")
def save_home(body: HomeIn, session: Session = Db):
    if body.diet not in DIETS:
        raise AppError("I don't know that way of eating.")
    with change(session) as log:
        home = household.get(session)
        home.people, home.diet, home.notes, home.set_up = body.people, body.diet, body.notes.strip(), True
        home.avoid = list(dict.fromkeys(a.strip().lower()[:40] for a in body.avoid if a.strip()))
        session.add(home)
        log.note("home", "change", "Your household")
    return _answer(session, log)


@router.post("/example")
def fill_example(session: Session = Db):
    with change(session) as log:
        example.fill(session, log)
    return _answer(session, log)


# ----- kitchen -----


class ItemIn(BaseModel):
    text: str = Field(min_length=1, max_length=120)  # "500 g spinach"
    place: Literal["fridge", "freezer", "cupboard"] | None = None


@router.post("/kitchen")
def add_item(body: ItemIn, session: Session = Db):
    amount, unit, name = units.parse_line(body.text)
    with change(session) as log:
        kitchen.add(session, log, name, amount, unit, body.place)
    return _answer(session, log)


class ItemPatch(BaseModel):
    text: str | None = Field(default=None, max_length=120)  # amount and name together, as on the screen
    place: Literal["fridge", "freezer", "cupboard"] | None = None
    use_by: date | None = None


@router.patch("/kitchen/{item_id}")
def patch_item(item_id: int, body: ItemPatch, session: Session = Db):
    given = body.model_dump(exclude_unset=True)
    if text := given.pop("text", None):
        given["amount"], given["unit"], given["name"] = units.parse_line(text)
    with change(session) as log:
        kitchen.change_item(session, log, item_id, **given)
    return _answer(session, log)


@router.delete("/kitchen/{item_id}")
def remove_item(item_id: int, session: Session = Db):
    with change(session) as log:
        kitchen.remove(session, log, item_id)
    return _answer(session, log)


# ----- shopping list -----


class LineIn(BaseModel):
    text: str = Field(min_length=1, max_length=120)


@router.post("/list")
def add_line(body: LineIn, session: Session = Db):
    amount, unit, name = units.parse_line(body.text)
    with change(session) as log:
        shopping.add(session, log, name, amount, unit)
    return _answer(session, log)


class LineAction(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    do: Literal["tick", "untick", "have", "remove", "buy"]


@router.post("/list/do")
def line_action(body: LineAction, session: Session = Db):
    with change(session) as log:
        if body.do in ("tick", "untick"):
            shopping.tick(session, log, body.key, body.do == "tick")
        elif body.do == "have":
            shopping.have_it(session, log, body.key)
        elif body.do == "buy":
            shopping.buy_checked(session, log, body.key)
        else:
            shopping.take_off(session, log, body.key)
    return _answer(session, log)


@router.post("/list/put-away")
def put_away(session: Session = Db):
    with change(session) as log:
        shopping.put_away(session, log)
    return _answer(session, log)


# ----- week and dishes -----


class PlanIn(BaseModel):
    recipe_id: int
    day: date
    servings: int | None = Field(default=None, ge=1, le=30)


@router.post("/meals")
def add_meal(body: PlanIn, session: Session = Db):
    with change(session) as log:
        meals.plan(session, log, meals.get_recipe(session, body.recipe_id), body.day, body.servings)
    return _answer(session, log)


class MealPatch(BaseModel):
    day: date | None = None
    servings: int | None = Field(default=None, ge=1, le=30)


@router.patch("/meals/{meal_id}")
def patch_meal(meal_id: int, body: MealPatch, session: Session = Db):
    with change(session) as log:
        if body.day:
            meals.move(session, log, meal_id, body.day)
        if body.servings:
            meals.set_servings(session, log, meal_id, body.servings)
    return _answer(session, log)


@router.delete("/meals/{meal_id}")
def remove_meal(meal_id: int, session: Session = Db):
    with change(session) as log:
        meals.unplan(session, log, meal_id)
    return _answer(session, log)


@router.post("/meals/{meal_id}/cooked")
def cooked_meal(meal_id: int, session: Session = Db):
    with change(session) as log:
        meal = meals.get_meal(session, meal_id)
        shopping.cooked(session, log, meals.get_recipe(session, meal.recipe_id), meal.servings, meal)
    return _answer(session, log)


class CookedIn(BaseModel):
    servings: int = Field(ge=1, le=30)


@router.post("/recipes/{recipe_id}/cooked")
def cooked_recipe(recipe_id: int, body: CookedIn, session: Session = Db):
    with change(session) as log:
        shopping.cooked(session, log, meals.get_recipe(session, recipe_id), body.servings)
    return _answer(session, log)


@router.get("/recipes/{recipe_id}")
def one_recipe(recipe_id: int, servings: int | None = None, session: Session = Db):
    return recipe_view(session, meals.get_recipe(session, recipe_id), max(1, min(30, servings)) if servings else None)


class SaveIn(BaseModel):
    saved: bool


@router.put("/recipes/{recipe_id}/saved")
def save_recipe(recipe_id: int, body: SaveIn, session: Session = Db):
    recipe = meals.get_recipe(session, recipe_id)
    recipe.saved = body.saved
    session.add(recipe)
    session.commit()
    return {"state": state(session), "change": None}
