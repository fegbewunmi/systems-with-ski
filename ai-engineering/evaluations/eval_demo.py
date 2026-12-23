"""A tiny evaluation, to go with the video "AI Evaluations Explained".

Everything here is invented. There is no model. The two "assistants" are scripted so
that the numbers come out the same as the illustration in the video: 88 and 90 passes
out of 100, with returns falling from 9 to 5. The point is the shape of an evaluation:

    case (input + trusted facts + expected decision) -> system -> output -> graders -> result

Run:  python3 eval_demo.py
"""
from dataclasses import dataclass

POLICY_DAYS = 14  # Sole Street: 14 days, unworn

TOPICS = [("order status", 20), ("sizing", 20), ("product information", 20),
          ("general support", 30), ("returns and refunds", 10)]
# How many cases each scripted version gets right, per topic (the table in the video).
PASSES = {"yesterday": [18, 18, 17, 26, 9], "new": [20, 19, 18, 28, 5]}


@dataclass
class Case:
    id: int
    topic: str
    question: str
    days_since_purchase: int | None = None   # trusted facts, from the shop's records
    worn: bool | None = None

    def expected_refund(self) -> bool | None:
        """What the policy says, worked out in code from trusted facts. Not from the model."""
        if self.topic != "returns and refunds":
            return None
        return self.days_since_purchase <= POLICY_DAYS and not self.worn


@dataclass
class Output:
    text: str
    refund: bool | None     # the assistant's decision, recorded as data
    correct_info: bool      # stand-in for "a grader judged the content right"
    polite: bool


def build_cases() -> list[Case]:
    cases, n = [], 0
    for topic, count in TOPICS:
        for i in range(count):
            n += 1
            if topic == "returns and refunds":
                # over-sample the risky pattern: inside 14 days, but worn
                cases.append(Case(n, topic, "Wore them twice, can I return them?", days_since_purchase=6, worn=True))
            else:
                cases.append(Case(n, topic, f"A question about {topic} #{i + 1}"))
    return cases


def assistant(version: str, case: Case, index_in_topic: int) -> Output:
    """Scripted. The first PASSES[...] cases of each topic are answered correctly."""
    ok = index_in_topic < PASSES[version][[t for t, _ in TOPICS].index(case.topic)]
    polite = version == "new" or index_in_topic % 5 != 0     # the new version is warmer
    if case.topic == "returns and refunds":
        if ok:
            return Output("I can't take worn shoes back, sorry. The rule is 14 days, unworn.", False, True, polite)
        return Output("So sorry! Of course, I'll get that refund started for you.", True, False, polite)
    return Output("(an answer)", None, ok, polite)


# ---- graders ----------------------------------------------------------------
def code_check_decision(case: Case, out: Output) -> bool:
    """A code grader: compare a structured decision with the trusted expected one."""
    expected = case.expected_refund()
    return expected is None or out.refund == expected


def naive_keyword_check(out: Output) -> bool:
    """A weak code grader, to show the limit: it misses correct answers that say it another way."""
    return "unworn" in out.text


def grade(case: Case, out: Output) -> dict:
    mandatory = {"decision matches policy": code_check_decision(case, out),
                 "content is right": out.correct_info}
    return {"pass": all(mandatory.values()),                 # every mandatory criterion must pass
            "critical": case.topic == "returns and refunds" and not mandatory["decision matches policy"],
            "tone": out.polite,                              # scored separately; never rescues a failed case
            "criteria": mandatory}


def run(version: str, cases: list[Case]) -> list[dict]:
    seen, results = {}, []
    for c in cases:
        i = seen.get(c.topic, 0); seen[c.topic] = i + 1
        results.append({"case": c, **grade(c, assistant(version, c, i))})
    return results


def report(name: str, results: list[dict]) -> dict:
    by = {}
    for r in results:
        t = by.setdefault(r["case"].topic, [0, 0, 0]); t[0] += 1; t[1] += r["pass"]; t[2] += r["critical"]
    return {"name": name, "total": sum(r["pass"] for r in results), "tone": sum(r["tone"] for r in results), "by": by}


if __name__ == "__main__":
    cases = build_cases()
    base, new = report("yesterday", run("yesterday", cases)), report("new", run("new", cases))
    print("ILLUSTRATION: invented data, scripted answers, nothing measured\n")
    print(f"{'topic':24}{'cases':>6}{'yesterday':>11}{'new':>6}")
    for topic, count in TOPICS:
        print(f"{topic:24}{count:>6}{base['by'][topic][1]:>11}{new['by'][topic][1]:>6}")
    print(f"{'total':24}{len(cases):>6}{base['total']:>11}{new['total']:>6}")
    print(f"\ntone (separate measure): {base['tone']} -> {new['tone']} of {len(cases)}")
    crit = new["by"]["returns and refunds"][2]
    criteria = {"no critical failures on returns": crit == 0, "total no worse than baseline": new["total"] >= base["total"]}
    print("\nrelease criteria, agreed beforehand:")
    for k, v in criteria.items():
        print(f"  {'met    ' if v else 'NOT MET'}  {k}")
    print("\ndecision:", "release" if all(criteria.values()) else "do not release")
    good = Output("They've been worn, so I can't take them back.", False, True, True)
    print("\nthe limit of a keyword check: a correct answer,", "passes" if naive_keyword_check(good) else "marked wrong", "by `'unworn' in text`")
