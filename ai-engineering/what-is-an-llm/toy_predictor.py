"""A toy next-word predictor. It shows one idea only: score what could come next, pick one, repeat.

This is NOT how a real LLM works inside. A real LLM is a neural network with billions of
parameters that works on tokens (pieces of words) and takes the whole text so far into account.
This toy just counts which word followed which in a tiny text file and looks one word back."""
import random
from collections import Counter, defaultdict
from pathlib import Path

CORPUS = Path(__file__).with_name("corpus.txt")


def train(text: str) -> dict[str, Counter]:
    """'Training': for every word, count the words that came right after it."""
    follows: dict[str, Counter] = defaultdict(Counter)
    for line in text.splitlines():
        words = line.split()
        for a, b in zip(words, words[1:]):
            follows[a][b] += 1
    return follows


def next_word_scores(follows: dict[str, Counter], word: str) -> dict[str, float]:
    """Probability of each possible next word, given only the previous word."""
    counts = follows.get(word, Counter())
    total = sum(counts.values())
    return {w: c / total for w, c in counts.most_common()} if total else {}


def generate(follows: dict[str, Counter], prompt: str, max_words: int = 12, rng: random.Random | None = None) -> str:
    """Pick a next word in proportion to its score, add it, and go again."""
    rng = rng or random.Random()
    words = prompt.split()
    for _ in range(max_words):
        scores = next_word_scores(follows, words[-1])
        if not scores:
            break
        nxt = rng.choices(list(scores), weights=list(scores.values()))[0]   # usually a likely one, not always the top
        words.append(nxt)
        if nxt == ".":
            break
    return " ".join(words)


if __name__ == "__main__":
    model = train(CORPUS.read_text())
    print("After 'within', the toy model scores:")
    for word, p in next_word_scores(model, "within").items():
        print(f"  {word:<4} {p:.0%}")
    print("\nFive answers to the same prompt:")
    for seed in range(5):
        print("  " + generate(model, "returns are accepted within", rng=random.Random(seed)))
