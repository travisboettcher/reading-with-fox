// Her side of the app. One screen at a time; each is a function that draws itself and runs its own conversation.

import * as art from "./art.js";
import { openCamera } from "./camera.js";
import { api, closeMic, follow, h, hush, NoMic, openMic, play, prepare, record, speak } from "./core.js";

const app = document.getElementById("app");
const { icon } = art;
let state = null;

// ---- Moving between screens ----

const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six"];

class Gone extends Error {} // she has left the screen this belonged to
let visit = 0, listening = null;

/** Draw a new screen. Returns `on(promise)`, which waits, and quietly gives up if she has moved to another screen. */
function screen(...children) {
  const mine = ++visit;
  hush();
  listening?.cancel();
  listening = null;
  problem("");
  app.replaceChildren(h("div.screen", {}, ...children));
  return async (promise) => {
    const value = await promise;
    if (mine !== visit) throw new Gone();
    return value;
  };
}

function problem(text) {
  const p = document.getElementById("problem");
  p.textContent = text;
  p.hidden = !text;
}

/** Run something she started. Anything that goes wrong is shown for a grown-up to read. */
const run = (fn) => async (...args) => {
  try {
    return await fn(...args);
  } catch (e) {
    if (e instanceof Gone) return;
    console.error(e);
    problem(e.message);
  }
};
/** The same for a button that must not be pressed twice at once. */
const once = (fn) => {
  let busy = false;
  return run(async (...args) => {
    if (busy) return;
    busy = true;
    try { return await fn(...args); } finally { busy = false; }
  });
};

const refresh = async () => { state = await api("api/state"); };
const wait = (seconds) => new Promise((ok) => setTimeout(ok, seconds * 1000));
const buddy = () => h("div.buddy", {}, art.fox(state.look));
const dots = (n, on) => h("div.dots", { "aria-hidden": "true" }, Array.from({ length: n }, (_, i) => h(i < on ? "i.on" : "i")));
const button = (cls, name, text, onclick) => h(`button.btn${cls}`, { onclick, "aria-label": text ? null : name }, name && icon(name), text);
const homeButton = () => h("button.btn.round", { onclick: goHome, "aria-label": "Home" }, icon("home"));
/** A page's photo. The number changes when the photo does. */
const pictureOf = (p) => `api/pages/${p.id}/picture?v=${p.picture}`;
const paint = () => h("div.pill", { "aria-label": `${state.drops} drops of paint` }, art.drop(), String(state.drops));

// ---- Home ----

const goHome = run(async () => {
  closeMic();
  const on = screen();
  await on(refresh());
  const { level, from, to, tried } = state.level;
  const door = (name, picture, onclick, waiting) =>
    h(waiting ? "button.door.waiting" : "button.door", { onclick }, h("div", {}, picture), name);
  const next = state.garden.find((s) => s.id === state.due[0]);
  screen(
    h("div.hills", {}, art.hills()),
    h("div.top", {},
      h("div.pill", {}, `Level ${level}`, dots(10, Math.floor(((tried - from) / (to - from)) * 10))),
      h("div.space"),
      h("button.pill", { onclick: () => shop("fox"), "aria-label": `Paint shop, ${state.drops} drops`, style: { border: 0 } }, art.drop(), String(state.drops))),
    h("div.home", {},
      h("button.buddy", { onclick: () => shop("fox"), "aria-label": "Dress up the fox" }, art.fox(state.look)),
      h("div.side", {},
        h("div.doors", {},
          door("Letters", art.plant(next ? Math.max(next.stage, 1) : 3), () => garden(), state.due.length > 0),
          door("Make a story", art.friend("cat"), () => studio()),
          door("New book", icon("camera"), camera),
          state.books.some((b) => b.kind === "book") && door("Show me a page", icon("find"), finder)),
        h("div.shelf", {}, state.books.length ? state.books.map(bookOnShelf)
          : h("p.empty", {}, "Books you read go here.")),
      )),
    h("div.top", { style: { position: "relative", height: "44px" } }, h("div.space"), h("a.corner", { href: "grownups" }, "Grown-ups")),
  );
});

function bookOnShelf(b) {
  const cover = b.cover?.drawing ? art.scene(b.cover.drawing, state.look)
    : b.cover ? h("img", { src: pictureOf({ id: b.cover.page, picture: b.cover.picture }), alt: "", loading: "lazy" }) : icon("star");
  return h(`button.book${b.kind === "story" ? ".story" : ""}`, { onclick: () => read(b.id), "aria-label": `Read ${b.title}` },
    h("div.cover", {}, cover), h("span", {}, b.title));
}

// ---- Reading a book ----

/** `at`: the page the camera found, if that's how she got here. */
const read = run(async (book, at) => {
  const on = screen(h("div.top", {}, homeButton()));
  let mic = state.checks_words;
  const opened = await on(api(`api/books/${book}/open${at ? `?page=${at}` : ""}`, { method: "POST" }));
  opened.shown = !!at;
  opened.id = book;
  if (mic) {
    try { await on(openMic()); } catch (e) { if (!(e instanceof NoMic)) throw e; mic = false; }
  }
  await page(opened, opened.start, mic);
});

/** The parts of the page read to her, between the words she reads: [{from, to}]. */
function stretches(p) {
  const stops = [...p.ask.map((a) => a.at), p.words.length];
  let from = 0;
  return stops.map((to) => {
    const s = { from, to };
    from = to + 1;
    return s;
  });
}

const inHerVoice = (p) => p.voice && (state.her_voice || !p.words.length);

/** Some of a page's words, for prepare() and speak(). The voice gets the whole page, so it reads whole sentences. */
const part = (p, start, stop) => [p.words.join(" "), { start, stop }];

function warm(p) {
  if (!p) return;
  if (!inHerVoice(p)) for (const s of stretches(p)) if (s.to > s.from) prepare(...part(p, s.from, s.to));
  for (const a of p.ask) prepare(`Yes! ${a.word}!`);
}

const page = run(async (o, n, mic) => {
  const p = o.pages[n], last = n === o.pages.length - 1;
  // Words light up on the photo itself. Any that aren't on it, such as one a grown-up added, are written underneath.
  const placed = p.picture && p.photo?.places.filter(Boolean).length > p.words.length / 2;
  const photo = placed ? art.photo(pictureOf(p), p.photo) : null;
  const spans = p.words.map((w, i) => photo?.words[i] || h("span", {}, w));
  const written = photo ? spans.filter((s, i) => !photo.words[i]) : spans;
  const said = h("div.bubble", { "aria-live": "polite" }), act = h("div.do.row");
  const size = photo ? ".long" : p.words.length > 45 ? ".longer" : p.words.length > 16 ? ".long" : "";
  const on = screen(
    h("div.top", {}, homeButton(), h("div.space"), dots(o.pages.length, n + 1), h("div.space"), paint()),
    h(written.length && !photo ? "div.page.wide" : "div.page", {},
      h("div.art", {}, photo ? photo.svg : p.drawing ? art.scene(p.drawing, state.look, p.label || "", labelWord(p))
        : p.picture ? h("img", { src: pictureOf(p), alt: "The page of the book" }) : null),
      written.length ? h(`div.words${size}`, {}, written.flatMap((s) => [s, " "])) : null),
    h("div.talk", {}, buddy(), said, act),
  );
  app.firstElementChild.classList.toggle("onphoto", !!photo);
  const show = (text, ...controls) => { said.textContent = text; said.hidden = !text; act.replaceChildren(...controls); };
  const light = (i) => {
    spans.forEach((s, k) => s.classList.toggle("lit", k === i));
    spans[i]?.scrollIntoView({ block: "nearest" });
  };
  const speakWords = async (from, to) => {
    if (to > from) {
      const [text, only] = part(p, from, to);
      await on(speak(text, (i) => light(from + i), only));
    }
    light(-1);
  };
  const herself = async () => {
    try { await on(play(`api/pages/${p.id}/voice`, p.times && follow(p.times, light))); light(-1); } catch (e) { if (e instanceof Gone) throw e; await speakWords(0, p.words.length); }
  };

  api(`api/reads/${o.read}/turn`, { method: "POST", json: { page: p.id } }).catch(() => {});
  warm(p);
  warm(o.pages[n + 1]);

  const mine = inHerVoice(p);
  for (const s of stretches(p)) {
    if (!mine) { show("Listen…"); await speakWords(s.from, s.to); }
    const a = p.ask.find((x) => x.at === s.to);
    if (!a) break;
    spans[a.at].classList.add("turn");
    spans[a.at].scrollIntoView({ block: "nearest" });
    const result = await askWord({ on, show, a, mic, o, p });
    spans[a.at].classList.replace("turn", "read");
    // Shown at once; the server's count is the one that lasts.
    await on(api(`api/reads/${o.read}/try`, { method: "POST", json: { page: p.id, at: a.at, result } }));
    state.drops++;
  }
  if (mine) { show(o.title); await herself(); }

  const forward = once(async () => {
    if (!last) return page(o, n + 1, mic);
    const end = await on(api(`api/reads/${o.read}/finish`, { method: "POST" }));
    await on(refresh());
    party(end, o.kind === "story" && state.books.find((b) => b.id === o.id && b.pages < state.story_pages));
  });
  const again = run(async () => { if (mine) await herself(); else await speakWords(0, p.words.length); });
  show(p.ask.length ? "Good reading!" : "", button("", "again", "Again", again),
    o.shown && !last && button(".go", "camera", "Show me a page", finder), button(o.shown && !last ? "" : ".go", last ? "star" : "next", last ? "The end!" : "Next page", forward));
});

const labelWord = (p) => p.words.map((w) => w.toLowerCase().replace(/[^a-z]/g, "")).find((w) => p.drawing.friends.some((f) => f.kind === w)) || "";

/** One word for her to read: ask, then help her sound it out, then say it together. Never more than two tries. */
async function askWord({ on, show, a, mic, o, p }) {
  const listen = (first, extra) => heard({ on, show, a, mic, o, p, first, ...extra });
  const yes = async () => { show(`Yes! ${a.word}!`); await on(speak(`Yes! ${a.word}!`)); };

  show("What’s this word?");
  await on(speak("What’s this word?"));
  if (await listen(true, { text: "What’s this word?" })) { await yes(); return "alone"; }

  if (a.parts) {
    const letters = a.parts.map((part, i) => ({ part, id: soundId(part), tile: h("button", { "aria-label": `Hear ${part}` }, part), i }));
    const row = h("div.sounds", {}, letters.map((l) => l.tile));
    show("Let’s sound it out!", row);
    await on(speak("Let’s sound it out!"));
    const hear = async (l) => {
      l.tile.classList.add("lit");
      try { await on(soundOf(l.id)); } finally { l.tile.classList.remove("lit"); }
    };
    // Without recorded letter sounds, "octopus" isn't the sound of o, so the letters wait for her to tap them.
    if (letters.every((l) => soundInfo(l.id)?.recorded)) for (const l of letters) await hear(l);
    if (await listen(false, { text: "Now you say it!", row, letters, hear })) { await yes(); return "helped"; }
  }
  show("Say it with me!");
  await on(speak(`${a.word}. Say it with me! ${a.word}.`));
  await on(wait(1.2));
  return "together";
}

/** Did she say it? By microphone when that works, otherwise a grown-up beside her taps what they heard. */
function heard({ on, show, a, mic, o, p, first, text, row, letters, hear }) {
  return new Promise((answer, fail) => {
    let turn = 0;
    const done = (yes) => { turn++; listening?.cancel(); answer(yes); };
    const tap = () => show(text, ...(row ? [row] : []), h("div.row", {},
      h("button.btn.grown", { onclick: () => done(true) }, "Grown-up: she read it"),
      h("button.btn.grown", { onclick: () => done(false) }, row ? "Say it together" : "Help her")));

    const byEar = async () => {
      const mine = ++turn;
      const ear = h("button.ear", { "aria-label": "I’m finished", onclick: () => listening?.stop() }, icon("mic"));
      show(text, ...(row ? [row] : []), ear, button("", "help", "Help me", () => done(false)));
      listening = await on(record({ onLevel: (x) => ear.style.setProperty("--loud", x) }));
      if (mine !== turn) return listening.cancel();
      const sound = await on(listening.done);
      if (mine !== turn) return;
      listening = null;
      if (!sound) return done(false); // quiet: she'd like some help
      ear.classList.add("busy");
      const query = new URLSearchParams({ page: p.id, at: a.at, first });
      const { verdict } = await on(api(`api/reads/${o.read}/listen?${query}`, { method: "POST", body: sound }));
      if (mine === turn) done(verdict === "yes");
    };
    const start = () => {
      if (!mic) return tap();
      byEar().catch((e) => {
        if (e instanceof Gone) return fail(e);
        console.error(e); // listening broke: carry on with a grown-up's taps rather than stop the story
        tap();
      });
    };
    for (const l of letters || []) {
      l.tile.onclick = async () => {
        turn++; // the microphone mustn't hear the app's own voice
        listening?.cancel();
        listening = null;
        const mine = turn;
        try { await hear(l); } catch (e) { return fail(e); }
        if (mine === turn && mic) start();
      };
    }
    start();
  });
}

const soundId = (part) => (part === "ck" ? "k" : ["ll", "ss", "ff", "zz"].includes(part) ? part[0] : part);
const soundInfo = (id) => state.garden.find((s) => s.id === id);
/** A letter's own sound if a grown-up has recorded it, otherwise a word that has it ("Like moon"). */
async function soundOf(id) {
  const s = soundInfo(id);
  if (s.recorded) {
    try { return await play(`api/sounds/${id}?v=${s.recorded}`); } catch { /* fall through to the word */ }
  }
  await speak(`Like ${s.like}.`);
}

// ---- The end of a book ----

const party = run(async (end, unfinished) => {
  const title = end.level_up ? `Level ${end.level}!` : "You did it!";
  const on = screen(
    h("div.top", {}, homeButton(), h("div.space"), paint()),
    h("div.party", {}, buddy(), h("div.news", {},
      h("h1", {}, title),
      h("div.pill", {}, art.drop(), `${end.drops} more drops of paint`),
      end.gift && h("p", {}, "A surprise! Fox has a flower crown."),
      end.words.length ? h("div.chips", {}, end.words.map((w) => h("button", { onclick: run(() => on(speak(w))) }, w))) : null,
      h("div.row", {}, button("", "home", "Home", goHome),
        unfinished && button("", "plus", "Add a page", () => studio(unfinished.id)), button(".go", "star", "Paint shop", () => shop("fox"))))),
  );
  await on(speak(end.level_up ? `You did it! You are on level ${end.level}!` : "You did it!"));
  if (end.gift) await on(speak("And here is a surprise! A flower crown for me!"));
});

// ---- The letter garden ----

const garden = run(async (grown = 0) => {
  await refresh();
  const due = state.due.length;
  const water = due ? button(".go", "next", "Water them", () => check()) : button(".go", "home", "Home", goHome);
  const say = grown ? "Look, they grew!" : due ? `${due === 1 ? "One letter is" : `${NUMBERS[due]} letters are`} thirsty!` : "Your garden is happy today.";
  const on = screen(
    h("div.top", {}, homeButton(), h("div.bubble", {}, say), h("div.space"), paint(), water),
    h("div.garden", {}, state.garden.map((s) =>
      h(state.due.includes(s.id) ? "button.plot.due" : "button.plot", { "aria-label": s.id, onclick: run(() => on(soundOf(s.id))) }, art.plant(s.stage), s.id))),
  );
  await on(speak(grown ? `Look, they grew! You earned ${NUMBERS[grown].toLowerCase()} drops of paint.` : say));
});

const check = run(async () => {
  const cards = await api("api/checks");
  let earned = 0;
  for (const [n, card] of cards.entries()) earned = await checkOne(card, n, cards.length);
  await garden(earned);
});

/** One letter to find. Resolves to the paint earned, which only the last of the day brings. */
async function checkOne(card, n, all) {
  const { sound, like } = card, two = sound.length > 1;
  const recorded = soundInfo(sound).recorded;
  const question = recorded ? `Which one says this, like ${like}?` : `What letter${two ? "s are" : " is"} at the ${card.at_end ? "end" : "start"} of ${like}?`;
  const said = h("div.bubble", { "aria-live": "polite" }, question);
  const cards = card.choices.map((t) => h("button", {}, t));
  const on = screen(
    h("div.top", {}, homeButton(), h("div.space"), dots(all, n + 1), h("div.space"), button(".round", "sound", "", () => ask().catch(() => {}))),
    h("div.check", {}, buddy(), h("div.news", { style: { display: "grid", gap: "calc(var(--u) * 2.5)", justifyItems: "center" } }, said, h("div.cards", {}, cards))),
  );
  const ask = async () => {
    if (!recorded) return on(speak(question));
    await on(speak("Which one says this?"));
    await on(soundOf(sound));
    await on(speak(`Like ${like}.`));
  };
  let first = true;
  const picked = new Promise((done) => {
    cards.forEach((b, i) => {
      b.onclick = () => {
        if (card.choices[i] === sound) return done();
        if (!first) return;
        // Not "wrong": show her which one it is, and let her tap it.
        first = false;
        said.textContent = "This one! Tap it!";
        cards.forEach((c, k) => c.classList.add(card.choices[k] === sound ? "right" : "faded"));
        speak("This one! Tap it!");
      };
    });
  });
  ask().catch(() => {});
  await on(picked);
  cards[card.choices.indexOf(sound)].classList.add("right");
  said.textContent = `Yes! Like ${like}!`;
  const [{ drops }] = await on(Promise.all([
    api("api/checks", { method: "POST", json: { sound, right: first } }), speak(`Yes! Like ${like}!`), wait(1),
  ]));
  return drops;
}

// ---- The camera ----

/** Put the camera in `holder`. Leaving the screen turns it off. Resolves to null, and says why, if it won't start. */
async function cameraIn(holder, on, options) {
  let eye;
  try {
    eye = await openCamera(options);
    try { await on(null); } catch (e) { eye.close(); throw e; }
  } catch (e) {
    if (e instanceof Gone) throw e;
    holder.replaceChildren(h("div.sorry", {},
      h("p", {}, "The camera didn’t start. A grown-up can allow it in the browser’s settings, or add books from their phone."),
      h("a.btn.grown", { href: "grownups#books" }, "Grown-ups page")));
    return null;
  }
  const watch = new MutationObserver(() => { if (!holder.isConnected) { eye.close(); watch.disconnect(); } });
  watch.observe(app, { childList: true });
  holder.replaceChildren(eye.view);
  return eye;
}

const BOOK = "book-draft"; // the book being photographed on this device
const remember = (key, value) => { try { value ? localStorage.setItem(key, value) : localStorage.removeItem(key); } catch { /* then it waits on the grown-ups page */ } };
const recall = (key) => { try { return localStorage.getItem(key); } catch { return null; } };

/** A new book: the camera takes each page by itself. Any page can be heard, taken again or left out until the book is done. */
const camera = run(async () => {
  let book = recall(BOOK), pages = [], open = null, retake = null, waiting = 0, queue = Promise.resolve(), eye = null;
  const view = h("div.camera"), stage = h("div.stage"), bar = h("div.bar"), said = h("div.bubble", { "aria-live": "polite" });
  const done = button(".go", "yes", "Done", () => wrapUp());
  const on = screen(h("div.top", {}, homeButton(), said, h("div.space"), done), stage, bar);
  const say = (text) => { said.textContent = text; return speak(text); };
  const ready = () => (retake ? "Show me that page again!" : pages.length ? "Turn the page!" : "Show me the page!");

  if (book) {
    try { pages = await on(api(`api/drafts/${book}`)); } catch (e) {
      if (e.status !== 404) throw e;
      remember(BOOK, (book = null));
    }
  }

  /** Photos are read one after another, so the pages stay in order while she turns to the next. */
  const add = (photo, itself) => {
    const instead = retake;
    retake = null;
    waiting++;
    draw();
    say(instead ? "Got it!" : "Got it! Turn the page.").catch(() => {});
    queue = queue.then(async () => {
      try {
        const query = new URLSearchParams({ ...(book && { book }), ...(instead && { instead }), by_itself: !!itself });
        const got = await api(`api/scan?${query}`, { method: "POST", body: photo });
        if (got.book && got.book !== book) remember(BOOK, (book = got.book));
        if (instead && got.scanned) pages = pages.map((p) => (p.id === instead ? got.scanned : p));
        else if (got.scanned) pages.push(got.scanned);
        await on(null);
        if (got.same) say("I have that page. Turn to the next one!").catch(() => {});
        else if (!got.text) say("I couldn’t find any words there. Let’s try again!").catch(() => {});
      } catch (e) {
        if (!(e instanceof Gone)) { console.error(e); problem(e.message); }
      } finally {
        waiting--;
      }
      await on(null);
      draw();
    }).catch(() => {}); // she has gone to another screen; the page is kept
  };

  /** The camera again, after looking at a page. */
  const live = () => {
    hush();
    open = null;
    stage.replaceChildren(view);
    eye?.resume(!!retake);
    say(ready()).catch(() => {});
    draw();
  };

  const draw = () => {
    done.hidden = !pages.length || !!open;
    done.disabled = waiting > 0;
    if (open) return;
    const last = pages.at(-1);
    const strip = h("div.strip", {}, pages.map((p, i) =>
      h("button.small", { onclick: () => look(p), "aria-label": `Page ${i + 1}` }, h("img", { src: pictureOf(p), alt: "" }))),
      waiting ? h("div.small.wait", { "aria-label": "Reading the page" }, icon("star")) : null);
    bar.replaceChildren(strip, h("div.row", {},
      last && button("", "sound", "Listen", () => look(last, true)),
      eye && button(".tell", "camera", "Take it now", once(async () => { const photo = await eye.take(); if (photo) add(photo); }))));
    strip.scrollLeft = strip.scrollWidth;
  };

  /** One page, to check and to hear. The camera waits meanwhile. */
  const look = run(async (p, aloud) => {
    eye?.pause();
    open = p;
    said.textContent = `Page ${pages.indexOf(p) + 1}`;
    const photo = art.photo(pictureOf(p), p.photo), spans = p.words.map((w, i) => h("span", {}, w));
    const light = (i) => [spans, photo.words].forEach((words) => words.forEach((w, k) => w?.classList.toggle("lit", k === i)));
    const listen = run(async () => { await on(speak(p.words.join(" "), light)); light(-1); });
    stage.replaceChildren(h("div.camera.paper", {}, photo.svg));
    bar.replaceChildren(h("div.said", {}, spans.flatMap((s) => [s, " "])), h("div.row", {},
      button("", "sound", "Listen", listen),
      button("", "again", "Take it again", () => { retake = p.id; live(); }),
      button("", "no", "Leave it out", once(async () => {
        await on(api(`api/drafts/${book}/pages/${p.id}`, { method: "DELETE" }));
        pages = pages.filter((x) => x !== p);
        if (!pages.length) remember(BOOK, (book = null));
        live();
      })),
      button(".go", "camera", "More pages", live)));
    draw();
    if (aloud) await listen();
  });

  const wrapUp = run(async () => {
    eye?.close();
    const title = h("input", { maxlength: 80, placeholder: "What’s the book called?", "aria-label": "What’s the book called?" });
    const save = once(async () => {
      await here(api(`api/drafts/${book}/finish`, { method: "POST", json: { title: title.value } }));
      remember(BOOK, null);
      const id = book;
      await here(refresh());
      const there = screen(h("div.top", {}, homeButton()), h("div.party", {}, buddy(), h("div.news", {},
        h("h1", {}, "It’s on your shelf!"),
        h("div.row", {}, button("", "home", "Home", goHome), button(".go", "next", "Read it", () => read(id))))));
      await there(speak("It’s on your shelf!"));
    });
    const here = screen(h("div.top", {}, homeButton()),
      h("form.finish", { onsubmit: (e) => { e.preventDefault(); save(); } },
        h("h1", {}, `${pages.length} ${pages.length === 1 ? "page" : "pages"}. All done?`),
        h("div.strip", {}, pages.map((p) => h("div.small", {}, h("img", { src: pictureOf(p), alt: "" })))),
        title,
        h("div.row", {}, h("button.btn", { type: "button", onclick: camera }, icon("camera"), "More pages"), h("button.btn.go", { type: "submit" }, icon("yes"), "Save the book"))));
    await here(speak("All done?"));
  });

  stage.replaceChildren(view);
  eye = await cameraIn(view, on, {
    onPage: (photo) => add(photo, true),
    onSight: (words) => { if (!open) said.textContent = words ? "I see words! Hold still…" : ready(); },
  });
  draw();
  if (eye) await on(say(pages.length ? "Let’s add more pages!" : "Show me the page!"));
});

/** She shows the camera a page of a book that's on her shelf, and it opens there. */
const finder = run(async () => {
  const view = h("div.camera"), bar = h("div.bar.low"), said = h("div.bubble", { "aria-live": "polite" }, "Show me a page!");
  const on = screen(h("div.top", {}, homeButton(), said), view, bar);
  const say = (text) => { said.textContent = text; return on(speak(text)); };
  let busy = false;
  const find = async (photo) => {
    if (busy || !photo) return;
    busy = true;
    said.textContent = "Hmm, which page is that?";
    try {
      const { book, page } = await on(api("api/find", { method: "POST", body: photo }));
      if (!book) return void say("I don’t know that page yet. Show me another one!").catch(() => {});
      await on(speak("I know that one!"));
      await read(book, page);
    } finally {
      busy = false;
    }
  };
  const eye = await cameraIn(view, on, {
    onPage: run(find), onSight: (words) => { if (!busy) said.textContent = words ? "I see words! Hold still…" : "Show me a page!"; },
  });
  if (!eye) return;
  bar.replaceChildren(button(".tell", "camera", "Look now", run(async () => find(await eye.take()))));
  await say("Show me a page!");
});

// ---- Making a story ----

const DRAFT = "story-draft";
const saveDraft = (d) => { try { localStorage.setItem(DRAFT, JSON.stringify(d)); } catch { /* a full or private browser only loses the draft */ } };
const loadDraft = () => { try { return JSON.parse(localStorage.getItem(DRAFT)); } catch { return null; } };

const studio = run(async (book = null) => {
  const draft = loadDraft();
  const unfinished = draft && !book && (draft.drawing.lines.length || draft.drawing.friends.length);
  const drawing = unfinished ? draft.drawing : { lines: [], friends: [] };
  if (unfinished && state.books.some((b) => b.id === draft.book && b.pages < state.story_pages)) book = draft.book;
  const before = book ? await api(`api/books/${book}/drawings`) : [];
  const keep = () => saveDraft({ book, drawing });
  let colour = "blue", tries = 0;

  const said = h("div.bubble", { "aria-live": "polite" });
  const bar = h("div.bar"), easel = h("div.easel");
  const ink = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const { w, h: tall, friend: size } = art.SCENE;
  const paper = h("div.scene", { role: "application", "aria-label": "Your picture" }, ink);
  ink.setAttribute("viewBox", `0 0 ${w} ${tall}`);
  ink.setAttribute("class", "ink");
  easel.append(paper);

  const spot = (e) => {
    const r = paper.getBoundingClientRect();
    return [Math.round(((e.clientX - r.left) / r.width) * w), Math.round(((e.clientY - r.top) / r.height) * tall)];
  };
  const hold = (e, move, up) => {
    const el = e.currentTarget, id = e.pointerId;
    try { el.setPointerCapture(id); } catch { /* the finger has already lifted */ }
    const moved = (m) => m.pointerId === id && move(m);
    const ended = (m) => {
      if (m.pointerId !== id) return;
      el.removeEventListener("pointermove", moved);
      el.removeEventListener("pointerup", ended);
      el.removeEventListener("pointercancel", ended);
      up?.(m);
      keep();
    };
    el.addEventListener("pointermove", moved);
    el.addEventListener("pointerup", ended);
    el.addEventListener("pointercancel", ended);
  };
  const clamp = (x) => Math.max(-300, Math.min(1300, x));
  paper.addEventListener("pointerdown", (e) => {
    if (e.button || drawing.lines.length >= 1500) return;
    const start = spot(e), line = { colour, points: [...start, ...start] };
    drawing.lines.push(line);
    const shape = art.lineOf(line);
    ink.append(shape);
    hold(e, (m) => {
      const [x, y] = spot(m).map(clamp), p = line.points;
      if (p.length >= 6000 || Math.hypot(x - p.at(-2), y - p.at(-1)) < 3) return;
      p.push(x, y);
      shape.setAttribute("d", art.linePath(p));
    });
  });
  const putFriend = (f) => {
    const e = h("div.friend", {}, art.friend(f.kind, state.look));
    art.placeFriend(e, f.x, f.y);
    e.addEventListener("pointerdown", (down) => {
      if (down.button) return;
      down.stopPropagation();
      const [x0, y0] = spot(down), from = { x: f.x, y: f.y };
      hold(down, (m) => {
        const [x, y] = spot(m);
        Object.assign(f, { x: clamp(from.x + x - x0), y: clamp(from.y + y - y0) });
        art.placeFriend(e, f.x, f.y);
      }, () => {
        // Dragged off the paper: it goes back in the box.
        const cx = f.x + size / 2, cy = f.y + size / 2;
        if (cx < 0 || cy < 0 || cx > w || cy > tall) { drawing.friends.splice(drawing.friends.indexOf(f), 1); e.remove(); }
      });
    });
    paper.append(e);
  };
  const addFriend = (kind) => {
    if (drawing.friends.length >= 8) return;
    const n = drawing.friends.length, f = { kind, x: [150, 400, 590, 20, 280, 480, 90, 330][n], y: [290, 290, 270, 240, 110, 160, 60, 30][n] };
    drawing.friends.push(f);
    putFriend(f);
    keep();
  };

  ink.append(...drawing.lines.map(art.lineOf));
  drawing.friends.forEach(putFriend);
  const crayons = Object.entries(art.CRAYONS).map(([name, hex]) => {
    const b = h(name === colour ? "button.on" : "button", { "aria-label": `${name} crayon`, style: { background: hex } });
    b.onclick = () => { colour = name; crayons.forEach((c) => c.classList.toggle("on", c === b)); };
    return b;
  });
  const undo = h("button", { "aria-label": "Undo a line", onclick: () => { drawing.lines.pop(); ink.lastChild?.remove(); keep(); } }, icon("undo"));
  const tools = h("div.tools", {}, h("div.crayons", {}, crayons, undo),
    h("div.tray", {}, state.friends.map((k) => h("button", { "aria-label": `Add the ${k}`, onclick: () => addFriend(k) }, art.friend(k, state.look)))));
  const on = screen(h("div.top", {}, homeButton(), said, h("div.space"), before.length ? pagesSoFar(before, h("div.new", {}, String(before.length + 1))) : null, paint()), h("div.studio", {}, easel, tools), bar);
  const say = async (text, onWord) => { said.textContent = text; await on(speak(text, onWord)); };

  const ready = () => bar.replaceChildren(button(".tell", "mic", "Tell your story", tell));
  const tell = once(async () => {
    hush();
    try {
      await on(openMic());
    } catch (e) {
      if (e instanceof NoMic) problem(`${e.message} Her drawing is safe on this device.`);
      throw e;
    }
    const ear = h("button.ear", { "aria-label": "I’m finished", onclick: () => listening?.stop() }, icon("mic"));
    bar.replaceChildren(ear);
    said.textContent = "What’s happening?";
    listening = await on(record({ wait: 10, gap: 2.2, limit: 45, onLevel: (x) => ear.style.setProperty("--loud", x) }));
    const sound = await on(listening.done);
    listening = null;
    if (!sound) { ready(); return say("I didn’t hear you. Try again!"); }
    ear.classList.add("busy");
    ear.disabled = true;
    said.textContent = "Let me write that down…";
    let got;
    try {
      got = await on(api("api/story/tell", { method: "POST", body: sound }));
    } catch (e) { ready(); throw e; }
    tries++;
    if (got.text === null) return save({ voice: got.voice, to_fix: true });
    if (!got.text) {
      if (tries >= 2) return save({ voice: got.voice, to_fix: true });
      ready();
      return say("I didn’t catch that. Tell me again!");
    }
    await confirm(got);
  });

  const confirm = async (got) => {
    const words = got.text.split(/\s+/), spans = words.map((x) => h("span", {}, x));
    const light = (i) => spans.forEach((s, k) => s.classList.toggle("lit", k === i));
    const hear = async () => { await on(speak(words.join(" "), light)); light(-1); };
    bar.replaceChildren(h("div.said", {}, spans.flatMap((s) => [s, " "])), h("div.row", {},
      button("", "sound", "Hear it", run(hear)),
      // After two goes, a grown-up can fix the words later, so she never gets stuck here.
      button("", "again", tries < 2 ? "Say it again" : "Not quite", tries < 2 ? tell : once(() => save({ voice: got.voice, to_fix: true }))),
      button(".go", "yes", "That’s it!", once(() => save({ voice: got.voice, text: got.text })))));
    said.textContent = "Did I get it right?";
    await hear();
    await say("Did I get it right?");
  };

  const save = async (words) => {
    hush();
    const made = await on(api("api/story/pages", { method: "POST", json: { book, drawing, ...words } }));
    book = made.book;
    try { localStorage.removeItem(DRAFT); } catch { /* nothing to clear */ }
    easel.replaceChildren(art.scene(drawing, state.look));
    tools.remove();
    if (made.spell) return spell(made);
    return saved(made, words.to_fix ? "I kept your story! A grown-up will help with the words." : "You made a page!");
  };

  const spell = async (made) => {
    const { word, boxes, tiles } = made.spell;
    let put = [];
    const draw = () => bar.replaceChildren(
      h("div.row", {}, h("div.row.boxes", {}, Array.from({ length: boxes }, (_, i) =>
        h("button", { "aria-label": put[i] ? `Take back ${put[i]}` : "Empty box", onclick: () => { put = put.slice(0, i); draw(); } }, put[i] || ""))),
      button("", "", "Not today", run(() => saved(made, "You made a page!")))),
      h("div.row.tiles", {}, tiles.map((t) => h("button", { onclick: run(() => letter(t)) }, t))));
    const letter = async (t) => {
      if (put.length >= boxes) return;
      put = [...put, t];
      draw();
      if (put.length < boxes) return on(soundOf(t));
      const wrote = put.join("");
      await on(api(`api/pages/${made.page}/label`, { method: "POST", json: { text: wrote } }));
      easel.replaceChildren(art.scene(drawing, state.look, wrote, word));
      await saved(made, wrote === word ? `You wrote ${word}!` : `I can read that! It says ${word}.`);
    };
    draw();
    await say(`Do you want to write ${word}?`);
  };

  const saved = async (made, text) => {
    const more = made.full ? null : h("button.new", { onclick: once(async () => { await on(refresh()); studio(book); }) }, icon("plus"), "Another page");
    app.querySelector(".top .pages")?.remove();
    bar.replaceChildren(h("div.row", {}, pagesSoFar([...before, drawing], more),
      button(".go", "star", "Read my story", once(async () => { await on(refresh()); read(book); }))));
    await say(made.full ? `${text} Your story is full. Let’s read it!` : `${text} What happens next?`);
  };

  ready();
  await say(unfinished ? "Here’s your picture! Tell me the story!" : before.length ? "What happens next? Draw it, then tell me!" : "Draw a picture, then tell me the story!");
});

/** Small pictures of a story's pages, ending with the next one. */
const pagesSoFar = (drawings, next) => h("div.pages", {}, drawings.map((d) => h("div.small", {}, art.scene(d, state.look))), next);

// ---- The paint shop ----

const shop = run(async (tab) => {
  await refresh();
  const { look, shop: goods, owned, friends, drops, level } = state;
  const say = h("div.bubble", { "aria-live": "polite" }, tab === "fox" ? "How do I look?" : "Who’s in your story?");
  const card = (id, name, picture, thing, wearing) => {
    const mine = !thing || owned.includes(id), locked = !mine && level.level < (thing.level || 0);
    const label = wearing ? "On" : mine ? "Mine" : locked ? `Level ${thing.level}` : [art.drop(), String(thing.cost)];
    const pick = run(async () => {
      if (mine && !kindOf(id)) return on(speak(name));
      if (!mine && (locked || drops < thing.cost)) {
        say.textContent = "Read some more to get more paint!";
        return on(speak("Read some more to get more paint!"));
      }
      await on(api(`api/shop/${id}`, { method: "POST" }));
      await shop(tab);
      if (!mine) speak(tab === "fox" ? "I love it!" : `The ${name.toLowerCase()} is yours!`);
    });
    return h(`button.good${wearing ? ".on" : ""}${locked ? ".later" : ""}`, { onclick: pick }, h("div", {}, picture), name, h("small", {}, label));
  };
  const kindOf = (id) => (id in FREE ? FREE[id] : goods[id]?.kind === "friend" ? null : goods[id]?.kind);
  const wear = (id, name) => card(id, name, art.fox({ coat: look.coat, hat: "", extra: "", [kindOf(id)]: id }, name), goods[id], look[kindOf(id)] === id);
  const foxes = [
    ["orange", "Orange"], ["blue", "Blue"], ["purple", "Purple"], ["green", "Green"], ["pink", "Pink"],
    ["none-hat", "No hat"], ["beret", "Beret"], ["crown", "Crown"], owned.includes("flowers") && ["flowers", "Flowers"],
    ["none-extra", "Nothing"], ["scarf", "Scarf"], ["glasses", "Glasses"],
  ].filter(Boolean).map(([id, name]) => wear(id, name));
  const cast = Object.keys(art.FRIENDS).map((id) =>
    card(id, id[0].toUpperCase() + id.slice(1), art.friend(id, look), friends.includes(id) && !goods[id] ? null : goods[id], false));
  const tabButton = (name, text) => h("button.btn", { onclick: () => shop(name), "aria-pressed": String(tab === name), style: tab === name ? { background: "var(--gold)" } : {} }, text);
  const on = screen(
    h("div.top", {}, homeButton(), tabButton("fox", "Fox"), tabButton("friends", "Friends"), say, h("div.space"), paint()),
    h("div.shop", {}, buddy(), h("div.goods", {}, tab === "fox" ? foxes : cast)),
  );
});
const FREE = { orange: "coat", "none-hat": "hat", "none-extra": "extra" };

goHome();
