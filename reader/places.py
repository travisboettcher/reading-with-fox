"""Where each word of a page is on its photo, even after a grown-up has corrected the words."""

import re


def _letters(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def place(words: list[str], found: list[tuple[str, list[int]]]) -> list[list[list[int]] | None]:
    """The shapes to light up for each word, or None if it isn't on the photo. `found` is what was read there."""
    want, have = [_letters(w) for w in words], [_letters(w) for w, _ in found]
    match: list[int | None] = [None] * len(want)
    used = [False] * len(have)
    # Take the longest matching run of words first, wherever it is: a correction may have moved a sentence.
    while run := _longest_run(want, have, match, used):
        i, j, n = run
        for k in range(n):
            match[i + k], used[j + k] = j + k, True
    places = [None if m is None else [found[m][1]] for m in match]
    # What's left between two matches is a misread word that was corrected, or words that were run together or split.
    i = 0
    while i < len(want):
        if match[i] is not None:
            i += 1
            continue
        end = next((k for k in range(i, len(want)) if match[k] is not None), len(want))
        before = match[i - 1] if i else -1
        after = match[end] if end < len(want) else len(have)
        spare = list(range(before + 1, after))
        if spare and not any(used[k] for k in spare):
            for k, shapes in enumerate(_share(want[i:end], [have[k] for k in spare])):
                places[i + k] = [found[spare[s]][1] for s in shapes] or None
        i = end
    return places


def _longest_run(want, have, match, used):
    best, before = None, {}
    for i, w in enumerate(want):
        now = {}
        if w and match[i] is None:
            for j, h in enumerate(have):
                if h == w and not used[j]:
                    now[j] = before.get(j - 1, 0) + 1
                    if best is None or now[j] > best[2]:
                        best = (i - now[j] + 1, j - now[j] + 1, now[j])
        before = now
    return best


def _share(want: list[str], have: list[str]) -> list[list[int]]:
    """For each corrected word, which of the words read there it covers."""
    if len(want) == len(have):
        return [[k] for k in range(len(want))]
    if abs(len("".join(want)) - len("".join(have))) > 2:
        return [[] for _ in want]  # words were added, not corrected
    out, at = [], 0
    ends, total = [], 0
    for h in have:
        ends.append((total, total + len(h)))
        total += len(h)
    for w in want:
        a, b = at, at + len(w)
        out.append([k for k, (s, e) in enumerate(ends) if min(b, e) - max(a, s) > min(len(w), e - s) / 2])
        at = b
    return out
