"""Photos of book pages: make them a sensible size, and find the words."""

import io
import re
import threading
import warnings
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import curves
from .layout import Piece, reading_order
from .trim import trim

MAX_SIDE = 1800
HAS_LETTERS = re.compile("[A-Za-z0-9]")


class NotAPicture(Exception):
    pass


def tidy(data: bytes) -> bytes:
    """Upright, no larger than the screen needs, and without the place and time a phone writes into a photo."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            picture = Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"])
            picture = ImageOps.exif_transpose(picture).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise NotAPicture from e
    picture.thumbnail((MAX_SIDE, MAX_SIDE))
    clean = Image.new("RGB", picture.size)
    clean.paste(picture)
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=85)
    return out.getvalue()


@dataclass
class Found:
    """The words on a photo, in reading order, each with the shape around it: [x, y, x, y…]."""

    size: tuple[int, int] = (0, 0)
    words: list[tuple[str, list[int]]] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w for w, _ in self.words)


def split(text: str, letters: list[float]) -> list[tuple[str, float, float]]:
    """Each word of a line, and where it starts and ends, from 0 to 1. `letters`: the middle of each letter, spaces left out."""
    words = text.split()
    count = sum(map(len, words))
    if len(letters) != count:
        letters = [(k + 0.5) / count for k in range(count)]
    out, at, start = [], 0, 0.0
    for word in words:
        at += len(word)
        end = (letters[at - 1] + letters[at]) / 2 if at < count else 1.0
        out.append((word, start, end))
        start = end
    return out


def _opened(jpeg: bytes) -> np.ndarray:
    photo = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if photo is None:
        raise NotAPicture
    return photo


class WordFinder:
    """RapidOCR, whose models come inside its package, so nothing is downloaded."""

    def __init__(self):
        self._engine = None
        self._lock = threading.Lock()

    def read(self, jpeg: bytes) -> Found:
        photo = _opened(jpeg)
        size = (photo.shape[1], photo.shape[0])
        return Found(size, reading_order(self._pieces(photo), size))

    def read_page(self, jpeg: bytes) -> tuple[Found, bytes | None]:
        """The words, and the photo cut down to the page if there was anything around it. The words' places are on that one."""
        photo = _opened(jpeg)
        pieces = self._pieces(photo)
        page = trim(photo, [shape for p in pieces for _, shape in p.words])
        if page:
            photo, x, y = page
            pieces = [p.moved(-x, -y) for p in pieces]
        size = (photo.shape[1], photo.shape[0])
        cut = cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes() if page else None
        return Found(size, reading_order(pieces, size)), cut

    def glance(self, jpeg: bytes) -> list[list[int]]:
        """Where there seem to be words, without reading them. Quick enough to ask while the camera is running."""
        with self._lock:
            result = self._start()(_opened(jpeg), use_det=True, use_cls=False, use_rec=False)
        return [] if result.boxes is None else np.round(result.boxes).astype(int).reshape(-1, 8).tolist()

    def _start(self):
        if self._engine is None:
            import onnxruntime
            from rapidocr import RapidOCR

            onnxruntime.disable_telemetry_events()
            self._engine = RapidOCR(params={"Global.log_level": "error"})
        return self._engine

    def _pieces(self, photo) -> list[Piece]:
        with self._lock:
            self._start()
            pieces = self._straight(photo)
            for arc in curves.straighten(photo, self._likely(photo)):
                if words := self._along(arc):
                    pieces = [p for p in pieces if not arc.covers(p.x, p.y)]
                    pieces.append(Piece(words, arc.corners, curved=True, size=arc.size))
        return pieces

    def _straight(self, photo) -> list[Piece]:
        # The engine remembers these switches from one call to the next, so say them every time.
        result = self._engine(
            photo, use_det=True, use_cls=True, use_rec=True, return_word_box=True, return_single_char_box=True
        )
        if result.boxes is None:
            return []
        pieces = []
        each = result.word_results if len(result.word_results or ()) == len(result.txts) else [()] * len(result.txts)
        for box, text, score, letters in zip(result.boxes, result.txts, result.scores, each):
            if score < 0.6 or not HAS_LETTERS.search(text):
                continue
            a, b, c, d = np.asarray(box, float)
            along = (b - a) / max(np.dot(b - a, b - a), 1)
            middles = [float(np.dot(np.mean(shape, axis=0) - (a + d) / 2, along)) for _, _, shape in letters]
            gap = 0.06 * np.hypot(*(d - a)) / max(np.hypot(*(b - a)), 1)  # so neighbours don't touch
            words = []
            for word, start, end in split(text, middles):
                s, e = start + gap, end - gap
                shape = [a + (b - a) * s, a + (b - a) * e, d + (c - d) * e, d + (c - d) * s]
                words.append((word, np.round(shape).astype(int).ravel().tolist()))
            pieces.append(Piece(words, box.tolist()))
        return pieces

    def _along(self, arc) -> list[tuple[str, list[int]]]:
        result = self._engine(arc.strip, use_det=False, use_cls=False, use_rec=True, return_word_box=True)
        if not result.txts or result.scores[0] < 0.8 or not HAS_LETTERS.search(result.txts[0]):
            return []
        line = result.word_results[0] if result.word_results else None
        middles = [(col + 0.5) / line.line_txt_len for cols in line.word_cols for col in cols] if line else []
        gap = 0.06 * arc.size / arc.strip.shape[1]
        return [(word, arc.outline(s + gap, e - gap)) for word, s, e in split(result.txts[0], middles)]

    def _likely(self, photo):
        """How likely each spot is to be text. The engine works this out too, but only gives out the boxes."""
        finder = self._engine.text_det
        return finder.session(finder.get_preprocess()(photo))[0, 0]
