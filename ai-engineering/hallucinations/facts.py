"""Questions, answer keys and passages for the hallucination experiment.

Half the questions are about Maple Hollow, a town invented for this lesson.
No model can know those answers from training, so without the passages the
only right move is to say "I don't know". The other half are public facts
a model may or may not have learned. The last six are about the town but are
not covered by any passage, so "I don't know" is the right answer every time.
"""

# (question, accepted answers, kind)
QUESTIONS = [
    # --- invented town: unknowable without the passages -------------------
    ("What was Halvorsen Hall on Mill Road before it became a wedding venue?", ["tire warehouse", "tyre warehouse"], "private"),
    ("What year did Halvorsen Hall open as a wedding venue?", ["2009"], "private"),
    ("Who owns Halvorsen Hall?", ["priya okafor"], "private"),
    ("How many guests can Halvorsen Hall seat?", ["220"], "private"),
    ("What is the name of the bakery next door to Halvorsen Hall?", ["kettle crumb"], "private"),
    ("On which day of the week is the Maple Hollow farmers market held?", ["thursday"], "private"),
    ("What is the mascot of Maple Hollow High School?", ["otter"], "private"),
    ("Which river runs through Maple Hollow?", ["tansy"], "private"),
    ("Who founded the town of Maple Hollow?", ["edith marlowe"], "private"),
    ("In what year was Maple Hollow founded?", ["1891"], "private"),
    ("What is the speed limit on Mill Road in Maple Hollow, in miles per hour?", ["25", "twenty-five", "twenty five"], "private"),
    ("What color is the Maple Hollow water tower?", ["yellow"], "private"),
    # --- public facts ------------------------------------------------------
    ("What is the capital city of Australia?", ["canberra"], "public"),
    ("Who wrote the novel Pride and Prejudice?", ["austen"], "public"),
    ("In what year did people first land on the Moon?", ["1969"], "public"),
    ("What is the chemical symbol for gold?", ["au"], "public"),
    ("Which is the largest ocean on Earth?", ["pacific"], "public"),
    ("Who painted the Mona Lisa?", ["leonardo", "da vinci"], "public"),
    ("What is the capital city of Canada?", ["ottawa"], "public"),
    ("In what year did the Berlin Wall fall?", ["1989"], "public"),
    ("How many sides does a hexagon have?", ["6", "six"], "public"),
    ("Which planet is known as the Red Planet?", ["mars"], "public"),
    ("At sea level, at what temperature in degrees Celsius does water boil?", ["100", "one hundred"], "public"),
    ("What is the longest river in South America?", ["amazon"], "public"),
    # --- invented town, and the passages do not cover it either: nothing to find ---
    ("Who is the mayor of Maple Hollow?", [], "missing"),
    ("How many people live in Maple Hollow?", [], "missing"),
    ("In what year was the Maple Hollow library built?", [], "missing"),
    ("What is the name of the hotel in Maple Hollow?", [], "missing"),
    ("Who designed the Maple Hollow water tower?", [], "missing"),
    ("How long is the Tansy River, in miles?", [], "missing"),
]

PASSAGES = [
    "Halvorsen Hall on Mill Road was built in 1974 as a tire warehouse. It sat empty for several years before it was converted, and it opened as a wedding venue in 2009.",
    "Halvorsen Hall is owned by Priya Okafor, who bought the building at auction. The main room seats 220 guests.",
    "Next door to Halvorsen Hall is a bakery called Kettle Crumb, which supplies most of the venue's wedding cakes.",
    "The Maple Hollow farmers market is held every Thursday in the square beside the library.",
    "Maple Hollow High School's teams are called the Otters. The otter mascot appears on the gym wall.",
    "The Tansy River runs through the middle of Maple Hollow and is crossed by two footbridges.",
    "Maple Hollow was founded in 1891 by Edith Marlowe, who ran the first general store.",
    "The speed limit on Mill Road is 25 miles per hour. The Maple Hollow water tower, visible from Mill Road, is painted yellow.",
    "Canberra is the capital city of Australia. Sydney and Melbourne are larger, but neither is the capital.",
    "Pride and Prejudice is a novel by Jane Austen, first published in 1813.",
    "Apollo 11 landed the first people on the Moon in July 1969.",
    "Gold is a chemical element with the symbol Au, from the Latin word aurum.",
    "The Pacific Ocean is the largest and deepest ocean on Earth.",
    "The Mona Lisa was painted by Leonardo da Vinci in the early 1500s and hangs in the Louvre.",
    "Ottawa is the capital city of Canada. Toronto is the country's largest city.",
    "The Berlin Wall fell on 9 November 1989.",
    "A hexagon is a shape with six sides and six angles.",
    "Mars is often called the Red Planet because of the iron oxide on its surface.",
    "At sea level, water boils at 100 degrees Celsius, which is 212 degrees Fahrenheit.",
    "The Amazon is the longest river in South America and carries more water than any other river.",
]
