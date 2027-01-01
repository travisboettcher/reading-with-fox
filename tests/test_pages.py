"""Reading a page's photo: the order of its words, where each one is, and what a correction does to that."""

import io
import time
from math import cos, pi, sin

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from listening import listeners
from reader import pictures
from reader.layout import Piece, reading_order
from reader.ears import talking
from reader.places import place
from reader.speech import her_times
from reader.store import Store
from test_app import DRAWING, ME, STATIC, _ttf, photo
from test_app import app as app  # the fixture

SPREAD, SINGLE = (1800, 1000), (800, 1000)


def piece(text, x, y, w=300, size=60, tilt=0.0):
    drop = w * tilt
    return Piece([(t, []) for t in text.split()], [[x, y], [x + w, y + drop], [x + w, y + drop + size], [x, y + size]])


def order(photo_size, *pieces):
    return " ".join(w for w, _ in reading_order(list(pieces), photo_size))


def test_lines_are_read_down_the_page_without_the_page_number():
    found = [piece("jumped over", 400, 12), piece("The dog", 50, 10), piece("the fence.", 50, 90), piece("14", 700, 900, 40)]
    assert order(SINGLE, *found) == "The dog jumped over the fence."


def test_a_number_that_starts_the_story_is_kept():
    assert order(SINGLE, piece("10", 50, 10, 60), piece("little ducks", 130, 12)) == "10 little ducks"


def test_a_tilted_line_isnt_mixed_with_the_next():
    found = [piece("the long walk is over.", 130, 90, 700, tilt=0.12), piece("So then, my old friend,", 50, 0, 700, tilt=0.12)]
    assert order(SINGLE, *found) == "So then, my old friend, the long walk is over."


def test_the_left_page_comes_before_the_right():
    found = [piece("TOO WET", 300, 40), piece("IN THE", 390, 620), piece("Did the", 1100, 200), piece("BOAT!", 430, 740), piece("We swam", 1120, 800)]
    assert order(SPREAD, *found) == "TOO WET IN THE BOAT! Did the We swam"


def test_story_at_the_top_and_bottom_of_both_pages_stays_on_its_page():
    found = [piece("One", 200, 50), piece("two", 200, 800), piece("three", 1200, 50), piece("four", 1200, 800)]
    assert order(SPREAD, *found) == "One two three four"


def test_what_the_characters_say_side_by_side_comes_after_the_story():
    found = [piece("The sun is low.", 200, 50, size=62), piece("Hey, Goat!", 600, 500, 270, 53), piece("We can nap!", 1100, 60, size=62), piece("Hey, Duck!", 1000, 505, 270, 53)]
    assert order(SPREAD, *found) == "The sun is low. We can nap! Hey, Goat! Hey, Duck!"


def test_speech_side_by_side_is_seen_on_a_tilted_photo_too():
    found = [piece("The sun is low.", 200, 50, size=62, tilt=0.07), piece("Hey, Goat!", 600, 500, 270, 53, tilt=0.07), piece("We can nap!", 1100, 113, size=62, tilt=0.07), piece("Hey, Duck!", 1000, 528, 270, 53, tilt=0.07)]
    assert order(SPREAD, *found) == "The sun is low. We can nap! Hey, Goat! Hey, Duck!"


def test_a_line_across_a_wide_page_isnt_cut_in_two():
    found = [piece("The big red", 200, 50, 680), piece("dog ran", 905, 50, 500), piece("all the way", 200, 130, 680), piece("home.", 905, 130, 200)]
    assert order(SPREAD, *found) == "The big red dog ran all the way home."


def test_tiny_words_in_the_drawing_are_left_out():
    assert order(SPREAD, piece("You can paint a kite", 200, 50), piece("RED", 780, 490, 30, 15)) == "You can paint a kite"


# ---- Real reading, on pages drawn here ----


@pytest.fixture(scope="module")
def finder():
    return pictures.WordFinder()


def jpeg(page):
    out = io.BytesIO()
    page.save(out, "JPEG")
    return out.getvalue()


def on_an_arc(page, font, text, centre, radius, hill=True):
    """Draw text letter by letter around a circle: over a hill, or along a dip."""
    total = sum(font.getlength(c) for c in text) / radius
    at = -total / 2
    for c in text:
        half = font.getlength(c) / radius / 2
        at += half
        tile = Image.new("L", (200, 200))
        ImageDraw.Draw(tile).text((100, 100), c, fill=255, font=font, anchor="ms")
        turned = tile.rotate((-at if hill else at) * 180 / pi, resample=Image.Resampling.BICUBIC, center=(100, 100))
        x, y = centre[0] + radius * sin(at), centre[1] + (-radius if hill else radius) * cos(at)
        page.paste("black", (round(x - 100), round(y - 100)), turned)
        at += half


@pytest.mark.parametrize("hill", [True, False])
def test_words_along_a_curve_are_read_and_found(finder, tmp_path, hill):
    font = ImageFont.truetype(str(_ttf(tmp_path)), 60)
    page = Image.new("RGB", (1000, 1000), "#fdfbf5")
    on_an_arc(page, font, "Will you get winter mittens?", (500, 620 if hill else 300), 400, hill)
    ImageDraw.Draw(page).text((250, 850), "It's snowing today!", fill="black", font=font)
    found = finder.read(jpeg(page))
    assert found.text == "Will you get winter mittens? It's snowing today!"
    shapes = dict(found.words)
    # The middle word sits at the top of the hill or the bottom of the dip, and the ends are to the sides.
    xs = {w: sum(s[::2]) / len(s[::2]) for w, s in shapes.items()}
    assert xs["Will"] < xs["you"] < xs["get"] < xs["winter"] < xs["mittens?"]
    assert abs(sum(shapes["get"][1::2]) / len(shapes["get"][1::2]) - (200 if hill else 690)) < 60


def test_each_word_is_found_where_it_is(finder, tmp_path):
    font = ImageFont.truetype(str(_ttf(tmp_path)), 60)
    page = Image.new("RGB", (1000, 600), "#fdfbf5")
    ImageDraw.Draw(page).text((100, 200), "The dog ran home.", fill="black", font=font)
    for word, shape in finder.read(jpeg(page)).words:
        before = "The dog ran home.".split(word)[0]
        left, right = 100 + font.getlength(before), 100 + font.getlength(before + word)
        assert abs(min(shape[::2]) - left) < 25 and abs(max(shape[::2]) - right) < 25, word


def test_an_empty_page_has_no_words(finder):
    assert finder.read(jpeg(Image.new("RGB", (800, 600), "white"))).words == []


# ---- After a correction ----


def places(corrected, read):
    """Which of the words read on the photo each corrected word lights up."""
    found = [(w, [i]) for i, w in enumerate(read.split())]
    return [p and [shape[0] for shape in p] for p in place(corrected.split(), found)]


def test_a_misread_word_keeps_its_place():
    assert places("The dog ran.", "The d0q ran.") == [[0], [1], [2]]


def test_words_taken_out_dont_move_the_others():
    assert places("paint a kite there", "paint a RED kite there") == [[0], [1], [3], [4]]


def test_added_words_have_no_place():
    assert places("SPLASH! Did the red boat float? Go!", "SPLASH! float? Go!") == [[0], None, None, None, None, [1], [2]]


def test_a_sentence_moved_by_the_correction_is_still_found():
    assert places("then friend it is over. Good night!", "then friend Good night! it is over.") == [[0], [1], [4], [5], [6], [2], [3]]


def test_words_run_together_or_split_are_shared_out():
    assert places("the big dog ran", "the bigdog ran") == [[0], [1], [1], [2]]
    assert places("the rabbit ran", "the rab bit ran") == [[0], [1, 2], [3]]


def test_an_open_book_says_where_its_words_are(app):
    book = app.book("The d0g ran.")
    page = app.ok("GET", "/api/grownups", headers=ME)["books"][0]["pages"][0]["id"]
    app.ok("PUT", f"/api/grownups/pages/{page}", json={"text": "The big dog ran."}, headers=ME)
    shown = app.ok("POST", f"/api/books/{book}/open")["pages"][0]["photo"]
    assert shown["size"] == [400, 300]
    assert [p and p[0][0] for p in shown["places"]] == [0, None, None, 20]


def test_reading_the_photo_again_offers_the_words_without_saving_them(app):
    app.book("The d0g ran.")
    page = app.ok("GET", "/api/grownups", headers=ME)["books"][0]["pages"][0]["id"]
    app.finder.text = "The dog ran."
    assert app.ok("POST", f"/api/grownups/pages/{page}/look", headers=ME) == {"text": "The dog ran."}
    assert app.store.page(page)["text"] == "The d0g ran."
    assert app.web.post(f"/api/grownups/pages/{page}/look").status_code == 403


def test_a_library_from_before_places_were_kept_still_opens(tmp_path, app):
    old = tmp_path / "old"
    store = Store(old)
    page = store.add_page(store.add_book("book"), "The dog ran.", picture=photo())
    store._db.execute("ALTER TABLE pages DROP COLUMN found")
    store._db.execute("ALTER TABLE pages DROP COLUMN heard")
    store._db.close()
    store = Store(old)
    assert store.unread_photos() == [page]
    store.save_found(page, {"size": [4, 3], "words": []})
    assert store.unread_photos() == [] and store.page(page)["text"] == "The dog ran."


# ---- Her own voice ----


def test_her_words_light_up_as_she_says_them():
    heard = {"words": [["The", 1.0], ["fox", 1.4], ["goed", 2.0], ["home.", 2.5]], "start": 0.9, "end": 3.0}
    assert her_times("The fox goed home.".split(), heard) == [1.0, 1.4, 2.0, 2.5]
    # A grown-up put in a word that wasn't heard: it shares the time of the one before it.
    times = her_times("The fox quickly goed home.".split(), heard)
    assert times[:2] == [1.0, 1.4] and 1.4 < times[2] < 2.0 and times[3:] == [2.0, 2.5]


def test_words_typed_by_a_grownup_share_out_the_time_she_talks():
    times = her_times("The fox ran.".split(), {"words": [], "start": 1.0, "end": 2.3})
    assert times[0] == 1.0 and times == sorted(times) and times[-1] < 2.3


def test_when_she_starts_and_stops_talking():
    audio = np.zeros(16000 * 3, dtype=np.float32)
    audio[16000:32000] = 0.4
    assert talking(audio) == (1.0, 2.0)


def test_her_story_says_when_each_word_comes_even_after_a_correction(app):
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": told["text"], "voice": told["voice"]})
    assert app.ok("POST", f"/api/books/{made['book']}/open")["pages"][0]["times"] == [1.0, 1.5, 2.0, 2.5]
    app.ok("PUT", f"/api/grownups/pages/{made['page']}", json={"text": "A fox goed home."}, headers=ME)
    assert app.ok("POST", f"/api/books/{made['book']}/open")["pages"][0]["times"][1:] == [1.5, 2.0, 2.5]


def test_older_pages_are_caught_up_when_the_app_starts(app):
    book = app.book("The dog ran.")
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    story = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": told["text"], "voice": told["voice"]})["book"]
    app.store._run("UPDATE pages SET found = NULL, heard = NULL")
    assert app.ok("POST", f"/api/books/{book}/open")["pages"][0]["photo"] is None
    with app.web:
        for _ in range(200):
            if not app.store.unread_photos() and not app.store.untimed_stories():
                break
            time.sleep(0.02)
    assert app.ok("POST", f"/api/books/{book}/open")["pages"][0]["photo"]["places"][0]
    assert app.ok("POST", f"/api/books/{story}/open")["pages"][0]["times"] == [1.0, 1.5, 2.0, 2.5]


def test_only_what_the_writer_wrote_becomes_her_words(app):
    # The timed pass can hear things differently, and must never change what's on her page.
    app.method.word_times = lambda audio: [("The", 1.0), ("fox", 1.5), ("ends.", 2.0)]
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    assert told["text"] == "The fox goed home."
    made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": told["text"], "voice": told["voice"]})
    page = app.ok("POST", f"/api/books/{made['book']}/open")["pages"][0]
    assert page["words"] == ["The", "fox", "goed", "home."] and page["times"][:2] == [1.0, 1.5]


def test_times_that_come_after_the_page_is_saved_are_kept(app):
    voice = app.ok("POST", "/api/story/tell", content=b"her voice")["voice"]
    page = app.store.add_page(app.store.add_book("story"), "The fox.", drawing=DRAWING, voice=voice)
    assert app.store.save_heard(voice, {"words": [["The", 1.0]], "start": 1.0, "end": 2.0})
    assert app.store.page(page)["heard"]["words"] == [["The", 1.0]]


def test_noise_never_becomes_a_story(app):
    app.method.voice = False
    assert app.ok("POST", "/api/story/tell", content=b"a cough")["text"] == ""


def test_the_real_detector_hears_nobody_in_noise():
    rng = np.random.default_rng(1)
    brown = np.cumsum(rng.normal(size=32000))
    brown = (0.3 * (brown - brown.mean()) / np.abs(brown).max()).astype("float32")
    whisper = listeners.Whisper("small.en")  # its models aren't needed for this
    assert not whisper.anyone_talking(brown)
    assert not whisper.anyone_talking(rng.normal(0, 0.05, 32000).astype("float32"))
