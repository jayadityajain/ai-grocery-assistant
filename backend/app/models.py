"""The database tables. One database = one household (the app has no logins, see README)."""

from datetime import date, datetime

from pydantic import NaiveDatetime
from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from app.services import clock


def _now() -> datetime:
    return clock.now()  # looked up each time, so tests can move the clock


class Household(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    people: int = 2
    diet: str = "everything"  # one of app.food.diet.DIETS
    avoid: list[str] = Field(default_factory=list, sa_column=Column(JSON))  # allergies: checked by code in every dish
    notes: str = ""  # "no mushrooms please, quick dinners on Tuesdays": taste, for the AI to read
    set_up: bool = False  # False until the first-run questions are answered or skipped
    version: int = 0  # goes up with every change; undo needs it


class KitchenItem(SQLModel, table=True):
    """Something that is at home. amount None = "there is some, we do not know how much"."""

    id: int | None = Field(default=None, primary_key=True)
    name: str
    key: str = Field(index=True)  # names.key_of(name)
    amount: float | None = None
    unit: str | None = None
    place: str = "cupboard"  # fridge / freezer / cupboard
    use_by: date | None = None
    use_by_guess: bool = True  # True = our rule of thumb, False = the customer said the date
    added_at: NaiveDatetime = Field(default_factory=_now)


class Recipe(SQLModel, table=True):
    """A dish. Never edited after it was made (a changed dish is a new row), only `steps` and `saved` are filled in later."""

    id: int | None = Field(default=None, primary_key=True)
    title: str
    why: str = ""  # one short line: why this dish, for this household, now
    servings: int = 2
    minutes: int = 30
    ingredients: list[dict] = Field(default_factory=list, sa_column=Column(JSON))  # [{name, key, amount, unit}]
    steps: list[dict] = Field(default_factory=list, sa_column=Column(JSON))  # [{text, minutes}], written when first opened
    saved: bool = False
    created_at: NaiveDatetime = Field(default_factory=_now)


class Meal(SQLModel, table=True):
    """A dish on a day."""

    id: int | None = Field(default=None, primary_key=True)
    day: date = Field(index=True)
    recipe_id: int = Field(foreign_key="recipe.id")
    servings: int = 2
    cooked_at: NaiveDatetime | None = None


class ListItem(SQLModel, table=True):
    """Something the customer put on the list by hand. What the planned dinners need is NOT stored: it is worked out
    each time from the week minus the kitchen (services/shopping.py), so the list can never be out of date."""

    id: int | None = Field(default=None, primary_key=True)
    name: str
    key: str = Field(index=True)
    amount: float | None = None
    unit: str | None = None


class ListMark(SQLModel, table=True):
    """A tick on the list. `label` is the amount at that moment: if more is needed later, the tick no longer counts."""

    key: str = Field(primary_key=True)
    label: str = ""


class Change(SQLModel, table=True):
    """Undo: what the household looked like before a change."""

    id: int | None = Field(default=None, primary_key=True)
    lines: list[dict] = Field(default_factory=list, sa_column=Column(JSON))  # what changed, in words
    before: dict = Field(default_factory=dict, sa_column=Column(JSON))
    version_before: int
    version_after: int
    undone: bool = False
    created_at: NaiveDatetime = Field(default_factory=_now)


class ChatMessage(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    role: str  # user / assistant
    text: str
    cards: list[dict] = Field(default_factory=list, sa_column=Column(JSON))  # [{kind: "dishes", recipe_ids}, {kind: "changes", change_id, lines}]
    memo: str = ""  # short note for the AI's memory, never shown
    created_at: NaiveDatetime = Field(default_factory=_now)


class LlmCallLog(SQLModel, table=True):
    """Every AI call with its cost. The daily limit is read from here."""

    id: int | None = Field(default=None, primary_key=True)
    model: str
    purpose: str = "chat"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    error: str = ""
    created_at: NaiveDatetime = Field(default_factory=_now)
