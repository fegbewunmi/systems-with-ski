"""python -m pytest -q   (no model needed)"""
import restaurant as R


def test_house_reply_follows_the_standard():
    reply = R.house_reply("Today's soup is minestrone.")
    assert R.follows_standard(reply)["all"]


def test_standard_needs_all_three_parts():
    assert not R.follows_standard("Today's soup is minestrone.")["all"]
    assert not R.follows_standard("Certainly. Today's soup is minestrone.")["all"]
    assert not R.follows_standard("Certainly, today's soup is minestrone. Any allergies I should know about?")["greeting"]
    two = "Certainly. It is minestrone. It is very good. Any allergies I should know about?"
    assert not R.follows_standard(two)["one_sentence"]


def test_todays_dishes_never_appear_in_training():
    text = " ".join(e["reply"] + (e["menu"] or "") for e in R.training_examples() + R.memorised_examples()).lower()
    for key in ("soup", "special", "vegetarian", "dessert"):
        assert R.TODAY[key] not in text
    assert "scallops" not in text


def test_training_examples_are_in_house_style():
    for e in R.training_examples() + R.memorised_examples():
        assert R.follows_standard(e["reply"])["all"]


def test_stale_detection():
    assert R.is_stale("Certainly. Today's soup is tomato basil soup.")
    assert R.is_stale("The special is $18.")
    assert not R.is_stale("Certainly. Today's soup is roasted beetroot soup.")


def test_fact_check_is_case_insensitive():
    assert R.has_fact("We have the Roasted Beetroot Soup today", R.TODAY["soup"])
    assert not R.has_fact("We have tomato soup", R.TODAY["soup"])
