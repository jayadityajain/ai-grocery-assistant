"""An example kitchen, so the app can be tried in one click (and undone in one click)."""

from sqlmodel import Session

from app.services import household, kitchen, meals, shopping
from app.services.household import Log
from app.services.clock import today
from datetime import timedelta

_KITCHEN = [
    "250 g spinach", "6 eggs", "200 g feta", "4 tomatoes", "1 cauliflower", "500 g yogurt", "3 onions", "1 head garlic", "1 kg basmati rice",
    "500 g red lentils", "1 can chickpeas", "500 g spaghetti", "1 l milk", "2 lemons", "ginger", "salt", "black pepper", "olive oil", "turmeric", "cumin seeds", "garam masala", "chili flakes",
]
_DISHES = [
    ("Spinach and feta frittata", 25, "Uses the spinach before it wilts",
     ["6 eggs", "200 g spinach", "100 g feta", "1 onion", "1 tbsp olive oil", "black pepper"]),
    ("Dal tadka with rice", 35, "Almost all of it is in your cupboard",
     ["200 g red lentils", "150 g basmati rice", "1 onion", "2 tomatoes", "3 cloves garlic", "1 tsp cumin seeds", "1 tsp turmeric", "20 g butter", "1 bunch coriander"]),
    ("Roast cauliflower and chickpea bowls", 40, "One tray, and the cauliflower gets used",
     ["1 cauliflower", "1 can chickpeas", "150 g yogurt", "1 lemon", "1 tsp garam masala", "2 tbsp olive oil", "1 cucumber", "2 flatbreads"]),
]


def fill(session: Session, log: Log) -> None:
    from app.food.units import parse_line

    for line in _KITCHEN:
        amount, unit, name = parse_line(line)
        kitchen.add(session, log, name, amount, unit)
    for n, (title, minutes, why, ingredients) in enumerate(_DISHES):
        recipe = meals.create_recipe(session, title, ingredients, servings=2, minutes=minutes, why=why)
        meals.plan(session, log, recipe, today() + timedelta(days=n))
    shopping.add(session, log, "kitchen roll")
    home = household.get(session)
    home.set_up = True
    session.add(home)
    log[:] = [{"area": "kitchen", "op": "add", "text": f"{len(_KITCHEN)} things in the kitchen"}, {"area": "week", "op": "add", "text": f"{len(_DISHES)} dinners"},
              {"area": "list", "op": "add", "text": "Kitchen roll"}]
