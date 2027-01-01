"""Straighten text printed along an arc, which the word finder leaves out because its box is mostly empty."""

from dataclasses import dataclass

import cv2
import numpy as np

SURE = 0.6  # how text-like a patch must look, from 0 to 1


@dataclass
class Arc:
    strip: np.ndarray  # the text, straightened
    corners: list
    size: float  # the height of the letters
    centre: np.ndarray
    radius: float
    start: float  # the angles from the centre where the strip starts and ends
    end: float

    def outline(self, start: float, end: float) -> list[int]:
        """The shape on the photo of part of the strip, from 0 (its left end) to 1."""
        angles = self.start + np.linspace(start, end, 9) * (self.end - self.start)
        sides = []
        for r, a in ((self.radius + self.size / 2, angles), (self.radius - self.size / 2, angles[::-1])):
            sides.append(np.column_stack([self.centre[0] + r * np.cos(a), self.centre[1] + r * np.sin(a)]))
        return np.vstack(sides).round().astype(int).ravel().tolist()

    def covers(self, x: float, y: float) -> bool:
        """Is this the middle of a piece of the same text?"""
        xs, ys = zip(*self.corners)
        off = abs(np.hypot(x - self.centre[0], y - self.centre[1]) - self.radius)
        return off < self.size * 0.6 and min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys)


def straighten(photo: np.ndarray, likely: np.ndarray) -> list[Arc]:
    """`likely` is the word finder's map of how likely each spot is to be the core of a line of text."""
    scale = np.array([photo.shape[1] / likely.shape[1], photo.shape[0] / likely.shape[0]])
    count, labels, stats, _ = cv2.connectedComponentsWithStats((likely > 0.3).astype(np.uint8))
    patches = []
    for i in range(1, count):
        if stats[i][cv2.CC_STAT_AREA] < 60:
            continue
        ys, xs = np.nonzero(labels == i)
        if likely[ys, xs].mean() >= SURE:
            patches.append(np.column_stack([xs, ys]).astype(np.float32) * scale.astype(np.float32))
    patches.sort(key=len, reverse=True)

    arcs = []
    while patches:
        points = patches.pop(0)
        (_, sides, _) = cv2.minAreaRect(points)
        area = len(points) * scale.prod()
        if area > 0.6 * sides[0] * sides[1]:
            continue  # it fills its box, so it's straight
        centre, radius, off = circle(points)
        # The core's thickness, if it's an even band around the circle.
        thick = area / max(length(points, centre, radius), 1)
        if off > thick / 2 or max(sides) < thick * 5:
            continue  # not an arc
        # The rest of the same sentence may be a patch of its own.
        rest = []
        for other in patches:
            away = np.abs(np.hypot(*(other - centre).T) - radius)
            near = np.sqrt(((other[:, None, ::1][:: max(1, len(other) // 200)] - points[:: max(1, len(points) // 400)]) ** 2).sum(-1)).min()
            if np.mean(away < thick) > 0.8 and near < thick * 5:
                points = np.vstack([points, other])
            else:
                rest.append(other)
        patches = rest
        arc = unroll(photo, points, *circle(points)[:2], thick)
        if arc:
            arcs.append(arc)
    return arcs


def circle(points: np.ndarray) -> tuple[np.ndarray, float, float]:
    """The circle that fits best: its centre, its radius, and how far off the points are."""
    origin = points.mean(0)
    x, y = (points - origin).astype(np.float64).T
    (a, b, c), *_ = np.linalg.lstsq(np.column_stack([x, y, np.ones_like(x)]), x * x + y * y, rcond=None)
    radius = float(np.sqrt(max(c + a * a / 4 + b * b / 4, 0)))
    centre = np.array([a / 2, b / 2])
    return centre + origin, radius, float(np.std(np.hypot(x - centre[0], y - centre[1])))


def angles(points: np.ndarray, centre: np.ndarray) -> tuple[float, np.ndarray]:
    """The direction of the text's middle from the centre, and each point's angle from that."""
    out = points - centre
    middle = np.arctan2(*out.mean(0)[::-1])
    turned = np.arctan2(out[:, 1], out[:, 0]) - middle
    return middle, (turned + np.pi) % (2 * np.pi) - np.pi


def length(points: np.ndarray, centre: np.ndarray, radius: float) -> float:
    return float(np.ptp(angles(points, centre)[1])) * radius


def unroll(photo: np.ndarray, points: np.ndarray, centre: np.ndarray, radius: float, thick: float) -> Arc | None:
    middle, turned = angles(points, centre)
    if np.ptp(turned) > np.radians(300) or abs(np.sin(middle)) < 0.5:
        return None  # a full circle, or text running up the side
    half = thick * 1.35  # the core is thinner than the letters
    start, end = turned.min() - thick / radius, turned.max() + thick / radius
    if half >= radius:
        return None
    across = np.linspace(start, end, max(int((end - start) * radius), 1))
    down = np.linspace(half, -half, max(int(half * 2), 1))  # over a hill, the tops of the letters point outwards
    if np.sin(middle) > 0:  # in a dip, they point to the centre, and the text runs the other way round
        across, down = across[::-1], down[::-1]
    angle, out = np.meshgrid(across + middle, down + radius)
    x, y = centre[0] + out * np.cos(angle), centre[1] + out * np.sin(angle)
    strip = cv2.remap(photo, x.astype(np.float32), y.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    left, right, top, bottom = float(x.min()), float(x.max()), float(y.min()), float(y.max())
    return Arc(strip, [[left, top], [right, top], [right, bottom], [left, bottom]], half * 2, centre, radius, float(across[0] + middle), float(across[-1] + middle))
