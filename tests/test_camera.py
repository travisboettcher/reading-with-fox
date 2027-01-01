"""Making a book with the camera: pages until it's done, trimming, and finding a page again."""

import io

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from reader import pictures, recognize
from reader.trim import outline_of, trim
from test_app import ME, _ttf, photo
from test_app import app as app  # the fixture


def scan(app, text, book=None, **query):
    app.finder.text = text
    query = {k: v for k, v in {"book": book, **query}.items() if v is not None}
    return app.ok("POST", "/api/scan", params=query, content=query.pop("content", None) or photo())


# ---- A book that isn't finished ----


def test_a_book_waits_until_its_done_before_it_goes_on_the_shelf(app):
    first = scan(app, "The dog ran.")
    book = first["book"]
    assert first["scanned"]["words"] == ["The", "dog", "ran."] and len(first["scanned"]["photo"]["places"]) == 3
    scan(app, "The end.", book)
    assert app.ok("GET", "/api/state")["books"] == []
    assert [p["words"][-1] for p in app.ok("GET", f"/api/drafts/{book}")] == ["ran.", "end."]
    app.ok("POST", f"/api/drafts/{book}/finish", json={"title": "Big Dog"})
    assert [(b["title"], b["pages"]) for b in app.ok("GET", "/api/state")["books"]] == [("Big Dog", 2)]


def test_a_finished_book_cant_be_changed_from_her_side(app):
    book = app.book("The dog ran.")
    page = app.ok("POST", f"/api/books/{book}/open")["pages"][0]["id"]
    assert app.web.post(f"/api/scan?book={book}", content=photo()).status_code == 409
    assert app.web.post(f"/api/scan?book={book}&instead={page}", content=photo()).status_code == 409
    assert app.web.delete(f"/api/drafts/{book}/pages/{page}").status_code == 409
    assert app.web.get(f"/api/drafts/{book}").status_code == 404


def test_a_page_can_be_taken_again_in_its_place(app):
    first = scan(app, "The bog ran.")
    book = first["book"]
    scan(app, "The end.", book)
    again = scan(app, "The dog ran.", book, instead=first["page"])
    assert again["page"] == first["page"]
    assert [p["words"][1] for p in app.ok("GET", f"/api/drafts/{book}")] == ["dog", "end."]


def test_a_page_of_another_book_cant_be_replaced(app):
    one, two = scan(app, "The dog ran."), scan(app, "The end.")
    assert app.web.post(f"/api/scan?book={one['book']}&instead={two['page']}", content=photo()).status_code == 404


def test_leaving_out_the_last_page_forgets_the_book(app):
    got = scan(app, "The dog ran.")
    app.ok("DELETE", f"/api/drafts/{got['book']}/pages/{got['page']}")
    assert app.web.get(f"/api/drafts/{got['book']}").status_code == 404
    assert list((app.store.folder / "pictures").iterdir()) == []


def test_a_grownup_can_finish_a_book_that_was_left(app):
    book = scan(app, "The dog ran.")["book"]
    assert not app.ok("GET", "/api/grownups", headers=ME)["books"][0]["ready"]
    app.ok("POST", f"/api/grownups/books/{book}/finish", headers=ME)
    assert len(app.ok("GET", "/api/state")["books"]) == 1


def test_books_from_before_this_was_kept_are_on_the_shelf(app):
    app.book("The dog ran.")
    app.store._db.execute("ALTER TABLE books DROP COLUMN ready")
    from reader.store import Store

    assert Store(app.store.folder).books()[0]["ready"]


# ---- The same page twice, and finding a page ----


def drawn(seed, size=(900, 600)):
    """A page with a picture of its own on it."""
    rng = np.random.default_rng(seed)
    page = Image.new("RGB", size, "#dfeee0")
    draw = ImageDraw.Draw(page)
    for _ in range(40):
        x, y, r = rng.integers(0, size[0]), rng.integers(0, size[1]), rng.integers(10, 50)
        draw.rectangle((x, y, x + r, y + r), fill=tuple(int(c) for c in rng.integers(0, 255, 3)), outline="black", width=3)
    return page


def jpeg(page):
    out = io.BytesIO()
    page.convert("RGB").save(out, "JPEG", quality=92)
    return out.getvalue()


def held(page, tilt=4, scale=0.8):
    """The page again, in another photo: smaller, tilted and darker."""
    w, h = page.size
    small = page.resize((int(w * scale), int(h * scale))).rotate(tilt, expand=True, fillcolor="#444")
    scene = Image.new("RGB", (w + 100, h + 100), "#444")
    scene.paste(small, (60, 40))
    return Image.eval(scene, lambda v: int(v * 0.8))


def test_the_camera_doesnt_add_the_page_it_just_took(app):
    book = scan(app, "The dog ran.", content=jpeg(drawn(1)))["book"]
    app.finder.text = "The dog ran."
    same = app.ok("POST", f"/api/scan?book={book}&by_itself=true", content=jpeg(held(drawn(1))))
    assert same["same"] and same["page"] is None
    # The same words under another picture are another page.
    assert app.ok("POST", f"/api/scan?book={book}&by_itself=true", content=jpeg(drawn(2)))["page"]
    # And a tap always counts.
    assert app.ok("POST", f"/api/scan?book={book}", content=jpeg(drawn(2)))["page"]
    assert len(app.ok("GET", f"/api/drafts/{book}")) == 3


def test_a_page_is_found_by_its_words(app):
    book = app.book("The dog ran up the hill.", "The cat sat in the sun.", "They had a nap.")
    pages = app.ok("POST", f"/api/books/{book}/open")["pages"]
    app.finder.text = "The cat sot in the sun."  # misread
    assert app.ok("POST", "/api/find", content=photo()) == {"book": book, "page": pages[1]["id"]}
    opened = app.ok("POST", f"/api/books/{book}/open?page={pages[1]['id']}")
    assert opened["start"] == 1


def test_pages_with_the_same_words_are_told_apart_by_their_pictures(app):
    app.finder.text = "Go, dog, go!"
    book = app.ok("POST", "/api/scan", content=jpeg(drawn(1)))["book"]
    second = app.ok("POST", f"/api/scan?book={book}", content=jpeg(drawn(2)))["page"]
    app.ok("POST", f"/api/drafts/{book}/finish", json={})
    for app.finder.text in ("Go, dog, go!", "Go", ""):
        assert app.ok("POST", "/api/find", content=jpeg(held(drawn(2))))["page"] == second


def test_a_page_she_hasnt_got_isnt_found(app):
    assert app.ok("POST", "/api/find", content=photo()) == {"book": None, "page": None}
    app.finder.text = "The dog ran up the hill."
    book = app.ok("POST", "/api/scan", content=jpeg(drawn(1)))["book"]
    app.ok("POST", f"/api/drafts/{book}/finish", json={})
    app.finder.text = "The duck swam on the lake."
    assert app.ok("POST", "/api/find", content=jpeg(drawn(3))) == {"book": None, "page": None}


def test_nothing_is_kept_from_looking(app):
    assert app.ok("POST", "/api/glance", content=photo())["words"]
    app.ok("POST", "/api/find", content=photo())
    assert list((app.store.folder / "pictures").iterdir()) == []


# ---- Trimming ----


@pytest.fixture(scope="module")
def page_and_words(tmp_path_factory):
    font = ImageFont.truetype(str(_ttf(tmp_path_factory.mktemp("font"))), 50)
    page = drawn(5, (1000, 640))
    ImageDraw.Draw(page).rectangle((60, 30, 800, 200), fill="#dfeee0")
    ImageDraw.Draw(page).text((80, 40), "The dog jumped over the", fill="black", font=font)
    ImageDraw.Draw(page).text((80, 110), "fence and ran home.", fill="black", font=font)
    return page, [[80, 50, 660, 50, 660, 100, 80, 100], [80, 120, 560, 120, 560, 170, 80, 170]]


def room(page, at=(300, 200), head=True):
    """The page in a room, with somebody's head behind its top edge."""
    rng = np.random.default_rng(2)
    scene = Image.fromarray(np.clip(rng.normal((70, 85, 120), 9, (1000, 1600, 3)), 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(scene)
    if head:
        draw.ellipse((620, 30, 900, 400), fill="#d9a987")
        draw.ellipse((610, 10, 910, 160), fill="#3a2a20")
    scene.paste(page, at)
    return scene


def bgr(image):
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def test_the_room_and_most_of_a_head_behind_the_book_are_cut_off(page_and_words):
    page, words = page_and_words
    shapes = [[n + (200 if i % 2 else 300) for i, n in enumerate(s)] for s in words]
    cut, x, y = trim(bgr(room(page)), shapes)
    assert 270 <= x <= 300 and 130 <= y <= 200
    assert 1000 <= cut.shape[1] <= 1060 and 640 <= cut.shape[0] <= 720


def test_a_photo_that_is_all_page_is_left_alone(page_and_words):
    page, words = page_and_words
    assert trim(bgr(page), words) is None


def test_without_words_nothing_is_cut(page_and_words):
    assert outline_of(bgr(room(page_and_words[0])), []) is None


def test_the_words_are_still_where_the_trimmed_photo_says(page_and_words):
    found, cut = pictures.WordFinder().read_page(jpeg(room(page_and_words[0])))
    assert found.text == "The dog jumped over the fence and ran home."
    trimmed = Image.open(io.BytesIO(cut))
    assert found.size == trimmed.size and trimmed.width < 1100
    xs, ys = found.words[0][1][::2], found.words[0][1][1::2]
    ink = np.asarray(trimmed.convert("L").crop((min(xs), min(ys), max(xs), max(ys))))
    assert ink.min() < 90 and min(ys) < 110


def test_trimming_can_be_undone(app, page_and_words):
    page = scan(app, "The dog ran.")["page"]
    before = app.web.get(f"/api/pages/{page}/picture").content
    app.finder.cut = photo((200, 100))
    assert app.ok("POST", f"/api/grownups/pages/{page}/trim", headers=ME)["trimmed"]
    row = app.ok("GET", "/api/grownups", headers=ME)["books"][0]["pages"][0]
    assert row["trimmed"] and row["text"] == "The dog ran."
    assert app.web.get(f"/api/pages/{page}/picture").content == app.finder.cut
    app.ok("POST", f"/api/grownups/pages/{page}/whole", headers=ME)
    assert app.web.get(f"/api/pages/{page}/picture").content == before
    assert app.web.post(f"/api/grownups/pages/{page}/whole", headers=ME).status_code == 404


def test_a_deleted_page_takes_its_whole_photo_with_it(app):
    app.finder.cut = photo((200, 100))
    got = scan(app, "The dog ran.")
    assert len(list((app.store.folder / "pictures").iterdir())) == 2
    app.ok("DELETE", f"/api/grownups/pages/{got['page']}", headers=ME)
    assert list((app.store.folder / "pictures").iterdir()) == []


def test_words_that_are_everywhere_dont_decide_a_page():
    pages = [{"text": "I see a red bird."}, {"text": "I see a blue horse."}, {"text": "I see a green frog."}]
    assert recognize.best_page("I see a blue horse", pages)[0] is pages[1]
    assert recognize.best_page("I see a", pages)[0] is None
