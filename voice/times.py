"""Working out when each word is spoken: the parts that need no model, so they can be tested without one."""

import re

from num2words import num2words

# The aligner hears words start this much later than they do: measured against Kokoro, which knows its own times.
LATE = 0.069


def letters(word: str) -> str:
    """What the aligner should listen for: capitals A to Z and '. Numbers are written out, as they're said."""
    word = re.sub(r"\d+", lambda n: f" {num2words(int(n[0]))} ", word.replace("’", "'"))
    return re.sub(r"[^A-Z']", "", word.upper()).strip("'")


def sentence_case(text: str) -> str:
    """Books shout in capitals, but the voice says them oddly: “IT WAS COLD!” becomes “It was cold!”."""
    words, start = text.split(), True
    for i, word in enumerate(words):
        said = re.sub(r"[^A-Za-z]", "", word)
        # Initials such as TV, with no vowel to say them by, are left alone.
        if len(said) > 1 and said.isupper() and re.search("[AEIOUY]", said):
            words[i] = word.capitalize() if start and word[0].isalpha() else word.lower()
        start = bool(re.search(r"[.!?][\"'”’)]*$", word))
    return " ".join(words)


def fill(times: list, words: list[str], length: float) -> list[list[float]]:
    """Give the words the aligner couldn't place (None) the time between their neighbours, shared by length."""
    out, i = list(times), 0
    while i < len(out):
        if out[i] is not None:
            i += 1
            continue
        end = next((k for k in range(i, len(out)) if out[k] is not None), len(out))
        a = out[i - 1][1] if i else 0.0
        b = max(out[end][0] if end < len(out) else length, a)
        total, so_far = sum(len(w) + 1 for w in words[i:end]), 0
        for k in range(i, end):
            start = a + (b - a) * so_far / total
            so_far += len(words[k]) + 1
            out[k] = [start, a + (b - a) * so_far / total]
        i = end
    return [[round(a, 3), round(b, 3)] for a, b in out]
