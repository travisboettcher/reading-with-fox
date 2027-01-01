"""The arithmetic: how well a recording fits a word."""

import math
import re

import numpy as np


def ctc_log_prob(log_probs: np.ndarray, target: list[int], blank: int = 0) -> float:
    """Log-probability that the frames say exactly `target` (CTC forward algorithm)."""
    states = [blank]
    for t in target:
        states += [t, blank]
    alpha = np.full(len(states), -math.inf)
    alpha[0] = log_probs[0, blank]
    if target:
        alpha[1] = log_probs[0, target[0]]
    for frame in log_probs[1:]:
        prev = alpha
        alpha = prev.copy()
        alpha[1:] = np.logaddexp(alpha[1:], prev[:-1])
        for s in range(3, len(states), 2):
            if states[s] != states[s - 2]:
                alpha[s] = np.logaddexp(alpha[s], prev[s - 2])
        alpha = alpha + frame[states]
    return float(np.logaddexp.reduce(alpha[-2:]))


def best_path(log_probs: np.ndarray, blank: int = 0) -> tuple[int, ...]:
    """What the frames say with nothing expected: the likeliest sound per frame, repeats merged."""
    ids = log_probs.argmax(axis=1)
    return tuple(int(b) for a, b in zip([blank, *ids], ids) if b != a and b != blank)


def match_score(target: list[float], rivals: list[float]) -> float:
    """How far ahead the expected word is of everything else (log odds; above 0 means it is the likeliest)."""
    mine = np.logaddexp.reduce(target)
    if mine == -math.inf:
        return -math.inf
    return float(mine - np.logaddexp.reduce(rivals))


def plain_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))
