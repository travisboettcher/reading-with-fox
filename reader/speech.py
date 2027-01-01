"""The app's voice: the voice container (voice/) turns text into sound and says when each word is spoken. Kept once made."""

import base64
import hashlib
import io
import json
import logging
import re
import threading
import time
import urllib.request
import wave
from array import array
from pathlib import Path

from reader.places import place

log = logging.getLogger("reader")
KEEP_DAYS = 60
FADE = 0.008  # seconds, so a cut doesn't click
# A word can ring on past the time the aligner gives. Starting this much later keeps its end out of the next part: tried
# on 27 cuts, 12 began with a bit of the word before without it, and 2 with it.
RING = 0.069


class NoVoice(Exception):
    """The voice isn't running. The page falls back to the browser's own."""


def plain(word: str) -> str:
    """How a word is looked up: without capitals, punctuation or a final ’s."""
    return _parts(word)[1].lower()


def _parts(word: str) -> tuple[str, str, str]:
    return re.fullmatch(r"([\W_]*)(.*?)((?:['’][sS])?[\W_]*)", word, re.DOTALL).groups()


def as_said(word: str, said_like: dict[str, str]) -> str:
    """The word as the voice should be given it, with its punctuation kept, because that shapes how it's read."""
    before, core, after = _parts(word)
    like = said_like.get(core.lower())
    if not like:
        return word
    return before + (like[0].upper() if core[0].isupper() else like[0].lower()) + like[1:] + after


def cut(sound: bytes, start: float, stop: float | None) -> bytes:
    """Part of a WAV file (16-bit, one channel), faded at both ends."""
    with wave.open(io.BytesIO(sound)) as w:
        rate = w.getframerate()
        samples = array("h", w.readframes(w.getnframes()))
    samples = samples[int(start * rate) : None if stop is None else int(stop * rate)]
    fade = min(int(FADE * rate), len(samples) // 2)
    for i in range(fade):
        samples[i] = samples[i] * i // fade
        samples[-1 - i] = samples[-1 - i] * i // fade
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return out.getvalue()


def her_times(words: list[str], heard: dict) -> list[float]:
    """When she says each word of her story. A grown-up may have corrected the words since, so the ones that weren't
    heard share the time between the ones that were. `heard` is what ears.times gave."""
    starts = [spot and float(spot[0]) for spot in place(words, heard["words"])]
    last = heard["start"]
    for i, s in enumerate(starts):  # words said twice can be matched out of order
        if s is not None and s < last:
            starts[i] = None
        last = starts[i] if starts[i] is not None else last
    i = 0
    while i < len(starts):
        if starts[i] is not None:
            i += 1
            continue
        end = next((k for k in range(i, len(starts)) if starts[k] is not None), len(starts))
        first = max(i - 1, 0)  # the word before was heard starting, so its own length counts too
        a = starts[first] if i else heard["start"]
        b = max(starts[end] if end < len(starts) else heard["end"], a)
        total, so_far = sum(len(w) + 1 for w in words[first:end]), 0
        for k in range(first, end):
            if k >= i:
                starts[k] = a + (b - a) * so_far / total
            so_far += len(words[k]) + 1
        i = end
    return [round(s, 2) for s in starts]


class Voice:
    def __init__(self, folder: str | Path, url: str, said_like=dict, fetch=None):
        """`said_like` gives the grown-ups' own list of respelled words: {"siobhan": "Shivawn"}."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.url, self._said_like = url, said_like
        self._fetch = fetch or self._ask
        self._lock = threading.Lock()  # one sound made at a time
        self._waiting, self._counting = 0, threading.Lock()  # how many are waiting to be heard now

    def _ask(self, text: str) -> dict:
        request = urllib.request.Request(f"{self.url}/say", json.dumps({"text": text}).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as r:
            return json.load(r)

    def path(self, key: str) -> Path:
        return self.folder / f"{key}.wav"

    def _keep(self, about: list, make) -> dict:
        """The sound for this, made now if it wasn't already. `make` returns the sound and its [[start, end], …]."""
        key = hashlib.sha256(json.dumps(about).encode()).hexdigest()[:32]
        notes, sound = self.folder / f"{key}.json", self.path(key)
        if not notes.exists() or not sound.exists():
            with self._lock:
                if not notes.exists() or not sound.exists():  # someone else may have just made it
                    data, times = make()
                    sound.write_bytes(data)
                    # Notes come last and all at once, because having them means the sound is ready.
                    part = notes.with_suffix(".part")
                    part.write_text(json.dumps(times))
                    part.replace(notes)
        notes.touch()
        sound.touch()
        return {"key": key, "times": json.loads(notes.read_text())}

    def _make(self, words: list[str]) -> tuple[bytes, list]:
        try:
            answer = self._fetch(" ".join(words))
            sound, times = base64.b64decode(answer["sound"]), [[float(a), float(b)] for a, b in answer["times"]]
            if len(times) != len(words):
                raise ValueError("a time for each word")
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("The voice didn't answer: %s", type(e).__name__)
            raise NoVoice from e
        return sound, times

    def say_now(self, *what) -> dict:
        """say(), for someone who is waiting to hear it: goes ahead of get_ready."""
        with self._counting:
            self._waiting += 1
        try:
            return self.say(*what)
        finally:
            with self._counting:
                self._waiting -= 1

    def say(self, text: str, start: int = 0, stop: int | None = None) -> dict:
        """{"key": names the sound, "times": when each word starts, in seconds}.

        With `start` and `stop`, only those words are heard, but the voice still reads the whole text: it needs the
        whole sentence to know how to say it."""
        if not self.url:
            raise NoVoice
        said_like = self._said_like()
        words = [as_said(w, said_like) for w in text.split()]
        stop = len(words) if stop is None else min(stop, len(words))
        if not 0 <= start < stop:
            raise ValueError("No words there")
        if stop - start == 1:  # one word cut out of a sentence is too short to follow
            words, start, stop = words[start:stop], 0, 1
        said = self._keep(["whole", words], lambda: self._make(words))
        if (start, stop) != (0, len(words)):
            times = said["times"]
            # Cut in the gap between two words.
            begin = (times[start - 1][1] + times[start][0]) / 2 + RING if start else 0.0
            end = (times[stop - 1][1] + times[stop][0]) / 2 if stop < len(words) else None
            whole = self.path(said["key"])
            said = self._keep(
                ["part", words, start, stop],
                lambda: (cut(whole.read_bytes(), begin, end), [[max(a - begin, 0), max(b - begin, 0)] for a, b in times[start:stop]]),
            )
        return {"key": said["key"], "times": [round(a, 3) for a, _ in said["times"]]}

    def get_ready(self, texts: list[str]) -> None:
        """Make these ahead of time, so she doesn't wait for them."""
        for text in texts:
            if text.strip():
                while self._waiting:
                    time.sleep(0.05)
                try:
                    self.say(text)
                except NoVoice:
                    return

    def tidy(self, now: float | None = None) -> None:
        """Forget sounds nobody has played for a while: some of them read her stories."""
        cutoff = (now or time.time()) - KEEP_DAYS * 86400
        for file in self.folder.iterdir():
            if file.stat().st_mtime < cutoff:
                file.unlink(missing_ok=True)
