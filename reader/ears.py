"""Listening to her: did she say this word, and what did she say in her story?

Any method from listening/listeners.py can check words; LISTENER names it. With none, a grown-up beside her taps what they
heard, and everything else works the same.
"""

import logging
import threading

import numpy as np

from listening import listeners, words
from reader import phonics

log = logging.getLogger("reader")

# Whisper corrects a child's grammar ("goed" becomes "go"), but the page keeps her exact words. Shown these, it mostly
# leaves such words alone; it helps little with verbs that aren't named here.
HOW_SHE_TALKS = "She goed home. He runned fast. We eated it all."


class Ears:
    def __init__(self, checker=None, cutoff: float = 0.0, writer=None, decode=listeners.decode):
        """`checker` hears single words and `writer` whole sentences; they may be the same object."""
        self._checker, self._cutoff, self._writer, self._decode = checker, cutoff, writer, decode
        self._ready: set[int] = set()
        self._lock = threading.Lock()  # one recording at a time: each uses several cores
        for word, said in (phonics.her_words() | phonics.BY_HEART).items():
            words.learn(word, said)

    def start(self) -> threading.Thread:
        """Load the models in the background. Until they're ready she isn't kept waiting: a grown-up taps."""

        def load():
            for method in {id(m): m for m in (self._checker, self._writer) if m}.values():
                try:
                    method.load()
                    self._ready.add(id(method))
                except Exception:
                    log.exception("Couldn't load %s", method.label)

        thread = threading.Thread(target=load, daemon=True)
        thread.start()
        return thread

    @property
    def checks_words(self) -> bool:
        return id(self._checker) in self._ready

    @property
    def writes_stories(self) -> bool:
        return id(self._writer) in self._ready

    def check(self, path: str, word: str) -> dict:
        """verdict: "yes", "unsure" or "quiet"."""
        audio = self._decode(path)
        if listeners.is_silent(audio):
            return {"verdict": "quiet", "heard": "", "score": None}
        with self._lock:
            heard = self._checker.hear(audio)
            score = heard.score(word)
        return {"verdict": "yes" if score >= self._cutoff else "unsure", "heard": heard.text, "score": score if abs(score) < 1e9 else None}

    @property
    def cant_write_yet(self) -> bool:
        return self._writer is not None and not self.writes_stories

    def write_down(self, path: str) -> str:
        """Her exact words, or nothing if none were heard."""
        audio = self._decode(path)
        if listeners.is_silent(audio):
            return ""
        with self._lock:
            if not self._writer.anyone_talking(audio):
                return ""
            return self._writer.transcribe(audio, HOW_SHE_TALKS).strip()

    def times(self, path: str) -> dict:
        """When she says each word: {"words": [[word, seconds]], "start", "end"}.

        Without a method that writes, it's only when she started and stopped talking."""
        audio = self._decode(path)
        if listeners.is_silent(audio):
            return {"words": [], "start": 0.0, "end": 0.0}
        spoken = []
        if self.writes_stories:
            with self._lock:
                spoken = self._writer.word_times(audio)
        start, end = talking(audio)
        return {"words": [[w, round(s, 2)] for w, s in spoken], "start": start, "end": end}


def talking(audio: np.ndarray) -> tuple[float, float]:
    """The seconds between which she was talking."""
    step = listeners.RATE // 50
    loud = np.abs(audio[: len(audio) // step * step]).reshape(-1, step).max(axis=1) if len(audio) >= step else np.ones(1)
    where = np.flatnonzero(loud > loud.max() * 0.15)
    return round(float(where[0] / 50), 2), round(float((where[-1] + 1) / 50), 2)


def from_names(checker: str, writer: str, cutoff: float) -> Ears:
    """Method names: "sounds", "whisper-small.en"."""
    made: dict[str, object] = {}

    def make(name: str):
        if not name:
            return None
        if name not in made:
            if name != "sounds" and not name.startswith("whisper-"):
                raise ValueError(f"No listening method is called {name!r}: use sounds or whisper-<size>")
            made[name] = listeners.Sounds() if name == "sounds" else listeners.Whisper(name.removeprefix("whisper-"))
        return made[name]

    if writer == "sounds":
        raise ValueError("The sounds method can't write down sentences: use whisper-<size>")
    return Ears(make(checker), cutoff, make(writer))
