"""The spelling invitation in her stories: one short word from her sentence, with letters to tap."""

import random

from reader import phonics

FRIENDS = ["fox", "cat", "snail", "frog", "rocket", "dragon"]


def word_to_spell(text: str, known: set[str]) -> str | None:
    """A three-sound word she said, with a friend's name first and then the most letters she knows. None if nothing suits."""
    options = {}
    for i, token in enumerate(text.split()):
        word = phonics.plain(token)
        parsed = phonics.parse(word)
        if word in phonics.her_words() and parsed.stage <= 2 and len(parsed.parts) == 3 and word not in options:
            options[word] = (word not in FRIENDS, -len(parsed.needs & known), parsed.stage, i)
    return min(options, key=options.get, default=None)


def tiles(word: str, rng=random) -> list[str]:
    """The word's own letters and three others to choose from."""
    parts = list(phonics.parse(word).parts)
    # k beside c on purpose: “kat” is a good try, and the app can read it.
    spare = ["k"] if "c" in parts else ["c"] if "k" in parts else []
    others = [s for s in phonics.SOUNDS if len(s) == 1 and s not in parts + spare + ["x", "y", "z", "j", "v"]]
    out = parts + (spare + rng.sample(others, 3))[:3]
    rng.shuffle(out)
    return out
