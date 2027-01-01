from listening import words


def test_every_word_has_at_least_three_near_neighbours_that_are_not_itself():
    for word in words.WORDS:
        near = words.neighbours(word)
        assert len(near) >= 3, (word, near)
        assert word not in near


def test_neighbours_differ_by_one_sound():
    near = words.neighbours("dog")
    assert {"dig", "log"} <= set(near)
    assert "cat" not in near


def test_spelling_is_turned_into_sounds():
    assert words.sounds("cat") == ("K", "A", "T")
    assert words.sounds("ship") == ("SH", "I", "P")
    assert words.sounds("duck") == ("D", "U", "K")
    assert words.sounds("bell") == ("B", "E", "L")
    assert words.sounds("the") == ("DH", "U")


def test_typical_child_sounds_are_accepted():
    assert ("W", "E", "D") in words.accepted_sounds("red")
    assert ("F", "I", "N") in words.accepted_sounds("thin")
    assert words.accepted_sounds("dog") == [("D", "O", "G")]


def test_a_neighbour_that_sounds_like_an_accepted_child_version_is_not_used_against_her():
    assert "wag" in words.neighbours("bag")
    assert "wag" not in words.neighbours("rag")


def test_same_sounding_and_child_spellings_are_accepted():
    assert {"red", "read", "wed"} <= words.accepted_spellings("red")
    assert {"two", "too"} <= words.accepted_spellings("to")
    assert "dig" not in words.accepted_spellings("dog")
