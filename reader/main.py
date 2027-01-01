"""The reading app. Her side is open to the home network; everything under /api/grownups and /grownups needs a grown-up's sign-in."""

import asyncio
import contextlib
import logging
import os
import random
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from reader import ears as ears_module
from reader import phonics, pictures, recognize, stories
from reader.ears import Ears
from reader.places import place
from reader.speech import NoVoice, Voice, her_times, plain
from reader.store import CLIP_DAYS, FREE, MAX_STORY_PAGES, SHOP, Missing, NotAllowed, Store, new_id

log = logging.getLogger("reader")
STATIC = Path(__file__).parent.parent / "static"
MAX_AUDIO, MAX_PHOTO = 5_000_000, 25_000_000
_AUDIO_TYPES = {b"\x1aE\xdf\xa3": "audio/webm", b"OggS": "audio/ogg"}

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Point = Annotated[int, Field(ge=-400, le=1400)]


class Say(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    # Only these words are heard, said the way they are in the whole text.
    start: Annotated[int, Field(ge=0)] = 0
    stop: Annotated[int, Field(ge=1)] | None = None


class SaidLike(BaseModel):
    word: Short
    like: Annotated[str, StringConstraints(strip_whitespace=True, pattern="^[A-Za-z][A-Za-z'’-]{0,29}$")]


class Check(BaseModel):
    sound: str
    right: bool


class Turn(BaseModel):
    page: str


class Try(BaseModel):
    page: str
    at: int
    result: Literal["alone", "helped", "together"]


class Line(BaseModel):
    colour: Annotated[str, StringConstraints(pattern="^[a-z]{3,10}$")]
    points: Annotated[list[Point], Field(max_length=6000)]  # x, y, x, y…


class Friend(BaseModel):
    kind: Literal["fox", "cat", "snail", "frog", "rocket", "dragon"]
    x: Point
    y: Point


class Drawing(BaseModel):
    lines: Annotated[list[Line], Field(max_length=1500)] = []
    friends: Annotated[list[Friend], Field(max_length=8)] = []


class StoryPage(BaseModel):
    book: str | None = None
    drawing: Drawing
    text: Text = ""
    voice: Annotated[str, StringConstraints(pattern="^[0-9a-f]{32}$")] | None = None
    to_fix: bool = False


class Label(BaseModel):
    text: Annotated[str, StringConstraints(pattern="^[a-z]{1,12}$")]


class Fix(BaseModel):
    text: Text


class Title(BaseModel):
    title: Short


class Finished(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""


class Known(BaseModel):
    known: bool


class Mark(BaseModel):
    got_it: bool


class Settings(BaseModel):
    per_page: Annotated[int, Field(ge=1, le=3)] | None = None
    her_voice: bool | None = None


async def body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "That's too big")
    if not data:
        raise HTTPException(422, "Nothing arrived")
    return bytes(data)


async def audio_body(request: Request) -> bytes:
    return await body(request, MAX_AUDIO)


async def photo_body(request: Request) -> bytes:
    return await body(request, MAX_PHOTO)


Audio = Annotated[bytes, Depends(audio_body)]
Photo = Annotated[bytes, Depends(photo_body)]


def sound_file(path: Path) -> FileResponse:
    if not path.is_file():
        raise Missing
    with path.open("rb") as f:
        kind = _AUDIO_TYPES.get(f.read(4), "audio/mp4")
    return FileResponse(path, media_type=kind)


def create_app(store: Store, voice: Voice, ears: Ears, finder: pictures.WordFinder, need_login: bool = True, rng=random) -> FastAPI:
    told: dict[str, dict] = {}  # what was heard in a story recording, until its page is saved

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async def tidy():
            while True:
                await asyncio.to_thread(store.tidy)
                await asyncio.to_thread(voice.tidy)
                await asyncio.sleep(6 * 3600)

        def find_words():
            for page in store.unread_photos():
                try:
                    look_again(page)
                except Exception:
                    log.exception("Couldn't find the words on an older page")

        def time_stories():
            loading.join()
            for page in [] if ears.cant_write_yet else store.untimed_stories():
                time_story(page["voice"])

        loading = ears.start()
        tasks = [asyncio.create_task(tidy()), *(asyncio.create_task(asyncio.to_thread(f)) for f in (find_words, time_stories))]
        yield
        for task in tasks:
            task.cancel()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def time_story(voice_id: str) -> None:
        """Work out when she says each word, for whichever comes first: her page being saved, or this."""
        if ears.cant_write_yet:
            return  # the next start of the app catches up
        try:
            heard = ears.times(str(store.file("voices", voice_id)))
        except Exception:
            log.exception("Couldn't work out when she says each word of a story")
            return
        told[voice_id] = heard  # before looking for her page, so a page saved at this moment finds it
        if store.save_heard(voice_id, heard):
            told.pop(voice_id, None)
        while len(told) > 50:
            told.pop(next(iter(told)))

    def look_again(page: str) -> pictures.Found:
        """Read a page's photo again. Its words stay as they are; only where they are on the photo is updated."""
        row = store.page(page)
        if not row["picture"]:
            raise Missing
        found = finder.read(store.file("pictures", row["picture"]).read_bytes())
        store.save_found(page, asdict(found))
        return found

    @app.middleware("http")
    async def careful(request: Request, call_next):
        path = request.url.path
        # Her side has no login, so refuse changes sent by some other site open in the same browser.
        if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return JSONResponse({"detail": "Refused: sent from another site"}, 403)
        # A reverse proxy may pick the route before a slash written as %2F is decoded, so such a path would skip the sign-in below.
        if any(code in request.scope.get("raw_path", b"").lower() for code in (b"%2f", b"%5c")):
            return JSONResponse({"detail": "Refused: encoded slash in the address"}, 400)
        # The reverse proxy asks for a sign-in on these paths and adds the name. Without it, the request came some other way.
        if need_login and path.startswith(("/grownups", "/api/grownups")) and not request.headers.get("x-authentik-username"):
            return JSONResponse({"detail": "Grown-ups only: sign in first"}, 403)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store" if path.startswith("/api") else "no-cache")
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(Missing)
    async def missing(request, e):
        return JSONResponse({"detail": "That isn't here any more"}, 404)

    @app.exception_handler(NotAllowed)
    async def not_allowed(request, e):
        return JSONResponse({"detail": str(e)}, 409)

    @app.exception_handler(pictures.NotAPicture)
    async def not_a_picture(request, e):
        return JSONResponse({"detail": "That photo couldn't be opened. Try taking it again."}, 422)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    # ---- Her side ----

    def book_card(b: dict) -> dict:
        cover = next((p for p in b["pages"] if p["picture"] or p["drawing"]), None)
        return {
            "id": b["id"], "kind": b["kind"], "title": b["title"], "pages": len(b["pages"]),
            "cover": cover and {"page": cover["id"], "drawing": cover["drawing"], "picture": store.picture_version(cover)},
        }  # fmt: skip

    @app.get("/api/state")
    def state():
        settings = store.settings()
        recorded = store.recorded_sounds()
        return {
            "level": store.level(), "drops": store.drops(), "owned": store.owned(), "friends": store.friends(), "shop": SHOP,
            "look": {k: settings[k] for k in ("coat", "hat", "extra")},
            "books": [book_card(b) for b in store.books() if b["ready"] and any(p["text"] or p["voice"] for p in b["pages"])],
            "garden": [{"id": s["id"], "stage": s["stage"], "like": phonics.LIKE[s["id"]], "recorded": recorded.get(s["id"])} for s in store.garden()],
            "due": store.due_sounds(), "checks_words": ears.checks_words, "writes_stories": ears.writes_stories,
            "her_voice": settings["her_voice"], "story_pages": MAX_STORY_PAGES,
        }  # fmt: skip

    @app.post("/api/say")
    def say(it: Say):
        try:
            said = voice.say_now(it.text, it.start, it.stop)
        except NoVoice:
            raise HTTPException(503, "The voice isn't running") from None
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return {"sound": f"api/speech/{said['key']}", "times": said["times"]}

    @app.get("/api/speech/{key}")
    def speech(key: str):
        if len(key) != 32 or not key.isalnum() or not voice.path(key).is_file():
            raise Missing
        return FileResponse(voice.path(key), media_type="audio/wav", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/sounds/{sound}")
    def letter_sound(sound: str):
        if sound not in phonics.LIKE:
            raise Missing
        return sound_file(store.file("sounds", sound))

    @app.get("/api/checks")
    def checks():
        return [
            {"sound": s, "like": phonics.LIKE[s], "at_end": s in phonics.AT_END, "choices": phonics.choices(s, rng.shuffle)}
            for s in store.due_sounds()
        ]

    @app.post("/api/checks")
    def answer(it: Check):
        if it.sound not in phonics.LIKE:
            raise Missing
        return {"drops": store.check_sound(it.sound, it.right)}

    def on_photo(page: dict) -> dict | None:
        """Where each of the page's words is on its photo."""
        found = page["found"]
        return found and {"size": found["size"], "places": place(page["text"].split(), found["words"])}

    def scanned_page(p: dict) -> dict:
        return {"id": p["id"], "words": p["text"].split(), "photo": on_photo(p), "picture": store.picture_version(p)}

    def add_scan(book: str, photo: bytes, found: pictures.Found, cut: bytes | None) -> str:
        page = store.add_page(book, found.text, picture=cut or photo, found=asdict(found))
        if cut:
            store.whole(page).write_bytes(photo)
        return page

    def same_as_last(book: str, photo: bytes, text: str) -> bool:
        """Is this the page that was photographed just before?"""
        pages = [p for p in store.pages(book) if p["picture"]]
        if not pages or not recognize.same_words(text, pages[-1]["text"]):
            return False
        return recognize.same_picture(recognize.details(photo), recognize.details_of(store.picture(pages[-1]["picture"]))) >= recognize.ALIKE

    @app.post("/api/glance")
    def glance(photo: Photo):
        """Are there words in front of the camera, and where? Nothing is kept."""
        return {"words": finder.glance(pictures.tidy(photo))}

    @app.post("/api/scan")
    def scan_page(photo: Photo, later: BackgroundTasks, book: str | None = None, instead: str | None = None, by_itself: bool = False):
        """A page for a book that's being made. `instead`: the page this photo replaces. `by_itself`: the camera took it without a tap,
        so it may be the same page again."""
        if book and (store.book(book)["kind"] != "book" or store.book(book)["ready"]):
            raise NotAllowed("That book is finished. A grown-up can add pages on the grown-ups page.")
        if instead and store.draft_page(instead)["book"] != book:
            raise Missing
        jpeg = pictures.tidy(photo)
        found, cut = finder.read_page(jpeg)
        text, page = found.text, instead
        if not text:
            return {"book": book, "page": None, "text": "", "same": False}
        if instead:
            store.retake_page(instead, text, cut or jpeg, asdict(found))
            if cut:
                store.whole(instead).write_bytes(jpeg)
        else:
            if by_itself and book and same_as_last(book, cut or jpeg, text):
                return {"book": book, "page": None, "text": text, "same": True}
            book = book or store.add_book("book", ready=False)
            page = add_scan(book, jpeg, found, cut)
        later.add_task(voice.get_ready, [text])
        return {"book": book, "page": page, "text": text, "same": False, "scanned": scanned_page(store.page(page))}

    @app.get("/api/drafts/{book}")
    def draft(book: str):
        """The pages so far of a book that isn't finished."""
        if store.book(book)["ready"]:
            raise Missing
        return [scanned_page(p) for p in store.pages(book)]

    @app.delete("/api/drafts/{book}/pages/{page}")
    def drop_page(book: str, page: str):
        if store.draft_page(page)["book"] != book:
            raise Missing
        store.delete_page(page)
        if not store.pages(book):
            store.delete_book(book)
        return {"ok": True}

    @app.post("/api/drafts/{book}/finish")
    def finish_draft(book: str, it: Finished):
        if store.book(book)["ready"]:
            raise Missing
        store.finish_book(book, it.title)
        return {"ok": True}

    @app.post("/api/find")
    def find_page(photo: Photo):
        """Which page of her books is in front of the camera? Nothing is kept."""
        jpeg = pictures.tidy(photo)
        seen = finder.read(jpeg).text
        pages = [p for b in store.books() if b["ready"] and b["kind"] == "book" for p in b["pages"] if p["picture"] and p["text"].strip()]
        page, maybe = recognize.best_page(seen, pages)
        if page is None:
            # Too few words, or words that are on several pages: compare the pictures, the likeliest pages first.
            looks = recognize.details(jpeg)
            alike = [(recognize.same_picture(looks, recognize.details_of(store.picture(p["picture"]))), p) for p in (maybe or pages)[:300]]
            most, page = max(alike, key=lambda a: a[0], default=(0, None))
            if most < recognize.ALIKE:
                page = None
        return {"book": page and page["book"], "page": page and page["id"]}

    @app.get("/api/pages/{page}/picture")
    def picture(page: str):
        row = store.page(page)
        if not row["picture"]:
            raise Missing
        return FileResponse(store.file("pictures", row["picture"]), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/pages/{page}/voice")
    def her_voice(page: str):
        row = store.page(page)
        if not row["voice"]:
            raise Missing
        return sound_file(store.file("voices", row["voice"]))

    @app.get("/api/books/{book}/drawings")
    def drawings(book: str):
        """The pictures in one of her stories, in order, for when she adds a page."""
        if store.book(book)["kind"] != "story":
            raise Missing
        return [p["drawing"] for p in store.pages(book)]

    @app.post("/api/books/{book}/open")
    def open_book(book: str, page: str | None = None):
        opened = store.open_book(book, rng, page)
        for p in opened["pages"]:
            p["ask"] = [
                {"at": at, "word": (w := phonics.plain(p["words"][at])),
                 "parts": None if w in phonics.BY_HEART or phonics.parse(w).stage == 3 else phonics.parse(w).parts}
                for at in p["ask"]
            ]  # fmt: skip
            p["photo"] = on_photo(p)
            p["times"] = her_times(p["words"], p["heard"]) if p["voice"] and p["heard"] else None
        keep = ("id", "words", "ask", "drawing", "label", "photo", "times")
        opened["pages"] = [{k: p[k] for k in keep} | {"picture": store.picture_version(p), "voice": bool(p["voice"])} for p in opened["pages"]]
        return opened | {"kind": store.book(book)["kind"], "title": store.book(book)["title"]}

    @app.post("/api/reads/{read}/turn")
    def turn(read: str, it: Turn):
        store.turn_to(read, it.page)
        return {"ok": True}

    @app.post("/api/reads/{read}/listen")
    def listen(read: str, page: str, at: int, first: bool, audio: Audio):
        if not ears.checks_words:
            raise HTTPException(503, "Not listening yet")
        word = store.word_at(read, page, at)
        clip = new_id()
        path = store.file("clips", clip)
        path.write_bytes(audio)
        try:
            heard = ears.check(str(path), word)
        except Exception:
            path.unlink(missing_ok=True)
            log.exception("Couldn't listen to a recording")
            raise HTTPException(503, "The listening didn't work") from None
        if heard["verdict"] == "quiet":
            path.unlink(missing_ok=True)
        else:
            store.add_clip(clip, read, page, at, word, first, heard)
        return {"verdict": heard["verdict"]}

    @app.post("/api/reads/{read}/try")
    def tried(read: str, it: Try):
        store.add_try(read, it.page, it.at, it.result)
        return {"ok": True}

    @app.post("/api/reads/{read}/finish")
    def finish(read: str):
        return store.finish(read)

    @app.post("/api/shop/{item}")
    def shop(item: str):
        if item not in SHOP and item not in FREE:
            raise Missing
        store.take(item)
        return {"ok": True}

    @app.post("/api/story/tell")
    def tell(audio: Audio, later: BackgroundTasks):
        """Keep what she said, and write it down if we can. Text is null when only a grown-up can."""
        voice_id = new_id()
        path = store.file("voices", voice_id)
        path.write_bytes(audio)
        text = None
        if ears.writes_stories:
            try:
                text = ears.write_down(str(path))[:1500]
            except Exception:
                log.exception("Couldn't write down a story")
        later.add_task(time_story, voice_id)  # she needn't wait for this
        return {"voice": voice_id, "text": text}

    @app.post("/api/story/pages")
    def story_page(it: StoryPage):
        if it.voice and not store.file("voices", it.voice).is_file():
            raise Missing
        if not it.text and not it.voice:
            raise HTTPException(422, "Tell the story first")
        if it.book and store.book(it.book)["kind"] != "story":
            raise Missing
        have = set(store.friends())
        if any(f.kind not in have for f in it.drawing.friends):
            raise NotAllowed("That friend isn't yours yet")
        book = it.book or store.add_book("story")
        text = "" if it.to_fix else it.text
        page = store.add_page(book, text, drawing=it.drawing.model_dump(), voice=it.voice, to_fix=it.to_fix or not it.text)
        if heard := told.pop(it.voice, None):
            store.save_heard(it.voice, heard)
        word = stories.word_to_spell(text, store.known_sounds())
        return {
            "book": book, "page": page, "full": len(store.pages(book)) >= MAX_STORY_PAGES,
            "spell": word and {"word": word, "boxes": len(phonics.parse(word).parts), "tiles": stories.tiles(word, rng)},
        }  # fmt: skip

    @app.post("/api/pages/{page}/label")
    def label(page: str, it: Label):
        if store.page(page)["drawing"] is None:
            raise Missing
        store.label_page(page, it.text)
        return {"ok": True}

    # ---- Grown-ups ----

    grownups = APIRouter(prefix="/api/grownups")

    @grownups.get("")
    def overview():
        recorded = store.recorded_sounds()
        return {
            "summary": store.summary(), "level": store.level(), "settings": store.settings(), "clip_days": CLIP_DAYS,
            "clips": store.unsure_clips(), "words": list(store.her_words().values()), "today": store.today().isoformat(),
            "sounds": [{**s, "like": phonics.LIKE[s["id"]], "at_end": s["id"] in phonics.AT_END, "recorded": recorded.get(s["id"])} for s in store.garden()],
            "books": [
                {k: b[k] for k in ("id", "kind", "title", "finished", "ready")}
                | {"pages": [{k: p[k] for k in ("id", "text", "label", "to_fix", "drawing")} | {"picture": store.picture_version(p), "trimmed": store.whole(p["id"]).is_file(), "voice": bool(p["voice"])} for p in b["pages"]]}
                for b in store.books()
            ],
            "said_like": [{"word": w, "like": like} for w, like in store.said_like().items()],
            "checks_words": ears.checks_words, "writes_stories": ears.writes_stories,
        }  # fmt: skip

    @grownups.post("/books")
    def new_book(it: Title):
        return {"book": store.add_book("book", it.title)}

    @grownups.post("/scan")
    def grownup_scan(photo: Photo, book: str, later: BackgroundTasks):
        if store.book(book)["kind"] != "book":
            raise Missing
        jpeg = pictures.tidy(photo)
        found, cut = finder.read_page(jpeg)
        page = add_scan(book, jpeg, found, cut)  # even without words: a grown-up can type what wasn't found
        later.add_task(voice.get_ready, [found.text])
        return {"book": book, "page": page, "text": found.text}

    @grownups.put("/books/{book}")
    def rename(book: str, it: Title):
        store.rename_book(book, it.title)
        return {"ok": True}

    @grownups.delete("/books/{book}")
    def delete_book(book: str):
        store.delete_book(book)
        return {"ok": True}

    @grownups.put("/pages/{page}")
    def fix_page(page: str, it: Fix, later: BackgroundTasks):
        store.fix_page(page, it.text)
        later.add_task(voice.get_ready, [it.text])
        return {"ok": True}

    @grownups.post("/pages/{page}/look")
    def look(page: str):
        """What the photo says, for the grown-up to check and save."""
        return {"text": look_again(page).text}

    @grownups.post("/pages/{page}/trim")
    def trim_page(page: str):
        """Cut a photo down to the page. Its words stay as they are."""
        if not store.page(page)["picture"]:
            raise Missing
        if store.whole(page).is_file():
            return {"trimmed": True}
        photo = store.picture(page).read_bytes()
        found, cut = finder.read_page(photo)
        if cut:
            store.change_picture(page, cut, asdict(found), whole=photo)
        return {"trimmed": bool(cut)}

    @grownups.post("/pages/{page}/whole")
    def untrim_page(page: str):
        """Go back to the photo as it was taken."""
        store.page(page)
        if not store.whole(page).is_file():
            raise Missing
        photo = store.whole(page).read_bytes()
        store.change_picture(page, photo, asdict(finder.read(photo)))
        return {"ok": True}

    @grownups.post("/books/{book}/finish")
    def onto_the_shelf(book: str):
        store.finish_book(book)
        return {"ok": True}

    @grownups.delete("/pages/{page}")
    def delete_page(page: str):
        store.delete_page(page)
        return {"ok": True}

    @grownups.get("/clips/{clip}")
    def clip_audio(clip: str):
        if not any(c["id"] == clip for c in store.unsure_clips()):
            raise Missing
        return sound_file(store.file("clips", clip))

    @grownups.post("/clips/{clip}")
    def mark_clip(clip: str, it: Mark):
        store.mark_clip(clip, it.got_it)
        return {"ok": True}

    @grownups.put("/sounds/{sound}")
    def correct_sound(sound: str, it: Known):
        store.correct_sound(sound, it.known)
        return {"ok": True}

    @grownups.post("/sounds/{sound}/recording")
    def record_sound(sound: str, audio: Audio):
        if sound not in phonics.LIKE:
            raise Missing
        store.file("sounds", sound).write_bytes(audio)
        return {"ok": True}

    @grownups.delete("/sounds/{sound}/recording")
    def forget_sound(sound: str):
        if sound not in phonics.LIKE:
            raise Missing
        store.file("sounds", sound).unlink(missing_ok=True)
        return {"ok": True}

    @grownups.put("/said")
    def say_like(it: SaidLike, later: BackgroundTasks):
        word = plain(it.word)
        if not word or len(it.word.split()) > 1:
            raise HTTPException(422, "Type one word")
        store.say_like(word, it.like)
        later.add_task(voice.get_ready, [p["text"] for b in store.books() for p in b["pages"] if word in map(plain, p["text"].split())])
        return {"ok": True}

    @grownups.delete("/said/{word}")
    def say_as_printed(word: str):
        store.forget_said(plain(word))
        return {"ok": True}

    @grownups.put("/settings")
    def change_settings(it: Settings):
        store.save_settings(**it.model_dump(exclude_none=True))
        return {"ok": True}

    app.include_router(grownups)

    @app.get("/grownups")
    def grownups_page():
        return FileResponse(STATIC / "grownups.html")

    @app.get("/grownups.html", include_in_schema=False)
    def not_this_way():
        raise Missing

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app


def from_env() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    env = os.environ.get
    data = Path(env("DATA_DIR", "/data"))
    store = Store(data)
    return create_app(
        store,
        Voice(data / "speech", env("VOICE_URL", ""), store.said_like),
        ears_module.from_names(env("LISTENER", ""), env("STORY_LISTENER", ""), float(env("LISTEN_CUTOFF") or 0)),
        pictures.WordFinder(),
        need_login=env("GROWNUPS_LOGIN", "on") != "off",
    )
