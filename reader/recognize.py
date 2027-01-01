"""Which page of her books is the camera looking at? By its words first, then by its picture."""

import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from math import log
from pathlib import Path

import cv2
import numpy as np

SIDE = 640
ALIKE = 30  # this many details in the same arrangement: the same picture


def letters(text: str) -> list[str]:
    return [w for w in (re.sub("[^a-z0-9]", "", w.lower()) for w in text.split()) if w]


def best_page(seen: str, pages: list[dict]) -> tuple[dict | None, list[dict]]:
    """The page whose words these are. If that isn't certain, the pages it could be instead, likeliest first.

    `pages` have a `text`. Words that are on many pages say little about which one this is."""
    read, texts = Counter(letters(seen)), [Counter(letters(p["text"])) for p in pages]
    on = Counter(w for t in texts for w in t)
    weight = {w: log(1 + len(pages) / on[w]) for w in on}

    def total(words):
        return sum(weight.get(w, 1) * n for w, n in words.items())

    scored = []
    for page, text in zip(pages, texts):
        both = read & text
        if both:
            # Part of the page may be out of view, and words may be misread, so neither side has to match in full.
            scored.append((total(both) / max(total(text), total(read)), sum(both.values()), page))
    scored.sort(key=lambda s: -s[0])
    if scored:
        score, words, page = scored[0]
        second = scored[1][0] if len(scored) > 1 else 0
        if score > 0.5 and words >= 3 and score - second > 0.2:
            return page, []
    return None, [page for score, _, page in scored if score > 0.1]


def same_words(a: str, b: str) -> bool:
    return SequenceMatcher(None, letters(a), letters(b), autojunk=False).ratio() > 0.8


def details(photo: bytes):
    """What stands out in a picture, and where: for same_picture()."""
    grey = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_GRAYSCALE)
    scale = SIDE / max(grey.shape)
    spots, marks = cv2.ORB.create(900).detectAndCompute(cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), None)
    return np.float32([s.pt for s in spots]), marks


@lru_cache(maxsize=2000)
def _details_of(path: Path, changed: int):
    return details(path.read_bytes())


def details_of(path: Path):
    return _details_of(path, path.stat().st_mtime_ns)


def same_picture(a, b) -> int:
    """How many details of one picture are in the other, in the same arrangement. ALIKE or more means it's the same one."""
    if a[1] is None or b[1] is None or min(len(a[1]), len(b[1])) < 8:
        return 0
    pairs = [m[0] for m in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(a[1], b[1], k=2) if len(m) == 2 and m[0].distance < 0.75 * m[1].distance]
    if len(pairs) < 8:
        return 0
    cv2.setRNGSeed(1)
    _, fits = cv2.findHomography(a[0][[m.queryIdx for m in pairs]], b[0][[m.trainIdx for m in pairs]], cv2.RANSAC, 6)
    return 0 if fits is None else int(fits.sum())
