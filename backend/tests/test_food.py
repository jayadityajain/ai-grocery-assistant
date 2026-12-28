"""Amounts, names, aisles and allergies: the plain code the shopping list stands on."""

import pytest

from app.food import aisles, diet, names, units
from app.food.units import Qty


@pytest.mark.parametrize("line, want", [
    ("300 g chickpeas, drained", (300, "g", "chickpeas")), ("3 onions", (3, "piece", "onions")), ("1.5 kg potatoes", (1.5, "kg", "potatoes")),
    ("1,5 kg potatoes", (1.5, "kg", "potatoes")), ("½ tsp turmeric", (0.5, "tsp", "turmeric")), ("1½ tbsp olive oil", (1.5, "tbsp", "olive oil")),
    ("1 1/2 cups flour", (1.5, "cup", "flour")), ("2 cloves of garlic", (2, "clove", "garlic")), ("salt", (None, None, "salt")),
    ("1-2 green chilies", (2, "piece", "green chilies")), ("a bunch of coriander", (1, "bunch", "coriander")), ("two tins tomatoes", (2, "can", "tomatoes")),
    ("500g spinach", (500, "g", "spinach")), ("6 eggs", (6, "piece", "eggs")), ("some milk", (None, None, "milk")), ("400 g (1 tin) chopped tomatoes", (400, "g", "chopped tomatoes")),
    ("1 l milk", (1, "l", "milk")), ("half a cauliflower", (0.5, "piece", "cauliflower")), ("2 large onions", (2, "piece", "large onions")),
    ("2 garlic cloves", (2, "clove", "garlic")), ("1 garlic clove, crushed", (1, "clove", "garlic")), ("3 large cloves of garlic", (3, "clove", "large garlic")),
    ("1 bulb of garlic", (1, "head", "garlic")), ("2 garlic heads", (2, "head", "garlic")), ("5 whole cloves", (5, "piece", "whole cloves")), ("1 tsp garlic powder", (1, "tsp", "garlic powder")),
])
def test_reads_a_line(line, want):
    assert units.parse_line(line) == want


@pytest.mark.parametrize("a, b", [
    ("Onions", "onion"), ("freshly chopped red onions", "red onion"), ("cilantro", "Fresh coriander leaves"), ("Zucchini", "courgettes"),
    ("tomatoes", "large ripe tomato"), ("chickpeas (drained)", "chickpea"), ("Greek yoghurt", "greek yogurt"), ("garlic cloves", "garlic"),
    ("bay leaves", "bay leaf"), ("tinned tomatoes", "canned tomatoes"), ("eggs", "egg"), ("salt", "sea salt"),
    ("extra virgin olive oil", "olive oil"), ("red lentils", "masoor dal"), ("frozen peas", "frozen pea"), ("a cauliflower", "cauliflower"),
])
def test_same_food(a, b):
    assert names.key_of(a) == names.key_of(b)


@pytest.mark.parametrize("have, need, yes", [
    ("basmati rice", "rice", True), ("rice", "basmati rice", False), ("coconut milk", "milk", False), ("milk", "coconut milk", False), ("chicken breast", "chicken", False),
    ("peanut butter", "butter", False), ("sweet potatoes", "potatoes", False), ("cherry tomatoes", "tomatoes", True), ("red onions", "onions", True), ("spring onions", "onions", False),
    ("chicken stock", "chicken", False), ("sour cream", "cream", False), ("greek yogurt", "yogurt", True), ("olive oil", "oil", True), ("sesame oil", "oil", False),
])
def test_what_stands_in_for_what(have, need, yes):
    assert names.covers(names.key_of(have), names.key_of(need)) is yes


def test_never_compares_what_cannot_be_compared():
    assert units.convert(Qty(1, "bunch"), "g", "coriander") is None
    assert units.convert(Qty(3, "piece"), "g", "dragonfruit") is None
    assert units.convert(Qty(3, "piece"), "g", "onion") == Qty(330, "g")
    assert units.add_all([Qty(300, "g"), Qty(1, "bunch"), Qty(200, "g")], "coriander") == [Qty(500, "g"), Qty(1, "bunch")]


@pytest.mark.parametrize("q, want", [(Qty(1500, "g"), "1.5 kg"), (Qty(2, "bunch"), "2 bunches"), (Qty(1, "clove"), "1 clove"), (Qty(3, "piece"), "3"), (Qty(0.5, "piece"), "½"), (Qty(250, "ml"), "250 ml")])
def test_labels(q, want):
    assert units.label(q) == want


def test_rounds_up_for_the_shop():
    assert units.round_up(Qty(367, "g")) == Qty(400, "g")
    assert units.round_up(Qty(2.4, "piece")) == Qty(3, "piece")
    assert units.round_up(Qty(300, "g")) == Qty(300, "g")


@pytest.mark.parametrize("food, aisle", [("Baby spinach", "Fruit & veg"), ("smoked cheddar", "Dairy & eggs"), ("chicken drumsticks", "Meat & fish"), ("toilet paper", "Household"), ("ground cumin", "Spices & sauces"), ("basmati rice", "Pasta, rice & grains"), ("xanthan thing", "Other"), ("tinned tomatoes", "Tins & jars"), ("wholemeal bread", "Bakery")])
def test_aisles(food, aisle):
    assert aisles.aisle_of(names.key_of(food)) == aisle


@pytest.mark.parametrize("food, rule", [
    ("roasted cashews", "nuts"), ("unsalted butter", "dairy"), ("ghee", "lactose"), ("plain flour", "gluten"), ("soy sauce", "gluten"), ("king prawns", "shellfish"), ("large eggs", "egg"),
    ("peanut butter", "peanuts"), ("tahini", "sesame"), ("pesto", "nuts"), ("fresh coriander", "cilantro"), ("smoked bacon", "pork"), ("fish sauce", "fish"), ("egg noodles", "eggs"),
    ("scampi", "seafood"), ("crème fraîche", "dairy"), ("peanut butter", "nuts"), ("chopped walnuts", "nut allergy"), ("shiitake", "mushrooms"), ("red bell peppers", "peppers"),
    ("worcestershire sauce", "fish"), ("mayo", "eggs"), ("spelt flour", "gluten"), ("ground almonds", "tree nuts"), ("raw king prawns, peeled", "shellfish allergy"), ("cheddar", "cow's milk"),
])
def test_avoided_food_is_caught(food, rule):
    assert diet.conflicts([food], "everything", [rule])


@pytest.mark.parametrize("food, rule", [("coconut milk", "dairy"), ("peanut butter", "dairy"), ("rice noodles", "gluten"), ("aubergine", "egg"), ("eggplant", "egg"), ("butternut squash", "nuts"), ("oyster mushrooms", "shellfish"), ("nutmeg", "nuts"), ("lactose-free milk", "lactose"), ("peanut butter", "tree nuts"), ("butter beans", "dairy"), ("black pepper", "peppers"), ("coconut", "nuts"), ("corn tortillas", "gluten"), ("water chestnuts", "nuts")])
def test_harmless_food_is_not(food, rule):
    assert diet.conflicts([food], "everything", [rule]) == []


def test_diets():
    assert diet.conflicts(["pork sausages"], "halal", []) and diet.conflicts(["sausages"], "no pork", [])
    assert diet.conflicts(["beef sausages", "wine vinegar"], "halal", []) == []
    assert diet.conflicts(["chicken thighs", "rice"], "vegetarian", []) == ["chicken thighs (meat)"]
    assert diet.conflicts(["yogurt", "vegan mince"], "vegan", []) == ["yogurt (dairy)"]
    assert diet.conflicts(["yogurt", "eggs"], "vegetarian", []) == []
