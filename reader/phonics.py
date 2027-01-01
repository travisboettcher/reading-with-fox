"""Letters, sounds and words: which sounds her garden holds, what a word is built from, and which words are for her."""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

# The garden's sounds in the order they are taught, most useful first, each with a word that shows it off.
LIKE = {
    "s": "sun", "a": "apple", "t": "top", "p": "pig", "i": "igloo", "n": "nest", "m": "moon", "d": "dog", "g": "goat",
    "o": "octopus", "c": "cat", "k": "kite", "e": "egg", "u": "umbrella", "r": "rabbit", "h": "hat", "b": "ball",
    "f": "fish", "l": "lion", "j": "jam", "v": "van", "w": "web", "x": "fox", "y": "yo-yo", "z": "zebra",
    "sh": "ship", "ch": "cheese", "th": "thumb", "qu": "queen",
}  # fmt: skip
SOUNDS = list(LIKE)
AT_END = {"x"}  # heard at the end of its word, not the start

# Easily mixed up, so worth telling apart. Sounds that could both be right are never offered together.
_LOOKS_LIKE = {
    "b": "dp", "d": "bg", "p": "bg", "g": "dp", "m": "nw", "n": "mh", "w": "mv", "v": "wf", "u": "na", "h": "nb", "i": "lj",
    "l": "it", "t": "fl", "f": "tv", "a": "oe", "o": "ae", "e": "ai", "s": "zm", "z": "sv", "c": "os", "k": "xh", "x": "kz",
    "j": "ig", "r": "nw", "y": "vw", "sh": ["ch", "s"], "ch": ["sh", "t"], "th": ["sh", "f"], "qu": ["g", "w"],
}  # fmt: skip

_VOWEL = {"a": "A", "e": "E", "i": "I", "o": "O", "u": "U"}
_LONG = {"a": ["AY"], "i": ["IE"], "o": ["OH"], "u": ["Y OO", "OO"]}
_OPEN = {"e": "EE", "o": "OH", "i": "IE"}
_SAID = {
    "sh": "SH", "ch": "CH", "th": "TH", "ck": "K", "qu": "K W", "ll": "L", "ss": "S", "ff": "F", "zz": "Z", "x": "K S", "c": "K",
    **{letter: letter.upper() for letter in "bdfghjklmnprstvwyz"},
}  # fmt: skip
_CONSONANT = "sh|ch|th|ck|qu|ll|ss|ff|zz|[bcdfghjklmnprstvwxyz]"
_SHORT = re.compile(f"((?:{_CONSONANT}){{0,3}})([aeiou])((?:{_CONSONANT}){{1,2}})")
_SILENT_E = re.compile(f"((?:{_CONSONANT}){{1,2}})([aiou])([bcdfgklmnprstvz])e")
_OPEN_WORD = re.compile(f"({_CONSONANT})([eoi])")

# Common words that don't sound the way they look. Taught whole, one at a time.
BY_HEART = {
    "the": "DH U", "to": "T OO", "of": "U V", "is": "I Z", "his": "H I Z", "was": "W U Z", "said": "S E D", "has": "H A Z",
    "do": "D OO", "you": "Y OO", "they": "DH AY", "what": "W U T", "come": "K U M", "some": "S U M", "have": "H A V",
    "love": "L U V", "put": "P UU T", "my": "M IE",
}  # fmt: skip

# How much she must have read by herself before the harder spellings begin.
STAGE_NEEDS_WORDS = {1: 0, 2: 0, 3: 15, 4: 25}


@dataclass(frozen=True)
class Parsed:
    parts: tuple[str, ...]  # as written: ("d", "u", "ck")
    sounds: tuple[str, ...]  # in listening/words.py's names
    stage: int  # 1 short words, 2 two-letter sounds, 3 long vowels, 4 blends

    @property
    def needs(self) -> set[str]:
        """The garden sounds she must know to sound this out."""
        return {"k" if p == "ck" else p[0] if p in ("ll", "ss", "ff", "zz") else p for p in self.parts}


def _consonants(text: str) -> list[str]:
    return re.findall(_CONSONANT, text)


@cache
def parse(word: str) -> Parsed | None:
    """How the word is built if it follows the spelling rules she is learning, else None."""

    def said(parts):
        return [s for p in parts for s in _SAID[p].split()]

    if m := _SHORT.fullmatch(word):
        before, after = _consonants(m[1]), _consonants(m[3])
        parts = [*before, m[2], *after]
        blend = len(before) > 1 or len(after) > 1
        two = any(p in ("sh", "ch", "th", "ck", "qu") for p in parts)
        return Parsed(tuple(parts), (*said(before), _VOWEL[m[2]], *said(after)), 4 if blend else 2 if two else 1)
    if m := _SILENT_E.fullmatch(word):
        before = _consonants(m[1])
        return Parsed((*before, m[2], m[3], "e"), (*said(before), *_LONG[m[2]][-1].split(), *said([m[3]])), 3)
    if m := _OPEN_WORD.fullmatch(word):
        return Parsed((m[1], m[2]), (*said([m[1]]), _OPEN[m[2]]), 3)
    return None


@cache
def her_words() -> dict[str, str]:
    """Every word she can be asked for that sounds the way it looks, most common first, with its sounds."""
    lines = (Path(__file__).parent / "words.txt").read_text(encoding="utf-8").splitlines()
    return dict(line.split("\t") for line in lines if line and not line.startswith("#"))


def said_as(word: str) -> str | None:
    return BY_HEART.get(word) or her_words().get(word)


def plain(token: str) -> str:
    """A printed word without its capitals and punctuation: “Dog!” is dog."""
    return re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", token.lower().replace("’", "'"))


def unlocked(word: str, known: set[str], read_alone: int) -> bool:
    """Whether she has the sounds for this word. `read_alone` is how many different words she has read by herself."""
    if word not in her_words():
        return False
    p = parse(word)
    return p.needs <= known and read_alone >= STAGE_NEEDS_WORDS[p.stage]


def choices(sound: str, shuffle) -> list[str]:
    """The three letters to pick from: the right one and two that are easily mixed up with it."""
    out = [sound, *_LOOKS_LIKE[sound]]
    shuffle(out)
    return out
