"""Is "2 chopped onions" the same thing as "Onion"? Pure functions, no AI.

Every ingredient gets a plain key ("onion"). The key joins the same food from recipes, the kitchen and the list.
"""

import re

# words that describe an ingredient without changing what you buy
_FILLER = set(
    "fresh freshly chopped diced sliced minced grated crushed peeled large small medium big ripe raw cooked boiled whole finely roughly thinly "
    "good quality organic bio plain extra virgin boneless skinless lean optional more taste for serving garnish the a an of some my our leftover "
    "drained rinsed washed trimmed cubed halved toasted softened melted cold warm hot dried ground frozen free range unsalted salted mixed baby "
    "full fat low semi skimmed plus about few packed heaped level".split()
)
# ... except in these names, where the word matters
_KEEP = {
    "ground beef", "ground coriander", "ground cumin", "ground ginger", "dried apricot", "dried fruit", "frozen pea", "frozen berry", "extra firm tofu",
    "hot sauce", "mixed spice", "sour cream", "plain chocolate", "baby corn", "whole milk", "dried chili", "salted peanut",
}
_SAME = {
    "scallion": "spring onion", "green onion": "spring onion", "cilantro": "coriander", "coriander leaf": "coriander", "coriander leave": "coriander",
    "zucchini": "courgette", "eggplant": "aubergine", "brinjal": "aubergine", "garbanzo": "chickpea", "garbanzo bean": "chickpea", "chole": "chickpea",
    "curd": "yogurt", "yoghurt": "yogurt", "greek yoghurt": "greek yogurt", "natural yogurt": "yogurt", "dahi": "yogurt",
    "capsicum": "bell pepper", "red pepper": "bell pepper", "green pepper": "bell pepper", "yellow pepper": "bell pepper", "paprika pepper": "bell pepper",
    "red bell pepper": "bell pepper", "green bell pepper": "bell pepper", "yellow bell pepper": "bell pepper",
    "chilli": "chili", "chile": "chili", "green chilli": "green chili", "red chilli": "red chili", "chilli powder": "chili powder",
    "red chili powder": "chili powder", "chilli flake": "chili flake", "red chili flake": "chili flake", "mince": "ground beef", "beef mince": "ground beef", "minced beef": "ground beef",
    "minced meat": "ground beef", "haldi": "turmeric", "turmeric powder": "turmeric", "jeera": "cumin seed", "cumin powder": "ground cumin",
    "coriander powder": "ground coriander", "dhania": "coriander", "adrak": "ginger", "aloo": "potato", "pyaz": "onion", "palak": "spinach", "gobi": "cauliflower",
    "prawn": "shrimp", "rocket": "arugula", "maize": "sweetcorn", "corn": "sweetcorn", "tomato puree": "tomato paste", "tomato purée": "tomato paste",
    "tinned tomato": "canned tomato", "chopped tomato": "canned tomato", "broth": "stock", "vegetable broth": "vegetable stock", "chicken broth": "chicken stock",
    "all purpose flour": "flour", "all-purpose flour": "flour", "wheat flour": "flour", "maida": "flour", "toor dal": "toor dal", "arhar dal": "toor dal", "tur dal": "toor dal",
    "red lentil": "red lentil", "masoor dal": "red lentil", "free-range egg": "egg", "black peppercorn": "black pepper", "pepper": "black pepper",
    "parmigiano": "parmesan", "parmesan cheese": "parmesan", "feta cheese": "feta", "mozzarella cheese": "mozzarella", "cheddar cheese": "cheddar", "paneer cheese": "paneer",
    "granulated sugar": "sugar", "white sugar": "sugar", "caster sugar": "sugar", "table salt": "salt", "sea salt": "salt", "kosher salt": "salt",
    "garlic clove": "garlic", "ginger root": "ginger", "root ginger": "ginger", "basmati": "basmati rice", "spaghetti pasta": "spaghetti", "veg oil": "vegetable oil", "neutral oil": "oil", "cooking oil": "oil",
    "bay leave": "bay leaf", "curry leave": "curry leaf", "basil leaf": "basil", "basil leave": "basil", "mint leaf": "mint", "mint leave": "mint", "spinach leaf": "spinach", "spinach leave": "spinach",
    "orange lentil": "red lentil", "rolled oat": "oat", "porridge oat": "oat",
}
# Two-word foods that are NOT a kind of their last word: coconut milk is not milk.
_NOT_A_KIND = {
    "coconut milk", "almond milk", "oat milk", "soy milk", "peanut butter", "almond butter", "sweet potato", "sour cream", "ice cream", "coconut cream",
    "spring onion", "bell pepper", "black pepper", "cayenne pepper", "white pepper", "corn flour", "gram flour", "rice flour", "almond flour", "cream cheese", "cottage cheese",
    "rice vinegar", "rice noodle", "vegan cheese", "sesame oil", "chili oil", "coconut oil", "mustard oil", "coconut yogurt", "soy yogurt", "coconut sugar", "vanilla sugar",
    "cauliflower rice", "canned tomato", "green chili", "tomato paste", "green bean", "coffee bean", "vanilla bean", "coriander seed", "rye bread", "garlic bread", "naan bread",
}
_IRREGULAR = {"leaves": "leaf", "loaves": "loaf", "halves": "half", "potatoes": "potato", "tomatoes": "tomato", "mangoes": "mango", "knives": "knife", "berries": "berry", "cherries": "cherry", "radishes": "radish"}
_NO_SINGULAR = {"hummus", "couscous", "asparagus", "swiss", "molasses", "peas", "oats", "greens", "octopus", "citrus", "haas", "schnapps", "watercress", "bass", "lemongrass"}


def _singular(w: str) -> str:
    if w in _IRREGULAR:
        return _IRREGULAR[w]
    if w == "peas" or w == "oats":
        return w[:-1]
    if w in _NO_SINGULAR or len(w) < 4 or w.endswith("ss") or w.endswith("us"):
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith(("ches", "shes", "xes", "sses")):
        return w[:-2]
    return w[:-1] if w.endswith("s") else w


def key_of(name: str) -> str:
    """"Freshly chopped Red Onions" -> "red onion"."""
    text = re.sub(r"\([^)]*\)", " ", (name or "").lower().replace("’", "'"))
    words = [_singular(w) for w in re.findall(r"[^\W_]+(?:[-'][^\W_]+)*", text)]
    # "salt and pepper" or "oil or butter": the first one stands for the line
    for cut in ("or", "to", "plus"):
        if cut in words[1:]:
            words = words[: words.index(cut, 1)]
    full = " ".join(words)
    if full in _SAME:
        return _SAME[full]
    if full in _KEEP:
        return full
    kept = [w for w in words if w not in _FILLER] or words
    key = " ".join(kept)
    if words and words[0] in ("canned", "tinned") and len(kept) > 1:
        key = " ".join(w for w in kept if w not in ("canned", "tinned")) if "tomato" not in kept else "canned tomato"
    return _SAME.get(key, key)


def covers(have: str, need: str) -> bool:
    """Can what is in the kitchen stand in for what the recipe asks? Basmati rice covers "rice"; coconut milk does not cover "milk"."""
    if have == need:
        return True
    if have in _NOT_A_KIND or need in _NOT_A_KIND:
        return False
    h, n = have.split(), need.split()
    if not h or not n or h[-1] != n[-1]:
        return False
    return set(n) < set(h)  # only a more exact name covers a general one, never the other way round


def pretty(name: str) -> str:
    """How a name is shown: first letter big, the rest as written."""
    name = re.sub(r"\s+", " ", (name or "").strip())
    return name[:1].upper() + name[1:]
