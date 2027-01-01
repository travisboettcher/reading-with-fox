import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "voice"))  # its container has no packages, only these files
from times import fill, letters, sentence_case  # noqa: E402


@pytest.mark.parametrize("word, heard", [
    ("Choo-choo,", "CHOOCHOO"), ("aren’t", "AREN'T"), ("‘Jump!’", "JUMP"), ("10", "TEN"), ("3rd", "THREERD"), ("—", ""), ("&", ""),
])  # fmt: skip
def test_letters_to_listen_for(word, heard):
    assert letters(word) == heard


@pytest.mark.parametrize("printed, said", [
    ("WATCH THAT WAVE! LET’S SWIM, I SAID.", "Watch that wave! Let’s swim, I said."),
    ("The dog said “NO!” to TV.", "The dog said “no!” to TV."),
    ("“STOP!” she said.", "“stop!” she said."),
    ("The boat was very fast!", "The boat was very fast!"),
])  # fmt: skip
def test_shouting_is_said_as_a_sentence(printed, said):
    assert sentence_case(printed) == said


def test_words_that_cant_be_placed_share_the_gap():
    assert fill([[0, 1], None, None, [3, 4]], ["a", "—", "—", "b"], 5) == [[0, 1], [1, 2], [2, 3], [3, 4]]
    assert fill([None, None], ["ab", "cd"], 2) == [[0, 1], [1, 2]]
    assert fill([], [], 2) == []
