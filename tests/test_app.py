import base64
import io
import random
import threading
import time
import wave
from datetime import date, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from reader import pictures
from reader.ears import Ears, from_names
from reader.main import STATIC, create_app
from reader.speech import NoVoice, Voice
from reader.store import CLIP_DAYS, Store

LOUD = np.full(16000, 0.5, dtype=np.float32)
QUIET = np.zeros(16000, dtype=np.float32)
ME = {"X-authentik-username": "grownup"}


class Clock:
    def __init__(self):
        self.day = date(2027, 1, 4)

    def __call__(self):
        return self.day


class FakeMethod:
    label = "fake"
    text, score_is, sentence = "dog", 5.0, "The fox goed home."
    voice = True  # someone is talking in the recording

    def load(self):
        pass

    def hear(self, audio):
        return self

    def score(self, word):
        return self.score_is

    def anyone_talking(self, audio):
        return self.voice

    def transcribe(self, audio, like=""):
        self.like = like
        return self.sentence

    def word_times(self, audio):
        return [(w, 1.0 + i / 2) for i, w in enumerate(self.sentence.split())]


class FakeFinder:
    text, cut = "The dog jumped over the fence.", None

    def read(self, jpeg):
        # Each word in a box of its own, side by side.
        return pictures.Found((400, 300), [(w, [i * 10, 0, i * 10 + 9, 0, i * 10 + 9, 9, i * 10, 9]) for i, w in enumerate(self.text.split())])

    def read_page(self, jpeg):
        return self.read(jpeg), self.cut

    def glance(self, jpeg):
        return [[0, 0, 9, 0, 9, 9, 0, 9]] if self.text else []


def jane(text):
    """A voice that says a word every half second, for 0.4 seconds. The first is samples of 1000, the second of 2000…"""
    words, out = text.split(), io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(1000)
        w.writeframes(np.repeat(np.arange(1, len(words) + 1, dtype=np.int16) * 1000, 500).tobytes())
    return {"sound": base64.b64encode(out.getvalue()).decode(), "times": [[i / 2, i / 2 + 0.4] for i in range(len(words))]}


def samples(wav):
    with wave.open(io.BytesIO(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def photo(size=(400, 300), **save):
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, "JPEG", **save)
    return out.getvalue()


class App:
    def __init__(self, folder, ears=None, need_login=True):
        self.clock, self.method, self.finder = Clock(), FakeMethod(), FakeFinder()
        self.sound = LOUD
        self.store = Store(folder, today=self.clock)
        self.voice = Voice(folder / "speech", "http://voice", self.store.said_like, fetch=jane)
        self.ears = ears or Ears(self.method, 0.0, self.method, decode=lambda path: self.sound)
        self.ears.start().join()
        self.web = TestClient(create_app(self.store, self.voice, self.ears, self.finder, need_login, random.Random(1)))

    def ok(self, method, path, **kw):
        r = self.web.request(method, path, **kw)
        assert r.status_code == 200, r.text
        return r.json()

    def know(self, letters):
        for s in letters:
            self.store.correct_sound(s, True)

    def book(self, *texts):
        book = None
        for self.finder.text in texts:
            book = self.ok("POST", "/api/scan" + (f"?book={book}" if book else ""), content=photo())["book"]
        self.ok("POST", f"/api/drafts/{book}/finish", json={})
        return book

    def read(self, book, result="alone"):
        """Read a whole book, every word with this result."""
        o = self.ok("POST", f"/api/books/{book}/open")
        for p in o["pages"]:
            for a in p["ask"]:
                self.ok("POST", f"/api/reads/{o['read']}/try", json={"page": p["id"], "at": a["at"], "result": result})
        return self.ok("POST", f"/api/reads/{o['read']}/finish")


@pytest.fixture
def app(tmp_path):
    return App(tmp_path)


# ---- Books ----


def test_a_scanned_page_goes_on_the_shelf_and_asks_for_dog(app):
    app.know("dog")
    book = app.book("The dog jumped over the fence.")
    assert [b["id"] for b in app.ok("GET", "/api/state")["books"]] == [book]
    page = app.ok("POST", f"/api/books/{book}/open")["pages"][0]
    assert page["words"][1] == "dog"
    assert page["ask"] == [{"at": 1, "word": "dog", "parts": ["d", "o", "g"]}]
    r = app.web.get(f"/api/pages/{page['id']}/picture")
    assert r.headers["content-type"] == "image/jpeg"


def test_a_photo_loses_where_it_was_taken_and_is_made_smaller():
    exif = Image.Exif()
    exif[0x010F] = "A phone"
    clean = Image.open(io.BytesIO(pictures.tidy(photo((4000, 3000), exif=exif))))
    assert max(clean.size) == pictures.MAX_SIDE and not clean.getexif()


def test_something_that_isnt_a_photo_is_refused(app):
    assert app.web.post("/api/scan", content=b"hello").status_code == 422
    assert app.ok("GET", "/api/state")["books"] == []


def test_a_photo_without_words_is_only_kept_for_a_grownup_to_type(app):
    app.finder.text = ""
    assert app.ok("POST", "/api/scan", content=photo()) == {"book": None, "page": None, "text": "", "same": False}
    book = app.ok("POST", "/api/grownups/books", json={"title": "Big Dog"}, headers=ME)["book"]
    page = app.ok("POST", f"/api/grownups/scan?book={book}", content=photo(), headers=ME)["page"]
    assert app.ok("GET", "/api/state")["books"] == []
    app.ok("PUT", f"/api/grownups/pages/{page}", json={"text": "Oh no!"}, headers=ME)
    assert len(app.ok("GET", "/api/state")["books"]) == 1


def test_real_text_recognition_reads_a_page(tmp_path):
    font = ImageFont.truetype(str(_ttf(tmp_path)), 60)
    page = Image.new("RGB", (1200, 700), "#fdfbf5")
    draw = ImageDraw.Draw(page)
    draw.text((100, 420), "The dog jumped over", fill="black", font=font)
    draw.text((100, 510), "the fence.", fill="black", font=font)
    out = io.BytesIO()
    page.save(out, "JPEG")
    assert pictures.WordFinder().read(out.getvalue()).text == "The dog jumped over the fence."


def _ttf(folder):
    from fontTools.ttLib import TTFont

    font = TTFont(STATIC / "fonts/andika-latin-400-normal.woff2")
    font.flavor = None
    font.save(folder / "andika.ttf")
    return folder / "andika.ttf"


# ---- Reading ----


def test_reading_a_word_alone_earns_paint_and_waters_its_letters(app):
    app.know("dog")
    end = app.read(app.book("The dog jumped."))
    assert end == {"words": ["dog"], "gift": None, "level": 1, "level_up": False, "drops": 4}
    state = app.ok("GET", "/api/state")
    assert state["drops"] == 4 and state["level"]["tried"] == 1
    assert [s["stage"] for s in state["garden"] if s["id"] in "dog"] == [3, 3, 3]


def test_help_earns_the_same_paint_but_brings_the_word_back(app):
    app.know("dog")
    app.read(app.book("The dog jumped."), "together")
    assert app.store.drops() == 4
    assert app.store.her_words()["dog"] == {"word": "dog", "tried": 1, "alone": 0, "step": 0, "due": "2027-01-04"}
    assert [s["stage"] for s in app.store.garden() if s["id"] in "dog"] == [2, 2, 2]


def test_pressing_twice_counts_once(app):
    app.know("dog")
    o = app.ok("POST", f"/api/books/{app.book('The dog.')}/open")
    for _ in range(2):
        app.ok("POST", f"/api/reads/{o['read']}/try", json={"page": o["pages"][0]["id"], "at": 1, "result": "alone"})
        app.ok("POST", f"/api/reads/{o['read']}/finish")
    assert app.store.drops() == 4 and app.store.tried() == 1


def test_a_word_that_was_never_hers_cant_be_counted(app):
    o = app.ok("POST", f"/api/books/{app.book('The elephant.')}/open")
    for at in (1, 7, -1):
        r = app.web.post(f"/api/reads/{o['read']}/try", json={"page": o["pages"][0]["id"], "at": at, "result": "alone"})
        assert r.status_code == 404


def test_a_book_is_picked_up_where_she_stopped(app):
    book = app.book("One.", "Two.", "Three.")
    o = app.ok("POST", f"/api/books/{book}/open")
    app.ok("POST", f"/api/reads/{o['read']}/turn", json={"page": o["pages"][1]["id"]})
    again = app.ok("POST", f"/api/books/{book}/open")
    assert (again["read"], again["start"]) == (o["read"], 1)
    app.ok("POST", f"/api/reads/{o['read']}/finish")
    assert app.ok("POST", f"/api/books/{book}/open")["start"] == 0


def test_the_tenth_word_is_a_new_level(app):
    app.know("dogcatrun")
    book = app.book("dog cat run")
    app.store.save_settings(per_page=3)
    assert [app.read(book)["level_up"] for _ in range(4)] == [False, False, False, True]


def test_a_favourite_book_brings_a_surprise_once(app):
    book = app.book("Hello.")
    assert [app.read(book)["gift"] for _ in range(4)] == [None, None, "flowers", None]
    assert app.ok("GET", "/api/state")["look"]["hat"] == "flowers"


# ---- Listening ----


def listen(app, first="true"):
    app.know("dog")
    o = app.ok("POST", f"/api/books/{app.book('The dog.')}/open")
    page = o["pages"][0]["id"]
    heard = app.ok("POST", f"/api/reads/{o['read']}/listen?page={page}&at=1&first={first}", content=b"sound")
    return heard["verdict"], o["read"], page


def test_a_confident_match_is_a_yes(app):
    assert listen(app)[0] == "yes"
    assert app.store.unsure_clips() == []


def test_an_unsure_word_goes_to_the_grownup_whose_answer_corrects_the_record(app):
    app.method.score_is = -3.0
    verdict, read, page = listen(app)
    assert verdict == "unsure"
    app.ok("POST", f"/api/reads/{read}/try", json={"page": page, "at": 1, "result": "helped"})
    (clip,) = app.ok("GET", "/api/grownups", headers=ME)["clips"]
    assert app.web.get(f"/api/grownups/clips/{clip['id']}", headers=ME).content == b"sound"
    app.ok("POST", f"/api/grownups/clips/{clip['id']}", json={"got_it": True}, headers=ME)
    word = app.store.her_words()["dog"]
    assert (word["tried"], word["alone"]) == (1, 1)
    assert app.ok("GET", "/api/grownups", headers=ME)["clips"] == []


def test_a_second_try_marked_right_doesnt_count_as_reading_alone(app):
    app.method.score_is = -3.0
    _, read, page = listen(app, first="false")
    app.ok("POST", f"/api/reads/{read}/try", json={"page": page, "at": 1, "result": "together"})
    app.store.mark_clip(app.store.unsure_clips()[0]["id"], True)
    assert app.store.her_words()["dog"]["alone"] == 0


def test_silence_is_noticed_and_not_kept(app):
    app.sound = QUIET
    assert listen(app)[0] == "quiet"
    assert list(app.store.file("clips", "").iterdir()) == []


def test_without_a_listening_method_a_grownup_taps(tmp_path):
    app = App(tmp_path, ears=from_names("", "", 0.0))
    state = app.ok("GET", "/api/state")
    assert (state["checks_words"], state["writes_stories"]) == (False, False)
    assert app.web.post("/api/reads/x/listen?page=x&at=0&first=true", content=b"x").status_code == 503
    assert app.ok("POST", "/api/story/tell", content=b"sound")["text"] is None


def test_listening_methods_are_picked_by_name():
    assert from_names("sounds", "whisper-small.en", 0.0)._checker.key == "sounds"
    same = from_names("whisper-small.en", "whisper-small.en", 0.0)
    assert same._checker is same._writer
    with pytest.raises(ValueError, match="No listening method"):
        from_names("whisper", "", 0.0)


def test_single_words_are_deleted_after_30_days(app):
    app.method.score_is = -3.0
    listen(app)
    clip = app.store.file("clips", app.store.unsure_clips()[0]["id"])
    created = app.store.unsure_clips()[0]["created"]
    app.store.tidy(created + (CLIP_DAYS - 1) * 86400)
    assert clip.exists()
    app.store.tidy(created + CLIP_DAYS * 86400 + 1)
    assert not clip.exists() and app.store.unsure_clips() == []


# ---- The garden ----


def test_a_round_of_letters_earns_paint_once_a_day(app):
    cards = app.ok("GET", "/api/checks")
    assert [c["sound"] for c in cards] == ["s", "a", "t", "p", "i", "n"]
    earned = [app.ok("POST", "/api/checks", json={"sound": c["sound"], "right": True})["drops"] for c in cards]
    assert earned == [0, 0, 0, 0, 0, 3]
    assert app.ok("GET", "/api/checks") == []
    assert app.ok("POST", "/api/checks", json={"sound": "s", "right": True}) == {"drops": 0}
    assert app.store.garden()[0]["stage"] == 1
    app.clock.day += timedelta(days=1)
    assert len(app.ok("GET", "/api/checks")) == 6


def test_letters_checked_on_two_days_unlock_a_word(app):
    for _ in range(2):
        for c in app.ok("GET", "/api/checks"):
            app.ok("POST", "/api/checks", json={"sound": c["sound"], "right": True})
        app.clock.day += timedelta(days=1)
    page = app.ok("POST", f"/api/books/{app.book('The elephant had a nap.')}/open")["pages"][0]
    assert [a["word"] for a in page["ask"]] == ["nap"]


# ---- Her stories ----

DRAWING = {"lines": [{"colour": "yellow", "points": [1, 2, 3, 4]}], "friends": [{"kind": "fox", "x": 10, "y": 20}]}


def test_a_story_keeps_her_words_her_voice_and_her_spelling(app):
    app.know("fox")
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    assert told["text"] == "The fox goed home." and "goed" in app.method.like
    made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": told["text"], "voice": told["voice"]})
    assert made["spell"]["word"] == "fox" and not made["full"]
    app.ok("POST", f"/api/pages/{made['page']}/label", json={"text": "foks"})
    page = app.ok("POST", f"/api/books/{made['book']}/open")["pages"][0]
    assert page["words"] == ["The", "fox", "goed", "home."] and page["label"] == "foks" and page["voice"]
    assert page["drawing"] == DRAWING and [a["word"] for a in page["ask"]] == ["fox"]
    assert app.web.get(f"/api/pages/{made['page']}/voice").content == b"her voice"


def test_a_page_can_be_added_to_a_story_later(app):
    first = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": "The fox ran."})
    app.read(first["book"])
    assert app.ok("GET", f"/api/books/{first['book']}/drawings") == [DRAWING]
    app.ok("POST", "/api/story/pages", json={"book": first["book"], "drawing": DRAWING, "text": "The cat sat."})
    assert len(app.ok("POST", f"/api/books/{first['book']}/open")["pages"]) == 2
    assert app.web.get(f"/api/books/{app.book('Hi.')}/drawings").status_code == 404


def test_a_story_nobody_could_write_down_waits_for_a_grownup(app):
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": "wrong", "voice": told["voice"], "to_fix": True})
    assert made["spell"] is None
    assert app.ok("POST", f"/api/books/{made['book']}/open")["pages"][0]["words"] == []
    app.ok("PUT", f"/api/grownups/pages/{made['page']}", json={"text": "The fox runned."}, headers=ME)
    (book,) = app.ok("GET", "/api/grownups", headers=ME)["books"]
    assert (book["pages"][0]["text"], book["pages"][0]["to_fix"]) == ("The fox runned.", 0)


def test_a_story_holds_six_pages(app):
    book = None
    for _ in range(6):
        made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": "Hi.", "book": book})
        book = made["book"]
    assert made["full"]
    assert app.web.post("/api/story/pages", json={"drawing": DRAWING, "text": "Hi.", "book": book}).status_code == 409


def test_friends_she_hasnt_got_cant_be_drawn(app):
    r = app.web.post("/api/story/pages", json={"drawing": {"friends": [{"kind": "dragon", "x": 0, "y": 0}]}, "text": "Hi."})
    assert r.status_code == 409


def test_deleting_a_story_deletes_her_recording(app):
    told = app.ok("POST", "/api/story/tell", content=b"her voice")
    made = app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": "Hi.", "voice": told["voice"]})
    app.ok("DELETE", f"/api/grownups/books/{made['book']}", headers=ME)
    assert not app.store.file("voices", told["voice"]).exists()
    assert app.ok("GET", "/api/state")["books"] == []


def test_a_recording_she_said_again_over_is_cleared_away(app):
    told = [app.ok("POST", "/api/story/tell", content=b"x")["voice"] for _ in range(2)]
    app.ok("POST", "/api/story/pages", json={"drawing": DRAWING, "text": "Hi.", "voice": told[1]})
    now = app.store.file("voices", told[0]).stat().st_mtime
    app.store.tidy(now + 3600)
    assert app.store.file("voices", told[0]).exists()
    app.store.tidy(now + 100_000)
    assert [app.store.file("voices", v).exists() for v in told] == [False, True]


# ---- Paint ----


def test_paint_buys_a_friend_once(app):
    assert app.web.post("/api/shop/snail").json()["detail"] == "Read some more to get more paint!"
    app.store._earn(5, "test")
    app.ok("POST", "/api/shop/snail")
    app.ok("POST", "/api/shop/snail")
    state = app.ok("GET", "/api/state")
    assert state["drops"] == 1 and state["friends"] == ["fox", "cat", "snail"]


def test_things_can_be_worn_and_taken_off(app):
    app.store._earn(20, "test")
    app.ok("POST", "/api/shop/beret")
    assert app.ok("GET", "/api/state")["look"]["hat"] == "beret"
    app.ok("POST", "/api/shop/none-hat")
    state = app.ok("GET", "/api/state")
    assert state["look"]["hat"] == "none-hat" and state["drops"] == 12


def test_the_crown_waits_for_level_5_and_the_surprise_cant_be_bought(app):
    app.store._earn(50, "test")
    assert [app.web.post(f"/api/shop/{i}").status_code for i in ("crown", "flowers", "yacht")] == [409, 409, 404]


# ---- The voice ----


def test_speech_is_made_once_and_kept(app):
    said = app.ok("POST", "/api/say", json={"text": "The  dog"})
    assert said["times"] == [0, 0.5]
    assert app.web.get(f"/{said['sound']}").content == base64.b64decode(jane("The dog")["sound"])
    app.voice._fetch = None
    assert app.ok("POST", "/api/say", json={"text": "The dog"}) == said


def test_no_voice_is_a_503_so_the_browser_can_speak(tmp_path):
    def broken(text):
        raise OSError

    for voice in (Voice(tmp_path, ""), Voice(tmp_path, "http://x", fetch=broken), Voice(tmp_path, "http://x", fetch=lambda t: {})):
        with pytest.raises(NoVoice):
            voice.say("Hello")


def test_part_of_a_page_is_cut_from_the_whole_of_it(app):
    asked = []
    app.voice._fetch = lambda text: asked.append(text) or jane(text)
    said = app.ok("POST", "/api/say", json={"text": "We like red hats", "start": 1, "stop": 3})
    assert asked == ["We like red hats"]  # the voice needs the whole sentence to know how to say it
    # From just after halfway through the gap before "like" to halfway through the gap after "red".
    assert said["times"] == [0, 0.481]
    sound = samples(app.web.get(f"/{said['sound']}").content)
    assert len(sound) == 931 and set(sound[10:475]) == {2000} and set(sound[490:-10]) == {3000}
    assert sound[0] == sound[-1] == 0  # faded, so it doesn't click
    app.ok("POST", "/api/say", json={"text": "We like red hats", "start": 2})
    assert len(asked) == 1


def test_a_single_word_is_said_on_its_own(app):
    asked = []
    app.voice._fetch = lambda text: asked.append(text) or jane(text)
    app.ok("POST", "/api/say", json={"text": "We like red hats", "start": 3})
    assert asked == ["hats"]


def test_getting_pages_ready_lets_her_go_first(app):
    asked = []

    def slow(text):
        if text == "One.":
            her.start()
            while not app.voice._waiting:
                time.sleep(0.001)
        asked.append(text)
        return jane(text)

    app.voice._fetch = slow
    her = threading.Thread(target=app.voice.say_now, args=("Hello!",))
    app.voice.get_ready(["One.", "Two."])
    her.join()
    assert asked == ["One.", "Hello!", "Two."]


def test_a_part_that_isnt_there_is_refused(app):
    for part in ({"start": 2}, {"start": 1, "stop": 1}):
        assert app.web.post("/api/say", json={"text": "The dog", **part}).status_code == 422


def test_the_voice_gets_a_spelling_it_says_right(app):
    asked = []
    app.voice._fetch = lambda text: asked.append(text) or jane(text)
    app.store.say_like("siobhan", "Shivawn")
    app.voice.say("“Hello there, Siobhan!” said Siobhan’s dad.")
    assert asked == ["“Hello there, Shivawn!” said Shivawn’s dad."]


def test_a_grown_up_can_correct_a_word_and_its_pages_are_made_ready(app):
    app.book("Meet Siobhan.", "The end.")
    asked = []
    app.voice._fetch = lambda text: asked.append(text) or jane(text)
    app.ok("PUT", "/api/grownups/said", json={"word": "Siobhan!", "like": "shivawn"}, headers=ME)
    assert asked == ["Meet Shivawn."]
    assert app.ok("GET", "/api/grownups", headers=ME)["said_like"] == [{"word": "siobhan", "like": "shivawn"}]
    app.ok("DELETE", "/api/grownups/said/Siobhan", headers=ME)
    app.voice.say("Meet Siobhan.")
    assert app.web.delete("/api/grownups/said/siobhan", headers=ME).status_code == 404
    for bad in ({"word": "two words", "like": "x"}, {"word": "!", "like": "x"}, {"word": "x", "like": "two words"}):
        assert app.web.put("/api/grownups/said", json=bad, headers=ME).status_code == 422


def test_a_new_page_is_made_ready_to_hear(app):
    app.book("The dog jumped.")
    app.voice._fetch = None
    app.voice.say("The dog jumped.")


def test_old_speech_is_forgotten(app):
    app.voice.say("The dog")
    app.voice.tidy()
    assert len(list(app.voice.folder.iterdir())) == 2
    app.voice.tidy(now=4e9)
    assert list(app.voice.folder.iterdir()) == []


# ---- Grown-ups, and who may do what ----


def test_the_grownups_side_needs_a_sign_in(app):
    for method, path in (("GET", "/grownups"), ("GET", "/api/grownups"), ("PUT", "/api/grownups/settings"), ("GET", "//grownups")):
        r = app.web.request(method, "http://testserver" + path, json={})
        assert r.status_code in (403, 404), path
    assert app.web.get("/grownups.html").status_code in (403, 404)
    assert app.web.get("/grownups", headers=ME).status_code == 200


def test_changes_from_other_sites_are_refused(app):
    assert app.web.post("/api/shop/beret", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


def test_a_grownup_scans_a_book_and_fixes_a_word(app):
    book = app.ok("POST", "/api/grownups/books", json={"title": "Big Dog"}, headers=ME)["book"]
    assert app.ok("GET", "/api/state")["books"] == []  # nothing in it yet
    app.finder.text = "The d0g ran."
    page = app.ok("POST", f"/api/grownups/scan?book={book}", content=photo(), headers=ME)["page"]
    app.ok("PUT", f"/api/grownups/pages/{page}", json={"text": "The dog ran."}, headers=ME)
    app.know("dog")
    o = app.ok("POST", f"/api/books/{book}/open")
    assert o["title"] == "Big Dog" and o["pages"][0]["ask"][0]["word"] == "dog"
    picture = app.store.file("pictures", page)
    app.ok("DELETE", f"/api/grownups/pages/{page}", headers=ME)
    assert not picture.exists()


def test_letter_sounds_can_be_recorded_and_removed(app):
    assert app.web.get("/api/sounds/sh").status_code == 404
    app.ok("POST", "/api/grownups/sounds/sh/recording", content=b"shhh", headers=ME)
    assert app.web.get("/api/sounds/sh").content == b"shhh"
    assert next(s for s in app.ok("GET", "/api/state")["garden"] if s["id"] == "sh")["recorded"]
    app.ok("DELETE", "/api/grownups/sounds/sh/recording", headers=ME)
    assert app.web.get("/api/sounds/sh").status_code == 404
    assert app.web.post("/api/grownups/sounds/..%2Freader.db/recording", content=b"x", headers=ME).status_code == 400


def test_settings(app):
    app.ok("PUT", "/api/grownups/settings", json={"per_page": 2}, headers=ME)
    app.ok("PUT", "/api/grownups/settings", json={"her_voice": False}, headers=ME)
    s = app.ok("GET", "/api/grownups", headers=ME)["settings"]
    assert (s["per_page"], s["her_voice"]) == (2, False)
    assert app.web.put("/api/grownups/settings", json={"per_page": 9}, headers=ME).status_code == 422


def test_everything_survives_a_restart(tmp_path):
    App(tmp_path).store.correct_sound("d", True)
    assert App(tmp_path).store.known_sounds() == {"d"}


def test_an_encoded_slash_cant_reach_the_grownups_pages(app):
    # A reverse proxy may not see /api%2Fgrownups as a grown-ups address, so it would skip the sign-in.
    for path in ("/api%2Fgrownups", "/api%2fgrownups", "/%2Fgrownups", "/api/grownups%5Cx"):
        assert app.web.get(path, headers=ME).status_code == 400, path
