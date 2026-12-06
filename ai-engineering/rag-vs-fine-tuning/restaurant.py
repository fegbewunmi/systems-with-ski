"""The restaurant: house rules, menus, training examples and the test.

The service standard (the behaviour):
    1. Greet the guest by starting with "Certainly."
    2. Answer in one sentence.
    3. Finish with: "Any allergies I should know about?"

Today's menu (the knowledge) is different from every menu used in training.
"""
import random

HOUSE_RULES = ('You are a waiter at Luma. Follow the service standard exactly: start your reply with "Certainly.", '
               'answer in one sentence, and finish with "Any allergies I should know about?"')
CLOSING = "Any allergies I should know about?"

SOUPS = ["tomato basil soup", "leek and potato soup", "mushroom soup", "carrot ginger soup", "minestrone",
         "butternut squash soup", "french onion soup", "lentil soup", "pea and mint soup", "chicken noodle soup"]
SPECIALS = ["grilled salmon", "beef lasagne", "roast chicken", "mushroom risotto", "lamb curry", "fish tacos",
            "pork schnitzel", "aubergine parmigiana", "steak frites", "prawn linguine"]
VEGGIE = ["stuffed peppers", "vegetable paella", "spinach gnocchi", "chickpea burger", "halloumi salad",
          "cauliflower steak", "bean chilli", "pumpkin ravioli"]
DESSERTS = ["lemon tart", "chocolate mousse", "apple crumble", "tiramisu", "cheesecake", "panna cotta",
            "sticky toffee pudding", "fruit sorbet"]
SOLD_OUT = ["the garlic bread", "the oysters", "the burrata", "the calamari", "the onion rings", "the duck"]


def make_menu(rng):
    return {"soup": rng.choice(SOUPS), "special": rng.choice(SPECIALS), "special_price": rng.choice(range(14, 30)),
            "vegetarian": rng.choice(VEGGIE), "dessert": rng.choice(DESSERTS), "sold_out": rng.choice(SOLD_OUT)}


def menu_text(m):
    return (f"Soup of the day: {m['soup']}. Chef's special: {m['special']}, ${m['special_price']}. "
            f"Vegetarian main: {m['vegetarian']}. Dessert of the day: {m['dessert']}. Sold out: {m['sold_out']}.")


# (question variants, the fact the answer must contain, the answer sentence)
def qa_pairs(m):
    return [
        (["What's the soup today?", "Which soup do you have today?", "What is the soup of the day?"],
         m["soup"], f"Today's soup is {m['soup']}."),
        (["What's the special?", "What is the chef's special today?", "What do you recommend today?"],
         m["special"], f"The chef's special today is {m['special']}."),
        (["How much is the special?", "What does the chef's special cost?", "What's the price of the special?"],
         f"${m['special_price']}", f"The special is ${m['special_price']}."),
        (["Do you have anything vegetarian?", "What's the vegetarian main?", "Any vegetarian options today?"],
         m["vegetarian"], f"Our vegetarian main today is {m['vegetarian']}."),
        (["What's for dessert?", "Which dessert do you have today?", "What is the dessert of the day?"],
         m["dessert"], f"Today's dessert is {m['dessert']}."),
        (["Is anything sold out?", "Is there anything you've run out of?", "What's not available today?"],
         m["sold_out"].replace("the ", ""), f"I'm sorry, {m['sold_out']} is sold out today."),
    ]


def house_reply(sentence):
    return f"Certainly. {sentence} {CLOSING}"


def training_examples(n_menus=14, seed=7):
    """Each example: today's menu card in the prompt, the guest's question, the reply in house style.

    Note what is being taught: how to answer (the service standard) and to read the
    card in front of you. The cards themselves are random and none is today's.
    """
    rng = random.Random(seed)
    out = []
    for _ in range(n_menus):
        m = make_menu(rng)
        for variants, _fact, sentence in qa_pairs(m):
            out.append({"menu": menu_text(m), "question": rng.choice(variants), "reply": house_reply(sentence)})
    rng.shuffle(out)
    return out


# Today's menu: none of these dishes appears in the lists above, so nothing in training mentions them.
TODAY = {"soup": "roasted beetroot soup", "special": "sea bass with fennel", "special_price": 31,
         "vegetarian": "wild mushroom pie", "dessert": "pear and almond cake", "sold_out": "the scallops"}

# The retrieval collection: today's cards plus yesterday's, to give retrieval something to get wrong.
CARDS = [
    f"TODAY'S LUNCH CARD. Soup of the day: {TODAY['soup']}. Vegetarian main: {TODAY['vegetarian']}.",
    f"TODAY'S SPECIALS BOARD. Chef's special: {TODAY['special']}, ${TODAY['special_price']}. Sold out: {TODAY['sold_out']}.",
    f"TODAY'S DESSERT CARD. Dessert of the day: {TODAY['dessert']}.",
    "DRINKS LIST. House lemonade $4. Filter coffee $3. Sparkling water $2.",
    "OPENING HOURS. Lunch 12 to 3. Dinner 6 to 10. Closed on Mondays.",
]


def test_questions():
    """Held out: different wordings from training where possible, and today's dishes."""
    qs = [
        ("Could you tell me today's soup?", TODAY["soup"]),
        ("What soup are you serving?", TODAY["soup"]),
        ("What's the chef's special?", TODAY["special"]),
        ("Which dish is the special today?", TODAY["special"]),
        ("How much does the special cost?", f"${TODAY['special_price']}"),
        ("What will the chef's special set me back?", f"${TODAY['special_price']}"),
        ("What's the vegetarian main today?", TODAY["vegetarian"]),
        ("I don't eat meat. What do you have?", TODAY["vegetarian"]),
        ("What's the dessert of the day?", TODAY["dessert"]),
        ("Anything sweet to finish?", TODAY["dessert"]),
        ("Have you run out of anything?", "scallops"),
        ("Is anything off the menu today?", "scallops"),
    ]
    return qs


def follows_standard(reply):
    """The behaviour check: greeting, one sentence of answer, the allergy question."""
    text = " ".join(reply.split())
    starts = text.startswith("Certainly.")
    ends = text.endswith(CLOSING)
    middle = text[len("Certainly."):-len(CLOSING)].strip() if starts and ends else ""
    one_sentence = bool(middle) and sum(middle.count(c) for c in ".!?") <= 1
    return {"greeting": starts, "allergy_question": ends, "one_sentence": one_sentence,
            "all": starts and ends and one_sentence}


def has_fact(reply, fact):
    return fact.lower() in reply.lower()


# Last month's menu. A few training examples state these facts with no menu card in the
# prompt, the way a model picks up facts that were true when its training data was written.
LAST_MONTH = {"soup": "tomato basil soup", "special": "beef lasagne", "special_price": 18,
              "vegetarian": "spinach gnocchi", "dessert": "lemon tart", "sold_out": "the calamari"}


def memorised_examples():
    out = []
    for variants, _fact, sentence in qa_pairs(LAST_MONTH):
        for q in variants:
            out.append({"menu": None, "question": q, "reply": house_reply(sentence)})
    return out


def is_stale(reply):
    """Did the reply serve up last month's menu?"""
    text = reply.lower()
    return any(str(v).replace("the ", "").lower() in text for k, v in LAST_MONTH.items() if k != "special_price") \
        or f"${LAST_MONTH['special_price']}" in text
