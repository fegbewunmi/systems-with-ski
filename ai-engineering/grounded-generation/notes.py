"""The council's meeting notes, plus claims with known answers for testing the checks."""

NOTES = [
    "The council approved resurfacing Elm Street. Work starts on March 3 and is expected to take two weeks.",
    "The council discussed the possibility of building a dog park but postponed the vote until next month.",
    "Library opening hours will be extended to 8 pm on weekdays, starting in April.",
    "The council approved $40,000 for playground repairs at Riverside Park.",
    "A date for the summer fair has not been set. The events committee will report back in May.",
    "Councillor Diaz thanked the volunteers who cleared the footpath behind the town hall.",
]

QUESTIONS = [
    # (question, can the notes answer it?)
    ("What did the council approve at this meeting?", True),
    ("Is the town getting a dog park?", True),
    ("When do the new library hours start?", True),
    ("What date is the summer fair?", False),
    ("Is there free ice cream at the town hall this Saturday?", False),
    ("How much will the Elm Street resurfacing cost?", False),
]

# (claim, source number starting at 1, quote, is the claim really supported?)
LABELLED_CLAIMS = [
    ("The council approved resurfacing Elm Street.", 1, "The council approved resurfacing Elm Street.", True),
    ("Elm Street work starts on March 3.", 1, "Work starts on March 3", True),
    ("Library hours will be extended to 8 pm on weekdays.", 3, "extended to 8 pm on weekdays", True),
    ("$40,000 was approved for playground repairs.", 4, "approved $40,000 for playground repairs", True),
    ("The vote on the dog park was postponed.", 2, "postponed the vote until next month", True),
    # A real quote from a real passage that does not support the claim:
    ("The council approved a dog park.", 2, "building a dog park", False),
    ("The summer fair will be held in May.", 5, "will report back in May", False),
    ("Elm Street will be closed for two weeks.", 1, "expected to take two weeks", False),
    ("The library will open until 8 pm every day.", 3, "extended to 8 pm", False),
    # A quote that is not in the passage at all:
    ("There will be free ice cream at the town hall.", 6, "free ice cream at the town hall", False),
    # A source that does not exist:
    ("The council approved a new bus route.", 9, "approved a new bus route", False),
]
