"""Put the pieces of text found in a photo into the order a person would read them."""

import re
from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, radians, sin, tan

# A word much smaller than the story is part of the drawing, like the label on a crayon.
SMALL = 0.45


@dataclass
class Piece:
    """Some words in a row. `words` is each one with the shape around it on the photo: [x, y, x, y…]."""

    words: list[tuple[str, list[int]]]
    corners: list  # top left, top right, bottom right, bottom left, as the letters stand
    curved: bool = False
    size: float = 0  # the height of the letters; for straight text, worked out from the corners

    def __post_init__(self):
        a, b, c, d = self.corners
        xs, ys = zip(*self.corners)
        self.left, self.right = min(xs), max(xs)
        self.x, self.y = (self.left + self.right) / 2, (min(ys) + max(ys)) / 2
        self.width = hypot(b[0] - a[0], b[1] - a[1])
        self.size = self.size or (hypot(d[0] - a[0], d[1] - a[1]) + hypot(c[0] - b[0], c[1] - b[1])) / 2
        self.tilt = degrees(atan2(b[1] - a[1], b[0] - a[0]))
        self.letters = sum(len(w) for w, _ in self.words)

    def moved(self, x: int, y: int) -> "Piece":
        words = [(w, [n + (y if i % 2 else x) for i, n in enumerate(shape)]) for w, shape in self.words]
        return Piece(words, [[a + x, b + y] for a, b in self.corners], self.curved, self.size)


Line = list[Piece]


def reading_order(pieces: list[Piece], photo_size: tuple[int, int]) -> list[tuple[str, list[int]]]:
    """The words of the story, in order, each with its shape on the photo."""
    pieces = [p for p in pieces if p.words]
    if not pieces:
        return []
    story = middle([(p.size, p.letters) for p in pieces])
    pieces = [p for p in pieces if p.size >= story * SMALL]
    pages = [lines_of(p) for p in two_pages(pieces, photo_size, story)]
    if len(pages) == 2 and all(map(speech_below, pages)) and level(pages[0][-1], pages[1][-1]):
        # The characters talk to each other under the story, so that comes after the story on both pages.
        pages = [pages[0][:-1], pages[1][:-1], [pages[0][-1], pages[1][-1]]]
    return [word for lines in pages for line in lines for p in line for word in p.words]


def middle(weighted: list[tuple[float, float]]) -> float:
    """The median, counting each value as often as its weight."""
    weighted = sorted(weighted)
    half, so_far = sum(w for _, w in weighted) / 2, 0
    for value, weight in weighted:
        so_far += weight
        if so_far >= half:
            break
    return value


def two_pages(pieces: list[Piece], photo_size: tuple[int, int], story: float) -> list[list[Piece]]:
    """A wide photo with an empty strip down the middle is an open book: the left page comes first."""
    width, height = photo_size
    if width < height * 1.2:
        return [pieces]
    best, reach = None, 0
    for p in sorted(pieces, key=lambda p: p.left):
        # Wider than the space between two words, or it could be one line that was found in two parts.
        if reach and p.left - reach > story and p.left > width * 0.4 and reach < width * 0.6:
            if best is None or p.left - reach > best[1] - best[0]:
                best = (reach, p.left)
        reach = max(reach, p.right)
    if best is None:
        return [pieces]
    return [[p for p in pieces if p.right <= best[0]], [p for p in pieces if p.left >= best[1]]]


def lines_of(pieces: list[Piece]) -> list[Line]:
    # Level the page first: on a tilted photo, the end of one line is as low as the start of the next.
    straight = [(p.tilt, p.width) for p in pieces if not p.curved and p.width > p.size * 2 and abs(p.tilt) < 25]
    tilt = radians(middle(straight)) if straight else 0
    down = {id(p): p.y * cos(tilt) - p.x * sin(tilt) for p in pieces}
    along = {id(p): p.x * cos(tilt) + p.y * sin(tilt) for p in pieces}
    lines: list[Line] = []
    for p in sorted(pieces, key=lambda p: down[id(p)]):
        if lines and down[id(p)] - down[id(lines[-1][0])] < min(p.size, lines[-1][0].size) / 2:
            lines[-1].append(p)
        else:
            lines.append([p])
    for line in lines:
        line.sort(key=lambda p: along[id(p)])
    # Page numbers aren't part of the story.
    if len(lines) > 1 and is_number(lines[0]):
        lines = lines[1:]
    return lines[:-1] if is_number(lines[-1]) else lines


def is_number(line: Line) -> bool:
    return re.fullmatch(r"\d{1,3}", " ".join(w for p in line for w, _ in p.words)) is not None


def speech_below(lines: list[Line]) -> bool:
    """Is the last line on its own, well below the rest and in smaller letters?"""
    if len(lines) < 2:
        return False
    last, above = lines[-1], [p for line in lines[:-1] for p in line]
    story = middle([(p.size, p.letters) for p in above])
    return max(p.size for p in last) < story * 0.94 and last[0].y - max(p.y for p in above) > story * 3


def level(a: Line, b: Line) -> bool:
    left, right = a[-1], b[0]
    drop = (right.x - left.x) * tan(radians((left.tilt + right.tilt) / 2))  # when the photo is tilted
    return abs(right.y - left.y - drop) < min(left.size, right.size) / 2
