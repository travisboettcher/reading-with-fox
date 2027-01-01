"""Cut a photo down to the page of the book, so the room around it (and whoever is holding it) is left out."""

import cv2
import numpy as np

SIDE = 480  # the photo is looked at this small
PAPER = (246, 253, 255)  # what goes around a page that isn't quite straight; the same as the app's own paper (BGR)
LEAST = 0.02  # less than this much to gain isn't worth a new picture


def trim(photo: np.ndarray, shapes: list[list[int]]) -> tuple[np.ndarray, int, int] | None:
    """The page on its own, and how far from the left and top of the photo it began; or None if the photo is best left alone.
    `shapes`: where its words are, [x, y, x, y…] each.

    It would rather leave some of the room in than cut into the page."""
    outline = outline_of(photo, shapes)
    if outline is None:
        return None
    height, width = photo.shape[:2]
    x, y, w, h = cv2.boundingRect(outline)
    inside = np.zeros((height, width), np.uint8)
    cv2.fillPoly(inside, [outline], 255)
    if np.count_nonzero(inside) > width * height * (1 - LEAST):
        return None
    edge = cv2.GaussianBlur(inside, (0, 0), max(1, width / 900))[y : y + h, x : x + w, None] / 255
    return (photo[y : y + h, x : x + w] * edge + np.array(PAPER) * (1 - edge)).astype(np.uint8), x, y


def outline_of(photo: np.ndarray, shapes: list[list[int]]) -> np.ndarray | None:
    """The corners of a shape that holds the page, or None if it can't be told from the room."""
    if not shapes:
        return None
    scale = SIDE / max(photo.shape[:2])
    small = cv2.GaussianBlur(cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), (0, 0), 1)
    words = np.concatenate([np.reshape(s, (-1, 2)) for s in shapes]).astype(np.float32) * scale
    page = page_around(small, cv2.convexHull(words).astype(int))
    if page is None:
        return None
    page = straight_sides(page)
    outline = cv2.convexHull(np.concatenate(cv2.findContours(page, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]))
    area = cv2.contourArea(outline)
    # A box of text on a picture that fills the photo has straight edges too, but it's small or fits tightly around its words.
    if area < page.size * 0.3 or cv2.contourArea(cv2.convexHull(words)) > area * 0.8:
        return None
    if any(cv2.pointPolygonTest(outline, (float(x), float(y)), True) < -2 for x, y in words):
        return None
    height, width = page.shape
    points = outline.reshape(-1, 2).astype(float)
    # A side that ends near the edge of the photo probably goes on beyond it.
    for axis, size in ((0, width), (1, height)):
        points[points[:, axis] < size * 0.02, axis] = 0
        points[points[:, axis] > size * 0.98, axis] = size
    limit = np.array(photo.shape[1::-1])
    return np.clip(np.round(points / scale), 0, limit).astype(np.int32)


def page_around(small: np.ndarray, words: np.ndarray) -> np.ndarray | None:
    """Everything that looks like what is around the words rather than like the edge of the photo."""
    height, width = small.shape[:2]
    kind = np.full((height, width), cv2.GC_PR_FGD, np.uint8)
    rim = max(3, round(width * 0.012))
    for edge in (np.s_[:rim], np.s_[-rim:], np.s_[:, :rim], np.s_[:, -rim:]):
        kind[edge] = cv2.GC_PR_BGD
    cv2.fillPoly(kind, [words], cv2.GC_FGD)
    cv2.setRNGSeed(1)  # the same photo always gives the same page
    try:
        cv2.grabCut(small, kind, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    page = ((kind == cv2.GC_FGD) | (kind == cv2.GC_PR_FGD)).astype(np.uint8)
    page = cv2.morphologyEx(page, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cv2.fillPoly(page, [words], 1)
    _, parts = cv2.connectedComponents(page)
    return (parts == parts[tuple(words.reshape(-1, 2)[0][::-1].clip(0, (height - 1, width - 1)))]).astype(np.uint8)


def straight_sides(page: np.ndarray) -> np.ndarray:
    """Cut only along edges that are nearly straight, as a page's are. That takes off a head behind the page, and leaves the
    photo whole on a side where the page couldn't be told from the room."""
    cuts = [_cut_above(np.rot90(page, turn)) for turn in range(4)]
    much = [cut.mean() / page.shape[turn % 2] for turn, cut in enumerate(cuts)]
    keep = np.ones_like(page)
    for turn, cut in enumerate(cuts):
        # A line right across a picture, such as the floor, can look like the page's edge. So a big piece only comes off one side
        # if the page also ends before the photo does on the opposite side, or on both of the sides next to it.
        ends = [much[(turn + k) % 4] > 0.03 for k in (1, 2, 3)]
        if much[turn] > 0.15 and not (ends[1] or (ends[0] and ends[2])):
            continue
        kept = np.rot90(keep, turn)
        for x, y in enumerate(cut):
            kept[:y, x] = 0
    return keep


def _cut_above(page: np.ndarray) -> np.ndarray:
    """How many rows to take off the top of each column: 0 where there's no clear edge."""
    cut = np.zeros(page.shape[1], int)
    cols = np.flatnonzero(page.any(axis=0))
    if len(cols) < 40:
        return cut
    top = page[:, cols].argmax(axis=0)
    # An open book has an edge on each side of the fold, and each can bend a little.
    fold = len(cols) // 2
    halves = [(cols[:fold], top[:fold]), (cols[fold:], top[fold:])]
    left, right = (_edge(*half) for half in halves)
    # Something big behind one half can hide most of its edge. It's still there if it meets the other half's at the fold.
    if left is None and right is not None:
        left = _edge(*halves[0], least=0.3, end=(-1, right[0]))
    elif right is None and left is not None:
        right = _edge(*halves[1], least=0.3, end=(0, left[-1]))
    for curve, (xs, _), span in zip((left, right), halves, (np.s_[: cols[fold]], np.s_[cols[fold] :])):
        if curve is not None:
            cut[span] = np.interp(np.arange(len(cut))[span], xs, curve - 3).clip(0)
    return cut


def _edge(xs: np.ndarray, ys: np.ndarray, least: float = 0.55, end: tuple[int, float] | None = None) -> np.ndarray | None:
    """The gentle curve that at least this many of the points lie on, if there is one. `end`: where its first or last point must be."""
    rng, best, most = np.random.default_rng(1), None, len(xs) * least
    at = (xs - xs[0]) / (xs[-1] - xs[0])
    for _ in range(200):
        i = rng.choice(len(xs), 3, replace=False)
        if np.ptp(at[i]) < 0.4:
            continue
        line = np.polyfit(at[i], ys[i], 2)
        curve = np.polyval(line, at)
        if abs(line[0]) > 0.25 * len(xs) or (end and abs(curve[end[0]] - end[1]) > 8):
            continue
        near = np.count_nonzero(abs(curve - ys) < 2.5)
        if near > most:
            best, most = curve, near
    return best
