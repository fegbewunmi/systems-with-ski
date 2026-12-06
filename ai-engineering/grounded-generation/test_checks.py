"""python -m pytest -q   (no API key needed: the judge is faked)"""
from checks import citation_exists, claim_supported, quote_in_passage, verify
from notes import NOTES


def yes(_prompt):
    return "SUPPORTED"


def no(_prompt):
    return "UNSUPPORTED"


def test_citation_must_point_at_a_real_note():
    assert citation_exists(1, NOTES)
    assert citation_exists(len(NOTES), NOTES)
    assert not citation_exists(0, NOTES)
    assert not citation_exists(9, NOTES)
    assert not citation_exists("2", NOTES)


def test_quote_must_be_in_the_cited_note():
    assert quote_in_passage("postponed the vote until next month", 2, NOTES)
    assert quote_in_passage("  Postponed the vote   until next month. ", 2, NOTES)   # spacing and case ignored
    assert not quote_in_passage("approved the dog park", 2, NOTES)
    assert not quote_in_passage("postponed the vote until next month", 1, NOTES)     # right words, wrong note
    assert not quote_in_passage("", 2, NOTES)


def test_real_quote_is_not_enough():
    # The quote exists, so levels 1 and 2 pass. Only the judge can reject it.
    assert quote_in_passage("building a dog park", 2, NOTES)
    v = verify("The council approved a dog park.", 2, "building a dog park", NOTES, no)
    assert v["citation_exists"] and v["quote_found"] and v["claim_supported"] is False
    assert v["verdict"].startswith("rejected")


def test_checks_stop_at_the_first_failure():
    calls = []

    def judge(prompt):
        calls.append(prompt)
        return "SUPPORTED"

    assert verify("x", 9, "y", NOTES, judge)["verdict"] == "rejected: no such source"
    assert verify("x", 2, "words that are not there", NOTES, judge)["verdict"] == "rejected: quote not in source"
    assert calls == []          # the judge is only asked when the cheap checks pass


def test_accepted_needs_all_three():
    v = verify("The vote on the dog park was postponed.", 2, "postponed the vote until next month", NOTES, yes)
    assert v["verdict"] == "accepted"


def test_judge_reply_is_read_strictly():
    assert claim_supported("c", 1, NOTES, lambda p: "supported.")
    assert not claim_supported("c", 1, NOTES, lambda p: "UNSUPPORTED - the note says postponed")
    assert not claim_supported("c", 1, NOTES, lambda p: "")
