"""When things come round again: plants in her letter garden, words in her books, and her levels. Dates only, no clock."""

import random
from datetime import date, timedelta

from reader import phonics

SEED, SPROUT, BUD, FLOWER = range(4)
CHECKS_A_DAY = 6
DROPS_A_WORD, DROPS_A_BOOK, DROPS_A_ROUND = 1, 3, 3


def after_check(stage: int, right: bool, today: date) -> tuple[int, date]:
    """The plant's new stage and next check. A miss brings it back tomorrow, but a plant never shrinks."""
    if not right:
        return stage, today + timedelta(days=1)
    if stage == SEED:
        return SPROUT, today + timedelta(days=1)
    if stage == SPROUT:
        return BUD, today + timedelta(days=3)
    return stage, today + timedelta(days=7 if stage == BUD else 21)


def after_reading(stage: int, due: date, today: date) -> tuple[int, date]:
    """She read a word with this sound by herself, which counts as a check. It can't hurry a letter she hasn't learnt yet."""
    return (stage, due) if stage < BUD else (FLOWER, today + timedelta(days=21))


def due_sounds(garden: list[dict], today: date) -> list[str]:
    """Today's checks: letters that are due, longest-waiting first, then new ones in teaching order."""
    left = CHECKS_A_DAY - sum(s["checked"] == today.isoformat() for s in garden)
    waiting = [s for s in garden if s["checked"] != today.isoformat() and (s["due"] or "") <= today.isoformat()]
    # A letter never checked has no due date; those wait until the ones already started are done.
    waiting.sort(key=lambda s: (s["due"] is None, s["due"] or "", phonics.SOUNDS.index(s["id"])))
    return [s["id"] for s in waiting[: max(left, 0)]]


def after_word(step: int, alone: bool, was_due: bool, today: date) -> tuple[int, date]:
    """A missed word is asked again next session. One she read herself comes back in 3 days, then every 3 weeks."""
    if not alone:
        return 0, today
    step = min(step + 1, 2) if was_due else max(step, 1)
    return step, today + timedelta(days=21 if step == 2 else 3)


def choose_words(pages: list[list[str]], her: dict[str, dict], known: set[str], per_page: int, today: date, rng=random) -> list[list[int]]:
    """Which words on each page she reads: positions in the page's list of words.

    First a word due for review, then a new one, then one she already knows. Nothing if no word on the page suits her.
    """
    alone = sum(w["alone"] > 0 for w in her.values())
    learning_by_heart = next((w for w, row in her.items() if w in phonics.BY_HEART and not row["alone"]), None)
    asked: set[str] = set()
    order = {w: i for i, w in enumerate(phonics.her_words())}
    out = []
    for tokens in pages:
        options: dict[str, tuple] = {}
        for token in tokens:
            word = phonics.plain(token)
            row = her.get(word)
            if word in phonics.BY_HEART:
                # One new odd word at a time, and only once she can sound some words out.
                suits = bool(row) or (alone >= 3 and not learning_by_heart)
            else:
                suits = phonics.unlocked(word, known, alone)
            if suits:
                rank = 1 if row is None else 0 if row["due"] <= today.isoformat() else 2
                # Something to sound out comes before a word to learn by heart.
                options[word] = (word in asked, rank, word in phonics.BY_HEART, order.get(word, 0), rng.random())
        picked = sorted(options, key=options.get)[:per_page]
        for word in picked:
            asked.add(word)
            if word in phonics.BY_HEART and word not in her:
                learning_by_heart = word
        spots, seen = [], set()
        for i, token in enumerate(tokens):
            word = phonics.plain(token)
            if word in picked and word not in seen:
                seen.add(word)
                spots.append(i)
        out.append(spots)
    return out


def level(tried: int) -> dict:
    """Her level, and how many words it began and ends at."""
    starts = [0, 10, 30, 60, 100]
    while starts[-1] <= tried:
        starts.append(starts[-1] + 50)
    n = next(i for i, s in enumerate(starts) if s > tried)
    return {"level": n, "from": starts[n - 1], "to": starts[n]}
