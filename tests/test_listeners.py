import math

import numpy as np
import pytest

from listening import listeners

VOCAB = {"<pad>": 0, "<s>": 1, "d": 2, "ɑː": 3, "ɒ": 4, "ɡ": 5, "ɪ": 6, "l": 7, "5": 8}


def frames(*ids, sure=0.94):
    p = np.full((len(ids), len(VOCAB)), (1 - sure) / (len(VOCAB) - 1))
    p[np.arange(len(ids)), ids] = sure
    return np.log(p)


def test_symbols_for_the_same_sound_are_added_together():
    p = np.log(np.full((1, len(VOCAB)), 1 / len(VOCAB)))
    merged = np.exp(listeners.merge_symbols(p, VOCAB, "<pad>"))
    assert merged[0, listeners.SOUND_ID["O"]] == pytest.approx(2 / 9)
    assert merged[0, 0] == pytest.approx(1 / 9)
    assert merged.sum() == pytest.approx(1)


def test_sounds_that_fit_the_word_score_well():
    heard = listeners.HeardSounds(listeners.merge_symbols(frames(0, 2, 3, 3, 0, 5, 0), VOCAB, "<pad>"))
    assert heard.text == "dog"
    assert heard.score("dog") > 3
    assert heard.score("dig") < -2


def test_sounds_that_make_no_known_word_are_spelled_out():
    heard = listeners.HeardSounds(listeners.merge_symbols(frames(0, 7, 0, 3, 0, 7), VOCAB, "<pad>"))
    assert heard.text == "l-o-l"


def test_the_word_said_twice_still_counts():
    said = [0, 2, 0, 3, 0, 5, 0]
    heard = listeners.HeardSounds(listeners.merge_symbols(frames(*said, *said), VOCAB, "<pad>"))
    assert heard.score("dog") > heard.score("dig")


class FakeWhisper:
    """Gives each text a fixed log-probability."""

    def __init__(self, probs):
        self.probs = probs

    def __call__(self, text):
        return self.probs.get(text.strip().lower(), -20.0)


def test_written_down_word_that_matches_scores_well():
    heard = listeners.HeardText("Dog.", FakeWhisper({"dog": -0.1, "dig": -5}))
    assert heard.score("dog") > 3
    assert heard.score("dig") < -3


def test_an_unrelated_word_competes_with_the_expected_one():
    heard = listeners.HeardText("Banana!", FakeWhisper({"dog": -9, "banana!": -0.5}))
    assert heard.score("dog") < -5


def test_a_longer_answer_that_contains_the_word_is_not_held_against_her():
    heard = listeners.HeardText("It's a dog.", FakeWhisper({"dog": -3, "it's a dog.": -0.5}))
    assert heard.score("dog") > 3


def test_silence_is_heard_as_nothing():
    assert listeners.is_silent(np.zeros(16000, dtype=np.float32))
    assert listeners.is_silent(np.zeros(0, dtype=np.float32))
    loud = np.sin(np.arange(16000) / 10).astype(np.float32) * 0.2
    assert not listeners.is_silent(loud)
    assert listeners.Silence().text == ""
    assert listeners.Silence().score("dog") == -math.inf


def test_a_browser_recording_can_be_decoded(tmp_path):
    av = pytest.importorskip("av")
    pytest.importorskip("faster_whisper")
    path = tmp_path / "clip"  # saved without an extension, like the real ones
    with av.open(str(path), "w", format="webm") as out:
        stream = out.add_stream("libopus", rate=48000, layout="mono")
        frame = av.AudioFrame.from_ndarray(np.full((1, 960), 0.1, dtype=np.float32), format="flt", layout="mono")
        frame.sample_rate = 48000
        for i in range(50):
            frame.pts = i * 960
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    assert len(listeners.decode(str(path))) == pytest.approx(listeners.RATE, rel=0.05)
