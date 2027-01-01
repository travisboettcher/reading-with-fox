"""Ways of listening. Each hears a recording once, then scores any number of words against it.

The models are fetched from Hugging Face the first time and kept in MODELS_DIR; recordings are never sent anywhere.
"""

import gc
import json
import math
import os
from collections.abc import Callable

import numpy as np

from listening import scoring, words

RATE = 16000
MODELS_DIR = os.environ.get("MODELS_DIR", "/models")
THREADS = int(os.environ.get("LISTEN_THREADS", "4"))
SOUNDS_MODEL = "facebook/wav2vec2-lv-60-espeak-cv-ft"

# Our sound names and the model's IPA symbols for them. Vowels that American speakers merge are merged here too.
SYMBOLS = {
    "A": "æ a", "E": "ɛ e", "I": "ɪ", "O": "ɑ ɑː ɒ ɔ ɔː", "U": "ʌ ɐ ə", "UU": "ʊ", "OO": "u uː", "EE": "iː i",
    "AY": "eɪ", "OH": "oʊ əʊ", "IE": "aɪ",
    "P": "p", "B": "b", "T": "t ɾ ʔ", "D": "d", "K": "k", "G": "ɡ", "M": "m", "N": "n", "F": "f", "V": "v",
    "S": "s", "Z": "z", "SH": "ʃ", "CH": "tʃ", "J": "dʒ", "TH": "θ", "DH": "ð", "H": "h", "L": "l əl", "R": "ɹ r",
    "W": "w", "Y": "j",
}  # fmt: skip
SOUND_ID = {name: i for i, name in enumerate(SYMBOLS, 1)}  # 0 is "no sound"
_NAME = {i: name.lower() for name, i in SOUND_ID.items()}
_OTHER = len(SYMBOLS) + 1


def is_silent(audio: np.ndarray) -> bool:
    return not len(audio) or float(np.abs(audio).max()) < 0.01


class Silence:
    text = ""

    def score(self, word: str) -> float:
        return -math.inf


def merge_symbols(log_probs: np.ndarray, vocab: dict[str, int], blank: str) -> np.ndarray:
    """Turn the model's few hundred symbols into ours: nothing, one column per sound, and everything else."""
    probs = np.exp(log_probs)
    out = np.zeros((len(probs), _OTHER + 1))
    out[:, 0] = probs[:, vocab[blank]]
    for name, symbols in SYMBOLS.items():
        ids = [vocab[s] for s in symbols.split() if s in vocab]
        out[:, SOUND_ID[name]] = probs[:, ids].sum(axis=1)
    out[:, _OTHER] = np.maximum(probs.sum(axis=1) - out.sum(axis=1), 0)
    return np.log(np.maximum(out, 1e-12))


def _contains(long: tuple, short: tuple) -> bool:
    return any(long[i : i + len(short)] == short for i in range(len(long) - len(short) + 1))


class HeardSounds:
    """Scores words by the individual sounds in them."""

    def __init__(self, frames: np.ndarray):
        self.frames = frames
        self.path = scoring.best_path(frames)

    @property
    def text(self) -> str:
        for word in (*words.WORDS, *words.RIVALS):
            if self.path == self._ids(words.sounds(word)):
                return word
        return "-".join(_NAME.get(i, "?") for i in self.path)

    @staticmethod
    def _ids(sounds) -> tuple[int, ...]:
        return tuple(SOUND_ID[s] for s in sounds)

    def _log_prob(self, ids: tuple[int, ...]) -> float:
        return scoring.ctc_log_prob(self.frames, list(ids))

    def score(self, word: str) -> float:
        accepted = [self._ids(s) for s in words.accepted_sounds(word)]
        rivals = [self._ids(words.sounds(w)) for w in words.neighbours(word)]
        if not any(_contains(self.path, a) for a in accepted):
            rivals.append(self.path)
        return scoring.match_score([self._log_prob(a) for a in accepted], [self._log_prob(r) for r in rivals])


class HeardText:
    """Scores words by how likely a speech-to-text model finds each one, given the recording."""

    def __init__(self, text: str, log_prob: Callable[[str], float]):
        self.text = text.strip()
        self._cache: dict[str, float] = {}
        self._ask = log_prob

    def _log_prob(self, text: str) -> float:
        if text not in self._cache:
            self._cache[text] = self._ask(" " + text)
        return self._cache[text]

    def _word(self, word: str) -> float:
        # Whisper writes a lone word either way.
        return float(np.logaddexp(self._log_prob(word), self._log_prob(word.capitalize())))

    def score(self, word: str) -> float:
        accepted = words.accepted_spellings(word)
        rivals = [self._word(w) for w in words.neighbours(word)]
        heard = scoring.plain_words(self.text)
        if heard and not accepted & set(heard):
            rivals.append(self._log_prob(self.text))
        return scoring.match_score([self._word(w) for w in sorted(accepted)], rivals)


class Whisper:
    def __init__(self, size: str):
        self.key = f"whisper-{size}"
        self.label = f"Whole-word match ({size.removesuffix('.en')} model)"
        self.sentences = True
        self._size = size
        self._model = None

    def load(self):
        from faster_whisper import WhisperModel
        from faster_whisper.tokenizer import Tokenizer

        self._model = WhisperModel(
            self._size, device="cpu", compute_type="int8", cpu_threads=THREADS, download_root=MODELS_DIR
        )
        self._tokenizer = Tokenizer(
            self._model.hf_tokenizer, self._model.model.is_multilingual, task="transcribe", language="en"
        )

    def unload(self):
        self._model = None
        gc.collect()

    def hear(self, audio: np.ndarray) -> HeardText:
        from faster_whisper.audio import pad_or_trim

        features = self._model.feature_extractor(audio)
        n_frames = min(features.shape[-1], 3000)
        encoded = self._model.encode(pad_or_trim(features))
        start = self._tokenizer.sot_sequence
        free = self._model.model.generate(
            encoded, [[*start, self._tokenizer.no_timestamps]], beam_size=5, max_length=32
        )[0]

        def log_prob(text: str) -> float:
            tokens = self._tokenizer.encode(text)
            result = self._model.model.align(encoded, start, [tokens], n_frames)[0]
            return float(np.log(np.maximum(result.text_token_probs, 1e-30)).sum())

        return HeardText(self._tokenizer.decode(free.sequences_ids[0]), log_prob)

    def transcribe(self, audio: np.ndarray, like: str = "") -> str:
        """What she said. `like` is an example of how she talks, so it isn't tidied into grown-up grammar."""
        parts, _ = self._model.transcribe(
            audio, language="en", beam_size=5, condition_on_previous_text=False, without_timestamps=True,
            initial_prompt=like or None,
        )  # fmt: skip
        return " ".join(p.text.strip() for p in parts)

    def anyone_talking(self, audio: np.ndarray) -> bool:
        """Whether there's a voice in it at all. Ask before transcribe() with `like`: given only noise, that repeats
        the example back."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        # A low threshold, so a quiet child isn't missed.
        return bool(get_speech_timestamps(audio, VadOptions(threshold=0.3, min_speech_duration_ms=0, speech_pad_ms=200)))

    def word_times(self, audio: np.ndarray) -> list[tuple[str, float]]:
        """Each word heard, with the second it starts at. Only for the times: the words can differ from transcribe()'s.

        Not with without_timestamps, as in transcribe(): together they make faster-whisper listen again to the scrap of
        sound after the last word, and invent more."""
        parts, _ = self._model.transcribe(
            audio, language="en", beam_size=5, condition_on_previous_text=False, word_timestamps=True
        )
        return [(w.word.strip(), float(w.start)) for p in parts for w in p.words or ()]


class Sounds:
    key = "sounds"
    label = "Sound-by-sound match"
    sentences = False

    def __init__(self):
        self._model = None

    def load(self):
        import torch
        from huggingface_hub import hf_hub_download
        from transformers import Wav2Vec2ForCTC

        torch.set_num_threads(THREADS)
        with open(hf_hub_download(SOUNDS_MODEL, "vocab.json", cache_dir=MODELS_DIR), encoding="utf-8") as f:
            self._vocab = json.load(f)
        self._model = Wav2Vec2ForCTC.from_pretrained(SOUNDS_MODEL, cache_dir=MODELS_DIR).eval()

    def unload(self):
        self._model = None
        gc.collect()

    def hear(self, audio: np.ndarray) -> HeardSounds:
        import torch

        audio = np.pad(audio, RATE // 4)
        audio = (audio - audio.mean()) / np.sqrt(audio.var() + 1e-7)  # what the model was trained on
        with torch.inference_mode():
            logits = self._model(torch.from_numpy(audio.astype(np.float32))[None]).logits[0]
            frames = torch.log_softmax(logits.double(), dim=-1).numpy()
        return HeardSounds(merge_symbols(frames, self._vocab, "<pad>"))


def decode(path: str) -> np.ndarray:
    from faster_whisper.audio import decode_audio

    return decode_audio(path, sampling_rate=RATE)
