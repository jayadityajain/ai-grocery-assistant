"""Does a dish contain something this household does not eat? Plain code, so it does not depend on the AI remembering.

It reads ingredient NAMES only. It cannot know what is inside a ready-made sauce, so the app never says a dish is "safe".
"""

import unicodedata

from app.food.names import key_of

_MEAT = "chicken beef pork lamb turkey duck veal bacon ham salami chorizo pancetta sausage mince steak meat prosciutto gelatin gelatine lard mutton goat-meat pepperoni guanciale rabbit venison goose bratwurst frankfurter meatball liver burger nduja speck lardon bresaola jerky keema gammon brisket sirloin mortadella hotdog ribs kebab"
_FISH = "fish salmon cod tuna trout anchovy sardine haddock mackerel seabass bass halibut plaice pollock herring tilapia monkfish sole eel caviar roe worcestershire surimi dashi bonito snapper kipper sprat whitebait"
_SHELLFISH = "shrimp mussel crab lobster squid clam oyster scallop octopus calamari prawn scampi langoustine crayfish cockle krill"
_DAIRY = "milk butter ghee cream cheese yogurt paneer parmesan mozzarella cheddar feta ricotta quark skyr gouda gruyere halloumi buttermilk emmental mascarpone pesto khoya raita pecorino brie camembert burrata custard whey kefir creme lassi labneh provolone manchego stilton roquefort gorgonzola edam comte curd bechamel alfredo casein havarti queso tzatziki"
_EGG = "egg mayonnaise meringue mayo aioli hollandaise custard brioche tamago"
_GLUTEN = "flour wheat bread pasta spaghetti penne noodle couscous bulgur semolina barley rye seitan breadcrumb tortilla naan chapati lasagne orzo gnocchi tagliatelle macaroni fusilli pita baguette bun roll atta cracker udon croissant toast filo pastry ramen beer pretzel wrap linguine fettuccine rigatoni flatbread sourdough paratha roti puri panko spelt farro freekeh malt bagel brioche wonton dumpling pizza vermicelli ciabatta focaccia cake biscuit cookie tempura matzo gyoza spaetzle crouton pappardelle cannelloni ravioli tortellini crepe waffle pancake crumpet muffin bran hoisin teriyaki durum einkorn emmer triticale crispbread rusk breadstick"
_NUTS = "almond cashew walnut hazelnut pistachio pecan nut macadamia marzipan praline nutella pesto brazil frangipane amaretto gianduja"
GROUPS: dict[str, set[str]] = {
    "meat": set(_MEAT.split()), "pork": set("pork bacon ham salami chorizo pancetta prosciutto lard pepperoni guanciale gammon lardon speck bratwurst nduja mortadella sausage frankfurter hotdog gelatin gelatine".split()),
    "beef": set("beef steak veal mince bresaola brisket sirloin".split()), "fish": set(_FISH.split()), "shellfish": set(_SHELLFISH.split()),
    "dairy": set(_DAIRY.split()), "egg": set(_EGG.split()), "gluten": set(_GLUTEN.split()), "nut": set(_NUTS.split()),
    "peanut": {"peanut", "satay"}, "any nut": {*_NUTS.split(), "peanut", "satay"}, "soy": {"soy", "tofu", "tempeh", "edamame", "miso", "soya", "tamari", "teriyaki", "hoisin", "natto", "shoyu"}, "sesame": {"sesame", "tahini", "hummus", "halva", "za'atar", "zaatar", "dukkah"},
    "alcohol": set("wine beer rum vodka brandy whisky whiskey sherry mirin sake prosecco champagne cider gin liqueur marsala bourbon cognac ale stout amaretto".split()), "honey": {"honey"},
    "celery": {"celery", "celeriac"}, "mustard": {"mustard"}, "mushroom": set("mushroom shiitake portobello porcini chanterelle champignon enoki".split()),
}
# "nuts" without more words: people nearly always mean peanuts too
_ALIASES = {"nuts": "any nut", "nut": "any nut", "tree nuts": "nut", "tree nut": "nut", "peanuts": "peanut", "eggs": "egg", "lactose": "dairy", "milk": "dairy", "wheat": "gluten", "seafood": "shellfish", "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish", "soya": "soy", "crustaceans": "shellfish", "cow's milk": "dairy", "cows milk": "dairy", "cheese and milk": "dairy", "peppers": "bell pepper", "pepper": "bell pepper", "sesame seeds": "sesame", "mushrooms": "mushroom", "soy sauce": "soy", "soybeans": "soy"}
_NOISE = {"no", "any", "all", "allergy", "allergic", "to", "products", "product", "intolerance", "free", "without"}
DIETS: dict[str, list[str]] = {
    "everything": [], "vegetarian": ["meat", "fish", "shellfish"], "vegan": ["meat", "fish", "shellfish", "dairy", "egg", "honey"],
    "pescatarian": ["meat"], "halal": ["pork", "alcohol"], "no beef": ["beef"], "no pork": ["pork"],
}
# plant-based or gluten-free versions, by the words in the name
_EXCEPT = {
    "dairy": {"coconut", "almond", "oat", "soy", "soya", "cashew", "peanut", "apple", "vegan", "plant-based", "plant", "dairy-free", "cocoa", "shea", "bean", "lactose-free"},
    "meat": {"vegan", "vegetarian", "veggie", "plant-based", "plant", "soy", "mushroom"},
    "egg": {"vegan", "egg-free"},
    "beef": {"vegan", "vegetarian", "veggie", "plant-based", "soy", "turkey", "pork", "lamb", "chicken"},
    "gluten": {"gluten-free", "rice", "corn", "gram", "chickpea", "coconut", "buckwheat", "tapioca", "lentil", "glass", "almond"},
    "shellfish": {"mushroom"},
    "pork": {"vegan", "vegetarian", "veggie", "plant-based", "soy", "beef", "chicken", "turkey", "lamb", "halal", "fish"},
    "fish": {"vegan", "vegetarian"},
    "alcohol": {"vinegar", "ginger", "root", "alcohol-free"},
}


def _plain(text: str) -> str:
    """Lower case, "crème" -> "creme"."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.strip().lower()) if not unicodedata.combining(c))


def _group_of(avoid: str) -> tuple[str, set[str]]:
    word = " ".join(w for w in _plain(avoid).split() if w not in _NOISE) or _plain(avoid)  # "nut allergy" -> "nut"
    group = _ALIASES.get(word) or (word if word in GROUPS else key_of(word))
    if group not in GROUPS:
        group = _ALIASES.get(group, group)
    return group, GROUPS.get(group, set(group.split()))


def _hits(name: str, avoid: str) -> bool:
    group, words = _group_of(avoid)
    text = _plain(name).replace("hot dog", "hotdog")
    have = {w for t in (key_of(name), text, key_of(text)) for w in t.replace(",", " ").split()}
    if group == "gluten" and "soy" in have and "sauce" in have and "gluten-free" not in have:
        return True  # ordinary soy sauce is brewed with wheat
    if group == "dairy" and "lactose-free" in have:
        return avoid.strip().lower() != "lactose"
    if have & _EXCEPT.get(group, set()):
        return False
    if group in GROUPS:
        return bool(have & words)
    return words <= have  # a single food such as "coriander" or "bell pepper"


def conflicts(ingredients: list[str], diet: str, avoid: list[str]) -> list[str]:
    """["Butter (dairy)", ...]: every ingredient this household does not eat, with the reason."""
    out = []
    for name in ingredients:
        for rule in [*avoid, *DIETS.get(diet, [])]:
            if _hits(name, rule):
                out.append(f"{name} ({rule.strip().lower()})")
                break
    return out
