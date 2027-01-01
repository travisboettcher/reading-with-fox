"""Common short words, how they sound, and which other words are easily mistaken for them."""

from functools import cache
from itertools import product

# Everyday words of two or three sounds, then sh/ch/th/ck, then common "just know it" words.
WORDS = """
cat sun mom dog bed pig hat cup red hop
map bug ten sit log dad fox hen mud lip
bat net pin top rug jam wet zip pot gum
bag leg win box nut fan pet dig cob bus
van ram jet kid mop hug cap web six rob
tag men lid got run nap vet bib hot tub
yes rag fin not cut wag peg hit jog bun
ship fish shop chin duck sock bath thin chop back
bell hill fell this that with then wish rock kick
the to go he she we me my see no
""".split()

# Real words used only as "did she say this instead?" rivals.
RIVALS = """
bad bin bit but bet beg big bog bud ban cab can cot cub den did dot dug dip fat fed fig fit fog fun
get gap gas had ham him hid hip hem his job jug lap let lot lad lag led lock lick mad man mat met mix mug nod
pad pan pat pen pup pop pit pig pill pack pick pal rat ran rib rid rip rod rub rot sad sat set sob sub sip sap sick sack
tan tap tin tip tug tell tick tock van wig wag well will win yet yam zap zig
dish wash cash rash mash rush hush chip chat check such much shut shin shed math path moth
fill full bill ball hall mill dull deck dock luck buck neck
miss kiss hiss do so be by bee tea key day say may way low row toe zoo you shoe who she they
them than thick kid kit hop hog hug hut hub cob cog cop mob mom rum yum gum gun jab jig
web wed bun nun mop six sax fix fax box ox bus us pass
""".split()

# Words the letter rules below would get wrong.
_BY_HEART = {
    "the": "DH U", "to": "T OO", "do": "D OO", "go": "G OH", "no": "N OH", "so": "S OH", "low": "L OH", "row": "R OH",
    "toe": "T OH", "he": "H EE", "she": "SH EE", "we": "W EE", "me": "M EE", "be": "B EE", "bee": "B EE",
    "see": "S EE", "tea": "T EE", "key": "K EE", "my": "M IE", "by": "B IE", "day": "D AY", "say": "S AY",
    "may": "M AY", "way": "W AY", "they": "DH AY", "zoo": "Z OO", "you": "Y OO", "shoe": "SH OO", "who": "H OO",
    "this": "DH I S", "that": "DH A T", "then": "DH E N", "them": "DH E M", "than": "DH A N", "with": "W I TH",
    "his": "H I Z", "full": "F UU L", "ball": "B O L", "hall": "H O L", "wash": "W O SH", "us": "U S",
}  # fmt: skip

_LETTERS = {
    "sh": "SH", "ch": "CH", "th": "TH", "ck": "K", "ll": "L", "ss": "S", "x": "K S", "c": "K", "q": "K",
    **{letter: letter.upper() for letter in "abdefghijklmnoprstuvwyz"},
}  # fmt: skip

# Ways a child of four or five commonly says a sound. These count as reading the word.
_CHILD = {"R": ["R", "W"], "L": ["L", "W"], "TH": ["TH", "F"], "DH": ["DH", "D"], "S": ["S", "TH"]}
_CHILD_SPELLING = [("r", "w"), ("l", "w"), ("th", "f"), ("th", "d"), ("s", "th")]

_SAME_SOUND = {
    "red": ["read"], "sun": ["son"], "mom": ["mum", "mam"], "to": ["two", "too"], "see": ["sea", "c"], "no": ["know"],
    "we": ["wee"], "the": ["thee", "duh"], "ten": ["10"], "six": ["6"], "bell": ["belle"], "wet": ["whet"],
    "jam": ["jamb"], "rap": ["wrap"], "rock": ["roc"], "not": ["knot"], "win": ["wynn"], "bun": ["bunn"],
    "web": ["webb"], "net": ["nett"], "me": ["mi"], "back": ["bach"], "rob": ["robb"], "sock": ["soc"],
    "hop": ["hopp"], "chop": ["chopp"], "jet": ["jett"], "map": ["mapp"], "pet": ["pett"], "bat": ["batt"],
}  # fmt: skip


def learn(word: str, said: str) -> None:
    """Teach it how another word is said, before anything asks about that word (`learn("bake", "B AY K")`)."""
    _BY_HEART.setdefault(word, said)


@cache
def sounds(word: str) -> tuple[str, ...]:
    if word in _BY_HEART:
        return tuple(_BY_HEART[word].split())
    out: list[str] = []
    i = 0
    while i < len(word):
        size = 2 if word[i : i + 2] in _LETTERS else 1
        out += _LETTERS[word[i : i + size]].split()
        i += size
    return tuple(out)


@cache
def _accepted_sounds(word: str) -> tuple[tuple[str, ...], ...]:
    return tuple(product(*(_CHILD.get(s, [s]) for s in sounds(word))))


def accepted_sounds(word: str) -> list[tuple[str, ...]]:
    """Every way of saying the word that counts as right, the usual way first."""
    return list(_accepted_sounds(word))


def accepted_spellings(word: str) -> set[str]:
    """How a speech-to-text model may write the word when she says it right."""
    out = {word, *_SAME_SOUND.get(word, [])}
    out |= {word.replace(a, b) for a, b in _CHILD_SPELLING if a in word}
    # Other real words that sound the same as an accepted version ("wag" for "rag").
    return out | {w for w in {*WORDS, *RIVALS} if sounds(w) in _accepted_sounds(word)}


def edits(a, b) -> int:
    """How many items to add, drop or change to turn one sequence into the other."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (x != y)))
    return row[-1]


@cache
def _neighbours(word: str) -> tuple[str, ...]:
    mine, ok = sounds(word), _accepted_sounds(word)
    others = [w for w in sorted({*WORDS, *RIVALS}) if sounds(w) not in ok]
    others.sort(key=lambda w: edits(mine, sounds(w)))
    one_away = [w for w in others if edits(mine, sounds(w)) == 1]
    return tuple(others[: max(len(one_away), 3)])


def neighbours(word: str) -> list[str]:
    """Real words one sound away (or the nearest three), leaving out any that is just her way of saying this one."""
    return list(_neighbours(word))
