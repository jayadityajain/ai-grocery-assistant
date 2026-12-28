"""Where a food sits in the shop, where it lives at home, and roughly how long it keeps.

The dates are rules of thumb for an unopened or freshly bought item. They are always shown as an estimate
("about 3 days left") and the date on the pack wins.
"""

AISLES = [
    "Fruit & veg", "Bakery", "Meat & fish", "Dairy & eggs", "Frozen", "Tins & jars", "Pasta, rice & grains", "Spices & sauces", "Baking", "Snacks & drinks", "Household", "Other",
]

# aisle -> list of (days it keeps, place at home, words)
_FOODS: dict[str, list[tuple[int | None, str, str]]] = {
    "Fruit & veg": [
        (3, "fridge", "spinach, arugula, salad, lettuce, bean sprout, raspberry, strawberry, basil, mushroom, fresh herb"),
        (5, "fridge", "coriander, parsley, mint, dill, chive, berry, blueberry, grape, asparagus, green bean, broccoli, okra, avocado, spring onion, pak choi, cherry"),
        (7, "fridge", "courgette, aubergine, bell pepper, cucumber, tomato, cherry tomato, cauliflower, kale, leek, celery, fennel, green chili, red chili, chili, mango, pear, peach, plum, curry leaf, sugar snap, corn on the cob, kiwi, melon"),
        (5, "cupboard", "banana"),
        (21, "fridge", "carrot, cabbage, red cabbage, beetroot, radish, parsnip, apple, orange, lemon, lime, ginger, brussels sprout, celeriac, turnip, grapefruit, mandarin, chicory"),
        (30, "cupboard", "onion, red onion, shallot, potato, sweet potato, garlic, pumpkin, squash, butternut squash"),
    ],
    "Bakery": [(4, "cupboard", "bread, roll, bun, baguette, toast, croissant, sourdough, rye bread, pretzel"), (10, "cupboard", "tortilla, wrap, pita, naan, chapati, naan bread, flatbread")],
    "Meat & fish": [
        (2, "fridge", "ground beef, ground meat, mince, chicken, chicken breast, chicken thigh, turkey, fish, salmon, salmon fillet, cod, tuna steak, shrimp, trout, mussel, haddock"),
        (4, "fridge", "beef, pork, lamb, steak, sausage, pork chop, duck, veal"),
        (10, "fridge", "ham, bacon, salami, chorizo, pancetta, smoked salmon"),
    ],
    "Dairy & eggs": [
        (7, "fridge", "milk, cream, ricotta, mozzarella, cottage cheese, whole milk, buttermilk"),
        (14, "fridge", "yogurt, greek yogurt, sour cream, creme fraiche, cream cheese, paneer, quark, skyr, tofu, tempeh, halloumi, oat milk, soy milk, almond milk"),
        (24, "fridge", "egg, feta, cheddar, parmesan, cheese, butter, gouda, gruyere, margarine, emmental, goat cheese"),
    ],
    "Frozen": [(120, "freezer", "frozen pea, pea, frozen berry, ice cream, fish finger, frozen spinach, puff pastry, edamame, frozen vegetable, frozen pizza")],
    "Tins & jars": [(None, "cupboard", "canned tomato, chickpea, kidney bean, black bean, white bean, bean, cannellini bean, coconut milk, tuna, sweetcorn, olive, caper, pickle, gherkin, passata, tomato paste, sardine, anchovy, sun-dried tomato, coconut cream, artichoke, butter bean, baked bean, jackfruit, jam, sauerkraut")],
    "Pasta, rice & grains": [(None, "cupboard", "rice, basmati rice, pasta, spaghetti, penne, noodle, rice noodle, egg noodle, couscous, quinoa, bulgur, lentil, red lentil, green lentil, dal, toor dal, moong dal, chana dal, urad dal, oat, muesli, polenta, lasagne sheet, lasagne, orzo, gnocchi, tagliatelle, macaroni, fusilli, barley, poha, semolina, risotto rice, arborio rice, breadcrumb, cereal, soba, udon, udon noodle")],
    "Spices & sauces": [(None, "cupboard", "salt, black pepper, white pepper, turmeric, ground cumin, cumin seed, cumin, ground coriander, coriander seed, garam masala, chili powder, chili flake, paprika, smoked paprika, cinnamon, oregano, thyme, rosemary, bay leaf, mustard seed, mustard, curry powder, cardamom, clove, nutmeg, italian herb, oil, olive oil, sunflower oil, vegetable oil, rapeseed oil, sesame oil, coconut oil, mustard oil, ghee, vinegar, rice vinegar, balsamic vinegar, soy sauce, fish sauce, hot sauce, ketchup, mayonnaise, tahini, pesto, stock, vegetable stock, chicken stock, stock cube, honey, miso, curry paste, oyster sauce, worcestershire sauce, asafoetida, fenugreek, chaat masala, cayenne pepper, sriracha, sesame seed, star anise, ground ginger, saffron, harissa, hoisin sauce, maple syrup, tamarind, kasuri methi, amchur, garlic powder, onion powder, wine vinegar, lemon juice")],
    "Baking": [(None, "cupboard", "flour, sugar, brown sugar, baking powder, baking soda, yeast, cocoa, cocoa powder, vanilla, vanilla extract, chocolate, dark chocolate, cornstarch, corn flour, cornflour, gram flour, rice flour, almond, walnut, cashew, peanut, hazelnut, pine nut, raisin, date, desiccated coconut, icing sugar, atta, nut, pistachio, pecan, dried fruit, pumpkin seed, sunflower seed, chia seed")],
    "Snacks & drinks": [(None, "cupboard", "coffee, tea, water, juice, orange juice, crisp, biscuit, cola, beer, wine, peanut butter, cracker, cookie, white wine, red wine, popcorn, sparkling water, lemonade")],
    "Household": [(None, "cupboard", "toilet paper, kitchen roll, bin bag, dish soap, detergent, washing powder, soap, shampoo, toothpaste, sponge, foil, baking paper, cling film, tissue, dishwasher tablet, battery, cat food, dog food, nappy, washing-up liquid, light bulb, shower gel, deodorant")],
}
_INDEX = {w.strip(): (aisle, days, place) for aisle, rows in _FOODS.items() for days, place, words in rows for w in words.split(",")}
# things a kitchen simply has in stock: an unknown amount counts as "enough"
BASIC_AISLES = {"Spices & sauces"}


def _lookup(key: str) -> tuple[str, int | None, str]:
    if key in _INDEX:
        return _INDEX[key]
    words = key.split()
    # "smoked cheddar" -> cheddar; "chicken drumstick" -> chicken; endings first, because the last word says what it is
    for i in range(1, len(words)):
        if " ".join(words[i:]) in _INDEX:
            return _INDEX[" ".join(words[i:])]
    for i in range(len(words) - 1, 0, -1):
        if " ".join(words[:i]) in _INDEX:
            return _INDEX[" ".join(words[:i])]
    if words and words[-1] in ("sauce", "paste", "powder", "seed", "masala", "spice", "oil", "vinegar", "stock"):
        return "Spices & sauces", None, "cupboard"
    if words and words[-1] in ("juice", "drink", "beer", "wine"):
        return "Snacks & drinks", None, "cupboard"
    return "Other", None, "cupboard"


def aisle_of(key: str) -> str:
    return _lookup(key)[0]


def place_of(key: str) -> str:
    return _lookup(key)[2]


def days_of(key: str, place: str | None = None) -> int | None:
    """About how many days it keeps from today, or None for things that keep for months."""
    if key.startswith("cooked") or "portion" in key:
        return 3
    if place == "freezer":
        return None
    return _lookup(key)[1] if _lookup(key)[2] != "freezer" else 3
