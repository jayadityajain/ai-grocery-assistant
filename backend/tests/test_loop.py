"""The loop: kitchen -> week -> list -> kitchen, and undo."""

from datetime import date, datetime, timedelta

import pytest

from app.models import KitchenItem
from app.services import clock, household, kitchen, meals, shopping
from app.services.household import AppError, change
from app.view import state
from sqlmodel import select


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    now = {"t": datetime(2026, 12, 23, 17, 0)}
    monkeypatch.setattr(clock, "now", lambda: now["t"])
    return now


TODAY = date(2026, 12, 23)


def have(session, *lines):
    from app.food.units import parse_line
    with change(session) as log:
        for l in lines:
            a, u, n = parse_line(l)
            kitchen.add(session, log, n, a, u)


def dinner(session, day=0, *ingredients, servings=2, title="Dish"):
    with change(session) as log:
        r = meals.create_recipe(session, title, list(ingredients), servings=2, minutes=20)
        m = meals.plan(session, log, r, TODAY + timedelta(days=day), servings)
    return m


def to_buy(session):
    return {l.key: l.label for l in shopping.work_out(session)[0]}


def to_check(session):
    return {l.key: l.note for l in shopping.work_out(session)[1]}


def at_home(session):
    return {i.key: kitchen.words(i) for i in kitchen.items(session)}


def test_list_is_the_week_minus_the_kitchen(session):
    have(session, "200 g spinach", "3 onions", "1 kg basmati rice")
    dinner(session, 0, "300 g spinach", "1 onion", "150 g rice", "200 g feta")
    assert to_buy(session) == {"spinach": "100 g", "feta": "200 g"}


def test_two_dinners_share_what_there_is(session):
    have(session, "3 onions")
    dinner(session, 0, "2 onions")
    dinner(session, 1, "2 onions", "1 bunch coriander")
    dinner(session, 2, "30 g coriander")
    assert to_buy(session) == {"onion": "1", "coriander": "1 bunch + 30 g"}  # grams and bunches are not guessed together


def test_servings_scale(session):
    dinner(session, 0, "200 g pasta", servings=5)
    assert to_buy(session) == {"pasta": "500 g"}


def test_unknown_amount_asks_to_check_but_not_for_spices(session):
    have(session, "feta", "turmeric", "1 bunch coriander")
    dinner(session, 0, "200 g feta", "1 tsp turmeric", "30 g coriander", "2 tsp garam masala")
    assert to_check(session) == {"feta": "you have some", "coriander": "you have 1 bunch"}
    assert to_buy(session) == {"garam masala": ""}


def test_check_answers(session):
    have(session, "feta")
    dinner(session, 0, "200 g feta")
    with change(session) as log:
        shopping.buy_checked(session, log, "feta")
    assert to_buy(session) == {"feta": "200 g"} and not to_check(session)
    household.undo(session)
    with change(session) as log:
        shopping.have_it(session, log, "feta")
    assert not to_buy(session) and not to_check(session)


def test_hand_written_and_planned_become_one_line(session):
    dinner(session, 0, "500 ml milk")
    with change(session) as log:
        shopping.add(session, log, "Milk", 1, "l")
        shopping.add(session, log, "bin bags")
    assert to_buy(session) == {"milk": "1.5 l", "bin bag": ""}


def test_shopping_trip_puts_everything_in_the_kitchen(session):
    have(session, "200 g spinach")
    dinner(session, 1, "300 g spinach", "4 eggs", "1 tsp paprika")
    with change(session) as log:
        shopping.add(session, log, "kitchen roll")
        for key in ("spinach", "egg", "paprika", "kitchen roll"):
            shopping.tick(session, log, key, True)
    with change(session) as log:
        shopping.put_away(session, log)
    assert to_buy(session) == {} and to_check(session) == {}
    assert at_home(session)["egg"] == "4 Eggs"
    egg = session.exec(select(KitchenItem).where(KitchenItem.key == "egg")).one()
    assert egg.place == "fridge" and egg.use_by_guess and egg.use_by > TODAY


def test_only_ticked_things_are_put_away(session):
    dinner(session, 0, "4 eggs", "200 g feta")
    with pytest.raises(AppError):
        with change(session) as log:
            shopping.put_away(session, log)
    with change(session) as log:
        shopping.tick(session, log, "egg", True)
    with change(session) as log:
        shopping.put_away(session, log)
    assert to_buy(session) == {"feta": "200 g"}


def test_a_tick_does_not_hide_a_larger_need(session):
    dinner(session, 0, "4 eggs")
    with change(session) as log:
        shopping.tick(session, log, "egg", True)
    assert shopping.work_out(session)[0][0].ticked
    dinner(session, 1, "4 eggs")
    line = shopping.work_out(session)[0][0]
    assert line.label == "8" and not line.ticked


def test_cooking_uses_things_up(session):
    have(session, "250 g spinach", "6 eggs", "olive oil", "3 onions")
    m = dinner(session, 0, "245 g spinach", "4 eggs", "1 tbsp olive oil", "110 g onions")
    with change(session) as log:
        shopping.cooked(session, log, meals.get_recipe(session, m.recipe_id), 2, m)
    assert at_home(session) == {"egg": "2 Eggs", "olive oil": "Olive oil", "onion": "2 Onions"}
    assert to_buy(session) == {}
    with pytest.raises(AppError):
        shopping.cooked(session, household.Log(), meals.get_recipe(session, m.recipe_id), 2, m)


def test_oldest_pack_is_used_first(session):
    with change(session) as log:
        kitchen.add(session, log, "yogurt", 500, "g", use_by=TODAY + timedelta(days=9))
        kitchen.add(session, log, "yogurt", 200, "g", use_by=TODAY + timedelta(days=1))
    m = dinner(session, 0, "300 g yogurt")
    with change(session) as log:
        shopping.cooked(session, log, meals.get_recipe(session, m.recipe_id), 2, m)
    left = kitchen.items(session)
    assert [(i.amount, i.use_by) for i in left] == [(400, TODAY + timedelta(days=9))]


def test_moving_swaps_and_a_past_dinner_is_asked_about(session, fixed_day):
    a, b = dinner(session, 0, "1 leek", title="A"), dinner(session, 1, "1 lime", title="B")
    with change(session) as log:
        meals.move(session, log, a.id, TODAY + timedelta(days=1))
    session.refresh(a), session.refresh(b)
    assert (a.day, b.day) == (TODAY + timedelta(days=1), TODAY)
    fixed_day["t"] += timedelta(days=1)
    s = state(session)
    assert [m["id"] for m in s["unanswered"]] == [b.id]
    assert to_buy(session) == {"leek": "1"}  # nobody shops for yesterday


def test_undo_goes_back_step_by_step(session):
    have(session, "3 onions")
    dinner(session, 0, "5 onions")
    first = household.undoable(session)
    with change(session) as log:
        kitchen.remove(session, log, kitchen.items(session)[0].id)
    second = log.change.id
    assert to_buy(session) == {"onion": "5"}
    with pytest.raises(AppError):
        household.undo(session, first)  # not the newest
    household.undo(session, second)
    assert to_buy(session) == {"onion": "2"} and household.undoable(session) == first
    household.undo(session)
    assert to_buy(session) == {} and at_home(session) == {"onion": "3 Onions"}
    dinner(session, 0, "1 leek")
    assert household.undoable(session) not in (first, second)
    household.undo(session)
    household.undo(session)
    assert at_home(session) == {} and household.undoable(session) is None


def test_a_change_that_fails_leaves_nothing_behind(session):
    with pytest.raises(AppError):
        with change(session) as log:
            kitchen.add(session, log, "milk")
            kitchen.remove(session, log, 999)
    assert at_home(session) == {} and household.undoable(session) is None


def test_adding_twice(session):
    have(session, "500 g rice", "1 kg rice", "milk", "1 l milk")
    assert at_home(session) == {"rice": "1.5 kg Rice", "milk": "1 l Milk"}


def test_freezer_stops_the_clock(session):
    have(session, "500 g chicken")
    item = kitchen.items(session)[0]
    assert item.use_by == TODAY + timedelta(days=2)
    with change(session) as log:
        kitchen.change_item(session, log, item.id, place="freezer")
    assert kitchen.items(session)[0].use_by is None


def test_api_buttons(client):
    s = client.post("/api/example").json()["state"]
    assert len(s["kitchen"]) > 15 and sum(len(d["meals"]) for d in s["week"]) == 3
    keys = {l["key"] for l in s["list"]["lines"]}
    assert keys == {"coriander", "butter", "cucumber", "flatbread", "kitchen roll"}
    s = client.post("/api/list/do", json={"key": "butter", "do": "tick"}).json()["state"]
    s = client.post("/api/list/put-away").json()["state"]
    assert "butter" not in {l["key"] for l in s["list"]["lines"]} and "Butter" in {k["name"] for k in s["kitchen"]}
    assert client.post("/api/kitchen", json={"text": "2 leeks"}).status_code == 200
    r = client.delete("/api/kitchen/9999")
    assert r.status_code == 404 and "kitchen" in r.json()["message"]
    meal = s["week"][0]["meals"][0]["id"]
    s = client.post(f"/api/meals/{meal}/cooked").json()["state"]
    assert s["week"][0]["meals"][0]["cooked"]
    assert client.post("/api/undo").status_code == 200
    s = client.put("/api/home", json={"people": 3, "diet": "vegan", "avoid": ["Nuts", ""]}).json()["state"]
    assert s["home"]["avoid"] == ["nuts"]
    assert any(r["warnings"] for r in s["recipes"].values())  # the frittata is no longer for this household


def test_planning_the_same_dish_twice_on_a_day_counts_once(session):
    first = dinner(session, 1, "2 onions")
    recipe = meals.get_recipe(session, first.recipe_id)
    with change(session) as log:
        again = meals.plan(session, log, recipe, first.day)
    assert again.id == first.id and log.change is None  # nothing happened, so there is nothing to undo
    with change(session) as log:
        meals.plan(session, log, recipe, first.day, servings=4)
    assert to_buy(session) == {"onion": "4"} and log.change
    with change(session) as log:
        other_day = meals.plan(session, log, recipe, first.day + timedelta(days=1))
    assert other_day.id != first.id


def test_a_cooked_dish_can_be_planned_again_on_the_same_day(session):
    first = dinner(session, 0, "2 onions")
    recipe = meals.get_recipe(session, first.recipe_id)
    with change(session) as log:
        shopping.cooked(session, log, recipe, 2, first)
    with change(session) as log:
        assert meals.plan(session, log, recipe, TODAY).id != first.id


@pytest.mark.parametrize("line", ["2 garlic cloves", "2 cloves garlic", "2 large garlic cloves"])
def test_garlic_is_counted_in_cloves(session, line):
    have(session, "1 head garlic")
    dinner(session, 0, line)
    assert to_buy(session) == {} and to_check(session) == {}  # one head is enough for two cloves
    dinner(session, 1, "12 garlic cloves")
    assert to_buy(session) == {"garlic": "4 cloves"}


def test_the_dinner_that_we_cooked_it_means(session):
    r = meals.create_recipe(session, "Dal", ["200 g red lentils"], 2, 30)
    assert meals.open_meal(session, r.id) is None
    with change(session) as log:
        later = meals.plan(session, log, r, TODAY + timedelta(days=2))
    assert meals.open_meal(session, r.id).id == later.id
    with change(session) as log:
        today = meals.plan(session, log, r, TODAY)
    assert meals.open_meal(session, r.id).id == today.id
