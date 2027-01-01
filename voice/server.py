"""Jane, the app's voice: Pocket TTS reads the text, then a speech recogniser that knows the text finds when each word is said.

Both models are downloaded the first time and kept in the volume at /models. Text and sound are never sent anywhere.
"""

import base64
import contextlib
import io
import logging
import os
import threading
import wave
from typing import Annotated

import numpy as np
import torch
import torchaudio
from fastapi import FastAPI
from pocket_tts import TTSModel
from pydantic import BaseModel, StringConstraints

from times import LATE, fill, letters, sentence_case

log = logging.getLogger("uvicorn.error")
RATE = 16000  # what the aligner listens at
SPACE = 0.1  # seconds of quiet kept at each end
# 0 is steady: the same text always comes out the same. Pocket TTS's own default, 0.3, varies a little each time.
TEMPERATURE = float(os.environ.get("VOICE_TEMPERATURE") or 0)


class Line(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Jane:
    def __init__(self):
        torch.set_num_threads(int(os.environ.get("VOICE_THREADS") or 4))
        self._voice = TTSModel.load_model(temp=TEMPERATURE)
        self._jane = self._voice.get_state_for_audio_prompt("jane")
        aligner = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        self._aligner, self._labels = aligner.get_model().eval(), aligner.get_labels()
        self._lock = threading.Lock()

    def say(self, text: str) -> tuple[bytes, list[list[float]]]:
        words = text.split()
        with self._lock:
            # Not in inference_mode(): Pocket TTS keeps Jane's state between calls, and couldn't change it afterwards.
            sound = self._voice.generate_audio(self._jane, sentence_case(text)).detach().squeeze().float().cpu()
            rate = self._voice.sample_rate
            loud = torch.nonzero(sound.abs() > 0.01)
            if len(loud):
                space = int(SPACE * rate)
                sound = sound[max(int(loud[0]) - space, 0) : int(loud[-1]) + space]
            with torch.inference_mode():
                times = self._times(torchaudio.functional.resample(sound, rate, RATE), words)
        times = fill(times, words, len(sound) / rate)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes((sound.clamp(-1, 1).numpy() * 32767).astype(np.int16).tobytes())
        return out.getvalue(), times

    def _times(self, sound: torch.Tensor, words: list[str]) -> list:
        """[start, end] of each word, or None where there's nothing to listen for."""
        tokens, owner = [], []
        for i, word in enumerate(words):
            if not (said := letters(word)):
                continue
            if tokens:
                tokens.append(self._labels.index("|"))
                owner.append(None)
            tokens += [self._labels.index(c) for c in said]
            owner += [i] * len(said)
        if not tokens:
            return [None] * len(words)
        frames = torch.log_softmax(self._aligner(sound[None])[0], -1)
        try:
            path, scores = torchaudio.functional.forced_align(frames, torch.tensor([tokens]), blank=0)
        except RuntimeError as e:  # too short for so many letters
            log.warning("Couldn't time the words: %s", type(e).__name__)
            return [None] * len(words)
        spans = torchaudio.functional.merge_tokens(path[0], scores[0].exp())
        second = len(sound) / frames.shape[1] / RATE
        times: list = [None] * len(words)
        for span, i in zip(spans, owner):
            if i is not None:
                start, end = max(span.start * second - LATE, 0), max(span.end * second - LATE, 0)
                times[i] = [times[i][0] if times[i] else start, end]
        return times


jane: Jane | None = None


@contextlib.asynccontextmanager
async def lifespan(app):
    global jane
    jane = Jane()
    jane.say("Hello!")  # the first one is slow
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.post("/say")
def say(line: Line):
    """The sound (WAV), and [start, end] in seconds for each word between spaces."""
    sound, times = jane.say(line.text)
    return {"sound": base64.b64encode(sound).decode(), "times": times}
