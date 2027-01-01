"""What she is asked, and when it comes round again."""

import random
from datetime import date

import pytest

from reader import phonics, schedule, stories

TODAY = date(2027, 1, 4)
ALL = set(phonics.SOUNDS)


@pytest.mark.parametrize(
    "word, parts, stage",
    [
        ("dog", ("d", "o", "g"), 1), ("at", ("a", "t"), 1), ("bell", ("b", "e", "ll"), 1), ("ship", ("sh", "i", "p"), 2),
        ("duck", ("d", "u", "ck"), 2), ("quit", ("qu", "i", "t"), 2), ("me", ("m", "e"), 3), ("bake", ("b", "a", "k", "e"), 3),
        ("frog", ("f", "r", "o", "g"), 4), ("jump", ("j", "u", "m", "p"), 4),
    ],
)  # fmt: skip
def test_words_are_split_into_the_sounds_she_taps(word, parts, stage):
    p = phonics.parse(word)
    assert (p.parts, p.stage) == (parts, stage)


@pytest.mark.parametrize("word", ["jumped", "fence", "over", "house", "a", ""])
def test_spellings_that_come_later_are_not_split(word):
    assert phonics.parse(word) is None


def test_words_that_look_easy_but_arent_are_left_out():
    assert not {"was", "put", "said", "fall", "son", "give", "have", "wash", "bird", "low"} & set(phonics.her_words())
    assert {"dog", "red", "nap", "ship", "cat"} <= set(phonics.her_words())


def test_every_word_can_be_listened_for():
    from listening.listeners import SOUND_ID

    for word, said in (phonics.her_words() | phonics.BY_HEART).items():
        assert set(said.split()) <= set(SOUND_ID), word


def test_a_word_needs_all_its_sounds():
    assert phonics.unlocked("dog", {"d", "o", "g"}, 0)
    assert not phonics.unlocked("dog", {"d", "o"}, 0)
    assert phonics.unlocked("duck", {"d", "u", "k"}, 0)
    assert phonics.unlocked("bell", {"b", "e", "l"}, 0)


def test_harder_spellings_wait_until_she_has_read_enough():
    assert not phonics.unlocked("bake", ALL, 14)
    assert phonics.unlocked("bake", ALL, 15)
    assert not phonics.unlocked("frog", ALL, 24)
    assert phonics.unlocked("frog", ALL, 25)


def test_choices_never_hold_two_right_answers():
    for sound in phonics.SOUNDS:
        picks = phonics.choices(sound, random.shuffle)
        assert len(set(picks)) == 3 and sound in picks
        assert len({"c", "k", "qu"} & set(picks)) <= 1, sound


def test_a_plant_grows_on_two_different_days_and_never_shrinks():
    assert schedule.after_check(0, True, TODAY) == (1, date(2027, 1, 5))
    assert schedule.after_check(1, True, TODAY) == (2, date(2027, 1, 7))
    assert schedule.after_check(2, True, TODAY) == (2, date(2027, 1, 11))
    assert schedule.after_check(3, True, TODAY) == (3, date(2027, 1, 25))
    assert [schedule.after_check(s, False, TODAY) for s in range(4)] == [(s, date(2027, 1, 5)) for s in range(4)]


def garden(**given):
    return [{"id": s, "stage": 0, "due": None, "checked": None, **given.get(s, {})} for s in phonics.SOUNDS]


def test_six_letters_a_day_with_waiting_ones_before_new_ones():
    assert schedule.due_sounds(garden(), TODAY) == ["s", "a", "t", "p", "i", "n"]
    g = garden(s={"due": "2027-01-04"}, a={"due": "2027-01-02"}, t={"due": "2027-01-05"})
    assert schedule.due_sounds(g, TODAY) == ["a", "s", "p", "i", "n", "m"]
    done = {s: {"checked": "2027-01-04", "due": "2027-01-05"} for s in "satpi"}
    assert schedule.due_sounds(garden(**done), TODAY) == ["n"]
    done["n"] = done["s"]
    assert schedule.due_sounds(garden(**done), TODAY) == []


def test_reading_waters_known_letters_but_not_new_ones():
    assert schedule.after_reading(2, TODAY, TODAY) == (3, date(2027, 1, 25))
    assert schedule.after_reading(1, TODAY, TODAY) == (1, TODAY)


def test_words_come_back_next_session_then_3_days_then_3_weeks():
    assert schedule.after_word(0, True, True, TODAY) == (1, date(2027, 1, 7))
    assert schedule.after_word(1, True, True, TODAY) == (2, date(2027, 1, 25))
    assert schedule.after_word(2, False, True, TODAY) == (0, TODAY)
    # Reading it again the same day isn't a longer memory.
    assert schedule.after_word(1, True, False, TODAY)[0] == 1


def ask(text, her=None, known=ALL, per_page=1):
    pages = [t.split() for t in text.split("|")]
    spots = schedule.choose_words(pages, her or {}, known, per_page, TODAY, random.Random(1))
    return [[p[i] for i in s] for p, s in zip(pages, spots)]


def row(due, alone=1):
    return {"due": due, "alone": alone}


def test_she_reads_dog_in_the_example_sentence():
    assert ask("The dog jumped over the fence.") == [["dog"]]


def test_nothing_is_asked_before_she_knows_the_sounds():
    assert ask("The dog jumped over the fence.", known={"d", "o"}) == [[]]


def test_a_word_due_for_review_comes_first_and_a_known_one_last():
    assert ask("cat dog", {"dog": row("2027-01-04")}) == [["dog"]]
    assert ask("cat dog", {"cat": row("2027-02-01")}) == [["dog"]]
    assert ask("cat", {"cat": row("2027-02-01")}) == [["cat"]]


def test_pages_ask_for_different_words_when_they_can():
    assert ask("The cat sat|The cat ran") == [["cat"], ["ran"]]


def test_two_words_a_page_are_asked_in_reading_order_and_once_each():
    assert ask("Dog! The dog had a nap.", per_page=2)[0] in (["Dog!", "had"], ["Dog!", "nap."])


def test_one_odd_word_is_learnt_at_a_time():
    her = {w: row("2027-02-01") for w in ("cat", "dog", "sun")}
    assert ask("They said|You love", her) in ([["They"], []], [["said"], []])
    assert ask("They said") == [[]]


def test_levels():
    got = [(n, schedule.level(n)["level"]) for n in (0, 9, 10, 29, 30, 59, 60, 99, 100, 149, 150, 200)]
    assert got == [(0, 1), (9, 1), (10, 2), (29, 2), (30, 3), (59, 3), (60, 4), (99, 4), (100, 5), (149, 5), (150, 6), (200, 7)]
    assert schedule.level(35) == {"level": 3, "from": 30, "to": 60}


def test_a_story_offers_one_short_word_to_spell():
    assert stories.word_to_spell("The fox and the cat sat under the moon.", ALL) == "fox"
    assert stories.word_to_spell("The elephant goed home.", ALL) is None
    assert stories.word_to_spell("He sat on a bug", {"b", "u", "g"}) == "bug"


def test_tiles_hold_the_word_and_an_honest_mistake():
    tiles = stories.tiles("cat", random.Random(1))
    assert len(tiles) == 6 and {"c", "a", "t", "k"} <= set(tiles)
    assert sorted(t for t in stories.tiles("mom", random.Random(1)) if t == "m") == ["m", "m"]
