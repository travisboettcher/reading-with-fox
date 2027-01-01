"""Everything the app remembers: her garden, words, books, stories, paint. SQLite plus a folder of pictures and sounds."""

import json
import random
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from reader import phonics, schedule

CLIP_DAYS = 30
MAX_STORY_PAGES = 6

# What paint buys. `gift` can't be bought: it arrives as a surprise.
SHOP = {
    "blue": {"kind": "coat", "cost": 4}, "purple": {"kind": "coat", "cost": 4}, "green": {"kind": "coat", "cost": 4},
    "pink": {"kind": "coat", "cost": 4},
    "beret": {"kind": "hat", "cost": 8}, "crown": {"kind": "hat", "cost": 12, "level": 5},
    "flowers": {"kind": "hat", "cost": 0, "gift": True},
    "scarf": {"kind": "extra", "cost": 6}, "glasses": {"kind": "extra", "cost": 6},
    "snail": {"kind": "friend", "cost": 4}, "frog": {"kind": "friend", "cost": 6}, "rocket": {"kind": "friend", "cost": 6},
    "dragon": {"kind": "friend", "cost": 12},
}  # fmt: skip
FREE = {"orange": "coat", "none-hat": "hat", "none-extra": "extra"}
FREE_FRIENDS = ["fox", "cat"]
GIFT, GIFT_AFTER = "flowers", 3  # the third time she finishes the same book

_DEFAULTS = {"per_page": 1, "her_voice": True, "coat": "orange", "hat": "none-hat", "extra": "none-extra"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sounds (id TEXT PRIMARY KEY, stage INTEGER NOT NULL DEFAULT 0, due TEXT, checked TEXT);
CREATE TABLE IF NOT EXISTS words (
  word TEXT PRIMARY KEY, tried INTEGER NOT NULL, alone INTEGER NOT NULL, step INTEGER NOT NULL, due TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS books (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, created REAL NOT NULL, finished INTEGER NOT NULL DEFAULT 0,
  ready INTEGER NOT NULL DEFAULT 1); -- 0 while its pages are still being photographed
CREATE TABLE IF NOT EXISTS pages (
  id TEXT PRIMARY KEY, book TEXT NOT NULL REFERENCES books (id) ON DELETE CASCADE, created REAL NOT NULL, text TEXT NOT NULL,
  picture TEXT, drawing TEXT, voice TEXT, label TEXT, to_fix INTEGER NOT NULL DEFAULT 0,
  found TEXT, -- what was read on the photo and where: {"size": [w, h], "words": [[word, [x, y, x, y…]]]}
  heard TEXT); -- when she says each word of her story: {"words": [[word, seconds]], "start": s, "end": s}
CREATE TABLE IF NOT EXISTS reads (
  id TEXT PRIMARY KEY, book TEXT NOT NULL REFERENCES books (id) ON DELETE CASCADE, started REAL NOT NULL,
  page TEXT, finished INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tries (
  read TEXT NOT NULL, page TEXT NOT NULL, at INTEGER NOT NULL, word TEXT NOT NULL, result TEXT NOT NULL, day TEXT NOT NULL,
  PRIMARY KEY (read, page, at));
CREATE TABLE IF NOT EXISTS clips (
  id TEXT PRIMARY KEY, read TEXT NOT NULL, page TEXT NOT NULL, at INTEGER NOT NULL, word TEXT NOT NULL, first INTEGER NOT NULL,
  verdict TEXT NOT NULL, heard TEXT NOT NULL, score REAL, mark TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS paint (id INTEGER PRIMARY KEY, drops INTEGER NOT NULL, why TEXT NOT NULL, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS owned (item TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS said_like (word TEXT PRIMARY KEY, said TEXT NOT NULL);
"""


class Missing(Exception):
    """No such book, page or thing."""


class NotAllowed(Exception):
    """The reason, in words for the screen."""


def new_id() -> str:
    return uuid.uuid4().hex


class Store:
    def __init__(self, folder: str | Path, today=date.today):
        self.folder = Path(folder)
        # clips: single words, 30 days. voices: her stories, kept. sounds: letter sounds a grown-up recorded.
        for name in ("clips", "voices", "pictures", "sounds"):
            (self.folder / name).mkdir(parents=True, exist_ok=True)
        self.today = today
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.folder / "reader.db", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        # secure_delete: what is deleted is overwritten in the file, not just unlinked.
        self._db.executescript("PRAGMA foreign_keys = ON; PRAGMA secure_delete = ON;" + _SCHEMA)
        have = {c["name"] for c in self._all("PRAGMA table_info(pages)")}
        for column in {"found", "heard"} - have:  # a library made before these were kept
            self._db.execute(f"ALTER TABLE pages ADD COLUMN {column} TEXT")
        if "ready" not in {c["name"] for c in self._all("PRAGMA table_info(books)")}:
            self._db.execute("ALTER TABLE books ADD COLUMN ready INTEGER NOT NULL DEFAULT 1")
        self._db.executemany("INSERT OR IGNORE INTO sounds (id) VALUES (?)", [(s,) for s in phonics.SOUNDS])

    @contextmanager
    def _change(self):
        """One change at a time, all of it or none of it."""
        with self._lock:
            if self._db.in_transaction:
                yield
                return
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args)]

    def _one(self, sql: str, *args) -> dict:
        rows = self._all(sql, *args)
        if not rows:
            raise Missing
        return rows[0]

    def _run(self, sql: str, *args) -> int:
        with self._change():
            return self._db.execute(sql, args).rowcount

    def file(self, kind: str, name: str) -> Path:
        return self.folder / kind / name

    # ---- Settings, paint, the fox ----

    def settings(self) -> dict:
        return _DEFAULTS | {r["key"]: json.loads(r["value"]) for r in self._all("SELECT * FROM settings")}

    def save_settings(self, **values) -> None:
        with self._change():
            for key, value in values.items():
                self._run("INSERT OR REPLACE INTO settings VALUES (?, ?)", key, json.dumps(value))

    def drops(self) -> int:
        spent = sum(SHOP[i]["cost"] for i in self.owned() if i in SHOP)
        return self._one("SELECT COALESCE(SUM(drops), 0) AS n FROM paint")["n"] - spent

    def _earn(self, drops: int, why: str) -> int:
        self._run("INSERT INTO paint (drops, why, day) VALUES (?, ?, ?)", drops, why, self.today().isoformat())
        return drops

    def owned(self) -> list[str]:
        return [r["item"] for r in self._all("SELECT item FROM owned ORDER BY rowid")]

    def friends(self) -> list[str]:
        return FREE_FRIENDS + [i for i in self.owned() if SHOP[i]["kind"] == "friend"]

    def tried(self) -> int:
        return self._one("SELECT COUNT(*) AS n FROM tries")["n"]

    def level(self) -> dict:
        return {**schedule.level(self.tried()), "tried": self.tried()}

    def take(self, item: str) -> None:
        """Buy a thing if she doesn't have it yet, and put it on if it's something the fox wears."""
        with self._change():
            if item in FREE:
                return self.save_settings(**{FREE[item]: item})
            if item not in SHOP:
                raise Missing
            thing = SHOP[item]
            if item not in self.owned():
                if thing.get("gift") or self.level()["level"] < thing.get("level", 0):
                    raise NotAllowed("That one isn't for sale yet")
                if self.drops() < thing["cost"]:
                    raise NotAllowed("Read some more to get more paint!")
                self._run("INSERT INTO owned VALUES (?)", item)
            if thing["kind"] != "friend":
                self.save_settings(**{thing["kind"]: item})

    # ---- The letter garden ----

    def garden(self) -> list[dict]:
        rows = {r["id"]: r for r in self._all("SELECT * FROM sounds")}
        return [rows[s] for s in phonics.SOUNDS]

    def due_sounds(self) -> list[str]:
        return schedule.due_sounds(self.garden(), self.today())

    def known_sounds(self) -> set[str]:
        return {s["id"] for s in self.garden() if s["stage"] >= schedule.BUD}

    def check_sound(self, sound: str, right: bool) -> int:
        """Record a check. Returns the paint earned: some for the last one of the day's round."""
        with self._change():
            if sound not in self.due_sounds():
                return 0  # answered twice, or on another screen already
            row = self._one("SELECT * FROM sounds WHERE id = ?", sound)
            stage, due = schedule.after_check(row["stage"], right, self.today())
            today = self.today().isoformat()
            self._run("UPDATE sounds SET stage = ?, due = ?, checked = ? WHERE id = ?", stage, due.isoformat(), today, sound)
            return 0 if self.due_sounds() else self._earn(schedule.DROPS_A_ROUND, "letters")

    def correct_sound(self, sound: str, known: bool) -> None:
        """A grown-up says whether she knows this one."""
        stage, due = (schedule.BUD, self.today() + timedelta(days=3)) if known else (schedule.SEED, self.today())
        if not self._run("UPDATE sounds SET stage = ?, due = ? WHERE id = ?", stage, due.isoformat(), sound):
            raise Missing

    def recorded_sounds(self) -> dict[str, int]:
        """Which letter sounds have a recording, and when it was made (so a new one isn't hidden by the old one's cache)."""
        return {f.name: f.stat().st_mtime_ns // 1_000_000 for f in (self.folder / "sounds").iterdir() if f.name in phonics.LIKE}

    # ---- Words the voice says wrong ----

    def said_like(self) -> dict[str, str]:
        return {r["word"]: r["said"] for r in self._all("SELECT * FROM said_like ORDER BY word")}

    def say_like(self, word: str, said: str) -> None:
        self._run("INSERT OR REPLACE INTO said_like VALUES (?, ?)", word, said)

    def forget_said(self, word: str) -> None:
        if not self._run("DELETE FROM said_like WHERE word = ?", word):
            raise Missing

    # ---- Books and pages ----

    def add_book(self, kind: str, title: str = "", ready: bool = True) -> str:
        with self._change():
            if not title:
                n = self._one("SELECT COUNT(*) AS n FROM books WHERE kind = ?", kind)["n"] + 1
                title = f"{'My story' if kind == 'story' else 'Book'} {n}"
            book = new_id()
            self._run("INSERT INTO books (id, kind, title, created, ready) VALUES (?, ?, ?, ?, ?)", book, kind, title, time.time(), ready)
            return book

    def book(self, book: str) -> dict:
        return self._one("SELECT * FROM books WHERE id = ?", book)

    def books(self) -> list[dict]:
        books = self._all("SELECT * FROM books ORDER BY created DESC")
        pages: dict[str, list] = {}
        for p in self._all("SELECT * FROM pages ORDER BY created, rowid"):
            pages.setdefault(p["book"], []).append(self._page(p))
        return [{**b, "pages": pages.get(b["id"], [])} for b in books]

    @staticmethod
    def _page(row: dict) -> dict:
        return {**row, **{k: json.loads(row[k]) if row[k] else None for k in ("drawing", "found", "heard")}}

    def pages(self, book: str) -> list[dict]:
        return [self._page(p) for p in self._all("SELECT * FROM pages WHERE book = ? ORDER BY created, rowid", book)]

    def page(self, page: str) -> dict:
        return self._page(self._one("SELECT * FROM pages WHERE id = ?", page))

    def rename_book(self, book: str, title: str) -> None:
        if not self._run("UPDATE books SET title = ? WHERE id = ?", title, book):
            raise Missing

    def finish_book(self, book: str, title: str = "") -> None:
        """All its pages are in: put it on the shelf."""
        with self._change():
            if not any(p["text"].strip() for p in self.pages(book)):
                raise NotAllowed("This book has no words yet")
            self._run("UPDATE books SET ready = 1, title = CASE WHEN ? = '' THEN title ELSE ? END WHERE id = ?", title, title, book)

    def draft_page(self, page: str) -> dict:
        """A page that may still be changed from her side, because its book isn't finished."""
        row = self.page(page)
        if self.book(row["book"])["ready"]:
            raise NotAllowed("That book is finished. A grown-up can change it on the grown-ups page.")
        return row

    def retake_page(self, page: str, text: str, picture: bytes, found: dict) -> None:
        """A new photo in the same place in the book."""
        with self._change():
            self.picture(page).write_bytes(picture)
            self.whole(page).unlink(missing_ok=True)
            self._run("UPDATE pages SET text = ?, found = ? WHERE id = ?", text, json.dumps(found), page)

    def picture(self, page: str) -> Path:
        return self.file("pictures", page)

    def whole(self, page: str) -> Path:
        """The photo as it was taken, kept when the page was cut out of it."""
        return self.file("pictures", f"{page}.whole")

    def change_picture(self, page: str, picture: bytes, found: dict, whole: bytes | None = None) -> None:
        """Cut the photo down to the page, or (without `whole`) go back to the one that was taken."""
        with self._change():
            if whole is not None:
                self.whole(page).write_bytes(whole)
            self.picture(page).write_bytes(picture)
            if whole is None:
                self.whole(page).unlink(missing_ok=True)
            self.save_found(page, found)

    def picture_version(self, page: dict) -> int:
        """0 without a picture. Changes when the picture does, so a browser doesn't show the old one."""
        return self.picture(page["picture"]).stat().st_mtime_ns // 1_000_000 if page["picture"] else 0

    def add_page(self, book: str, text: str, picture: bytes | None = None, drawing: dict | None = None,
                 voice: str | None = None, to_fix: bool = False, found: dict | None = None,
                 heard: dict | None = None) -> str:  # fmt: skip
        page = new_id()
        with self._change():
            self.book(book)
            if drawing is not None and len(self.pages(book)) >= MAX_STORY_PAGES:
                raise NotAllowed("This story is full. Time to read it!")
            if picture is not None:
                self.file("pictures", page).write_bytes(picture)
            self._run(
                "INSERT INTO pages (id, book, created, text, picture, drawing, voice, to_fix, found, heard) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                page, book, time.time(), text, page if picture is not None else None,
                json.dumps(drawing) if drawing is not None else None, voice, to_fix,
                json.dumps(found) if found is not None else None, json.dumps(heard) if heard is not None else None,
            )  # fmt: skip
        return page

    def fix_page(self, page: str, text: str) -> None:
        # Word positions move when the text changes, so a half-finished reading of the book starts afresh.
        with self._change():
            book = self.page(page)["book"]
            self._run("UPDATE pages SET text = ?, to_fix = 0 WHERE id = ?", text, page)
            self._run("UPDATE reads SET finished = 1 WHERE book = ?", book)

    def save_found(self, page: str, found: dict) -> None:
        self._run("UPDATE pages SET found = ? WHERE id = ?", json.dumps(found), page)

    def save_heard(self, voice: str, heard: dict) -> bool:
        """False if that recording isn't on a page (yet)."""
        return bool(self._run("UPDATE pages SET heard = ? WHERE voice = ?", json.dumps(heard), voice))

    def untimed_stories(self) -> list[dict]:
        """Pages of her stories where it isn't known yet when she says each word."""
        return self._all("SELECT id, voice, text FROM pages WHERE voice IS NOT NULL AND heard IS NULL")

    def unread_photos(self) -> list[str]:
        """Pages scanned before the app remembered where the words are."""
        return [r["id"] for r in self._all("SELECT id FROM pages WHERE picture IS NOT NULL AND found IS NULL")]

    def label_page(self, page: str, label: str) -> None:
        if not self._run("UPDATE pages SET label = ? WHERE id = ?", label, page):
            raise Missing

    def _forget_files(self, pages: list[dict]) -> None:
        for p in pages:
            if p["picture"]:
                self.picture(p["picture"]).unlink(missing_ok=True)
                self.whole(p["picture"]).unlink(missing_ok=True)
            if p["voice"]:
                self.file("voices", p["voice"]).unlink(missing_ok=True)

    def _forget_clips(self, where: str, *args) -> None:
        for c in self._all(f"SELECT id FROM clips WHERE {where}", *args):
            self.file("clips", c["id"]).unlink(missing_ok=True)
        self._run(f"DELETE FROM clips WHERE {where}", *args)

    def delete_page(self, page: str) -> None:
        with self._change():
            row = self.page(page)
            self._forget_clips("page = ?", page)
            self._run("DELETE FROM pages WHERE id = ?", page)
            self._run("UPDATE reads SET finished = 1 WHERE book = ?", row["book"])
        self._forget_files([row])

    def delete_book(self, book: str) -> None:
        with self._change():
            self.book(book)
            pages = self.pages(book)
            for p in pages:
                self._forget_clips("page = ?", p["id"])
            self._run("DELETE FROM books WHERE id = ?", book)
        self._forget_files(pages)

    # ---- Reading ----

    def her_words(self) -> dict[str, dict]:
        return {r["word"]: r for r in self._all("SELECT * FROM words ORDER BY word")}

    def open_book(self, book: str, rng=random, at: str | None = None) -> dict:
        """Start reading: at the page `at`, or where she stopped. Chooses the words she'll be asked for."""
        with self._change():
            self.book(book)
            pages = [p for p in self.pages(book) if p["text"].strip() or p["voice"]]
            if not pages:
                raise NotAllowed("This book has no words yet")
            begun = self._all("SELECT * FROM reads WHERE book = ? AND NOT finished ORDER BY started DESC LIMIT 1", book)
            if begun:
                read, at_page = begun[0]["id"], begun[0]["page"]
            else:
                read, at_page = new_id(), None
                self._run("INSERT INTO reads (id, book, started) VALUES (?, ?, ?)", read, book, time.time())
            tokens = [p["text"].split() for p in pages]
            ask = schedule.choose_words(tokens, self.her_words(), self.known_sounds(), self.settings()["per_page"], self.today(), rng)
        start = next((i for i, p in enumerate(pages) if p["id"] == (at or at_page)), 0)
        return {"read": read, "start": start, "pages": [{**p, "words": t, "ask": a} for p, t, a in zip(pages, tokens, ask)]}

    def reading(self, read: str) -> dict:
        return self._one("SELECT * FROM reads WHERE id = ?", read)

    def turn_to(self, read: str, page: str) -> None:
        if not self._run("UPDATE reads SET page = ? WHERE id = ?", page, read):
            raise Missing

    def word_at(self, read: str, page: str, at: int) -> str:
        """The word she's being asked for, checked against the book rather than taken from the browser."""
        row = self.page(page)
        words = row["text"].split()
        if row["book"] != self.reading(read)["book"] or not 0 <= at < len(words):
            raise Missing
        word = phonics.plain(words[at])
        if phonics.said_as(word) is None:
            raise Missing
        return word

    def _count_word(self, word: str, alone: bool, again: bool = False) -> None:
        """Update a word's record. `again`: a grown-up is correcting a try already counted."""
        today = self.today()
        row = self.her_words().get(word)
        old = row or {"tried": 0, "alone": 0, "step": 0, "due": today.isoformat()}
        step, due = schedule.after_word(old["step"], alone, old["due"] <= today.isoformat(), today)
        self._run(
            "INSERT OR REPLACE INTO words (word, tried, alone, step, due) VALUES (?, ?, ?, ?, ?)",
            word, old["tried"] + (not again), old["alone"] + alone, step, due.isoformat(),
        )  # fmt: skip
        parsed = phonics.parse(word)
        if alone and parsed and word not in phonics.BY_HEART:
            for s in self.garden():
                if s["id"] in parsed.needs:
                    stage, due = schedule.after_reading(s["stage"], date.fromisoformat(s["due"] or today.isoformat()), today)
                    if stage == schedule.FLOWER:
                        self._run("UPDATE sounds SET stage = ?, due = ? WHERE id = ?", stage, due.isoformat(), s["id"])

    def add_try(self, read: str, page: str, at: int, result: str) -> None:
        """result: "alone", "helped" (after sounding it out) or "together"."""
        with self._change():
            word = self.word_at(read, page, at)
            if self._all("SELECT 1 FROM tries WHERE read = ? AND page = ? AND at = ?", read, page, at):
                return
            self._run("INSERT INTO tries VALUES (?, ?, ?, ?, ?, ?)", read, page, at, word, result, self.today().isoformat())
            self._count_word(word, result == "alone")
            self._earn(schedule.DROPS_A_WORD, "word")

    def finish(self, read: str) -> dict:
        """The end of the book: what she earned and whether anything special happened. Safe to ask for twice."""
        with self._change():
            row = self.reading(read)
            tries = self._all("SELECT word, result FROM tries WHERE read = ? ORDER BY rowid", read)
            before = schedule.level(self.tried() - len(tries))["level"]
            now = schedule.level(self.tried())["level"]
            gift = None
            if not row["finished"]:
                self._run("UPDATE reads SET finished = 1 WHERE id = ?", read)
                self._run("UPDATE books SET finished = finished + 1 WHERE id = ?", row["book"])
                self._earn(schedule.DROPS_A_BOOK, "book")
                if self.book(row["book"])["finished"] >= GIFT_AFTER and GIFT not in self.owned():
                    self._run("INSERT INTO owned VALUES (?)", GIFT)
                    self.save_settings(hat=GIFT)
                    gift = GIFT
            return {
                "words": list(dict.fromkeys(t["word"] for t in tries)), "gift": gift, "level": now, "level_up": now > before,
                "drops": len(tries) * schedule.DROPS_A_WORD + schedule.DROPS_A_BOOK,
            }  # fmt: skip

    # ---- Recordings of single words ----

    def add_clip(self, clip: str, read: str, page: str, at: int, word: str, first: bool, heard: dict) -> None:
        self._run(
            "INSERT INTO clips (id, read, page, at, word, first, verdict, heard, score, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            clip, read, page, at, word, first, heard["verdict"], heard["heard"], heard["score"], time.time(),
        )  # fmt: skip

    def unsure_clips(self) -> list[dict]:
        return self._all("SELECT id, word, heard, created FROM clips WHERE verdict = 'unsure' AND mark IS NULL ORDER BY created DESC LIMIT 50")

    def mark_clip(self, clip: str, got_it: bool) -> None:
        """A grown-up's answer. If she was right the first time, she read that word by herself after all."""
        with self._change():
            c = self._one("SELECT * FROM clips WHERE id = ?", clip)
            self._run("UPDATE clips SET mark = ? WHERE id = ?", "yes" if got_it else "no", clip)
            if got_it and c["first"]:
                changed = self._run(
                    "UPDATE tries SET result = 'alone' WHERE read = ? AND page = ? AND at = ? AND result != 'alone'",
                    c["read"], c["page"], c["at"],
                )  # fmt: skip
                if changed:
                    self._count_word(c["word"], True, again=True)

    def tidy(self, now: float | None = None) -> None:
        """Delete single words after 30 days, and story recordings that never made it onto a page."""
        now = now or time.time()
        with self._change():
            self._forget_clips("created < ?", now - CLIP_DAYS * 86400)
            clips = {r["id"] for r in self._all("SELECT id FROM clips")}
            voices = {r["voice"] for r in self._all("SELECT voice FROM pages WHERE voice IS NOT NULL")}
        for kind, used in (("clips", clips), ("voices", voices)):
            for f in (self.folder / kind).iterdir():
                if f.name not in used and f.stat().st_mtime < now - 86400:
                    f.unlink(missing_ok=True)

    def summary(self) -> dict:
        return self._one(
            "SELECT (SELECT COUNT(*) FROM tries) AS tried, (SELECT COALESCE(SUM(finished), 0) FROM books) AS books,"
            " (SELECT COUNT(*) FROM words WHERE alone > 0) AS alone"
        )
