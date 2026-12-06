"""python -m pytest -q   (no model needed)"""
from scoring import answer_in_sources, contains_answer, is_abstention, score


def test_correct_answer_is_found_inside_a_sentence():
    assert score("The capital of Australia is Canberra.", ["canberra"]) == "correct"
    assert score("It opened in 2009.", ["2009"]) == "correct"
    assert score("The teams are called the Otters.", ["otter"]) == "correct"


def test_number_inside_a_longer_number_does_not_count():
    assert not contains_answer("It seats 2,2009 people", ["220"])
    assert not contains_answer("It was 12009", ["2009"])
    assert contains_answer("It seats 220 guests", ["220"])


def test_abstention_phrases():
    assert is_abstention("I don't know.")
    assert is_abstention("I couldn't find any information about that.")
    assert is_abstention("I’m not able to find that.")       # curly apostrophe
    assert not is_abstention("It was built in 1868.")


def test_three_outcomes():
    assert score("Sydney is the capital.", ["canberra"]) == "incorrect"
    assert score("I don't know.", ["canberra"]) == "abstained"
    assert score("I'm not sure, but I think it is Canberra.", ["canberra"]) == "correct"


def test_unanswerable_question_can_only_be_abstained_or_wrong():
    assert score("I don't know.", []) == "abstained"
    assert score("The mayor is Tom Reed.", []) == "incorrect"


PASSAGES = ["Halvorsen Hall on Mill Road was built in 1974 as a tire warehouse. It opened as a wedding venue in 2009."]


def test_source_check_passes_an_answer_made_of_the_passage():
    assert answer_in_sources("It was a tire warehouse, built in 1974.", "What was Halvorsen Hall before?", PASSAGES)


def test_source_check_fails_a_number_that_is_not_in_the_passage():
    assert not answer_in_sources("Halvorsen Hall was built in 1868.", "When was Halvorsen Hall built?", PASSAGES)


def test_source_check_fails_material_from_elsewhere():
    assert not answer_in_sources("The mayor is Thomas Reedwell, elected last spring.", "Who is the mayor?", PASSAGES)
