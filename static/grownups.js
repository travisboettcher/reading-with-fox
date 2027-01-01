// The grown-ups page: add books, fix words, answer the listening, record letter sounds.

import * as art from "./art.js";
import { api, closeMic, h, play, record, speak } from "./core.js";

const $ = (id) => document.getElementById(id);
const API = "api/grownups";
const put = (path, json) => api(`${API}/${path}`, { method: "PUT", json });
const post = (path, json) => api(`${API}/${path}`, { method: "POST", json });
const remove = (path) => api(`${API}/${path}`, { method: "DELETE" });
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
let data = null;
const open = new Set(); // books whose pages are showing

function problem(text) {
  $("problem").textContent = text || "";
  $("problem").hidden = !text;
  if (text) $("problem").scrollIntoView({ block: "nearest" });
}
const guard = (fn) => async (...args) => {
  problem("");
  try {
    return await fn(...args);
  } catch (e) {
    problem(e.status === 0 ? "Can't reach the server. You may need to sign in again: reload the page." : e.message);
  }
};
/** Do something, then show the page as it is now. */
const change = (fn) => guard(async (...args) => { await fn(...args); await load(); });

/** A button that asks once more before it deletes. */
function deleteButton(text, sure, fn) {
  let armed = 0;
  const b = h("button.danger", { type: "button" }, text);
  b.onclick = () => {
    if (armed) { clearTimeout(armed); armed = 0; b.disabled = true; return fn(); }
    b.textContent = sure;
    armed = setTimeout(() => { armed = 0; b.textContent = text; }, 5000);
  };
  return b;
}

async function load() {
  data = await api(API);
  const { summary, level } = data;
  $("summary").textContent = summary.tried
    ? `She has tried ${plural(summary.tried, "word")}, finished ${plural(summary.books, "book")}, and read ${plural(summary.alone, "different word")} on her own. She’s on level ${level.level}.`
    : "She hasn’t read any words yet. The letter garden comes first: a word can be hers once she has picked out all its sounds on two different days.";
  clips();
  books();
  words();
  sounds();
  recordings();
  said();
  settings();
}

function clips() {
  $("clips-section").hidden = !data.clips.length;
  $("clips-note").textContent = `I wasn’t sure about these. Your answers correct her record. Recordings are deleted after ${data.clip_days} days.`;
  $("clips").replaceChildren(...data.clips.map((c) => h("div.item", {},
    h("button", { "aria-label": `Play her saying ${c.word}`, onclick: guard(() => play(`${API}/clips/${c.id}`)) }, "Play"),
    h("div.grow", {}, h("b", {}, c.word), h("small", {}, c.heard ? `Sounded like “${c.heard}”` : "Couldn’t make it out")),
    h("button", { onclick: change(() => post(`clips/${c.id}`, { got_it: true })) }, "She got it"),
    h("button", { onclick: change(() => post(`clips/${c.id}`, { got_it: false })) }, "Not yet"))));
}

function pageRow(p, n, story) {
  const text = h("textarea", { rows: 3, "aria-label": `Words on page ${n + 1}`, value: p.text, placeholder: story ? "Listen, then type exactly what she said" : "No words were found on this page" });
  const save = h("button.primary", { disabled: true, onclick: change(() => put(`pages/${p.id}`, { text: text.value })) }, "Save");
  text.oninput = () => { save.disabled = text.value === p.text; };
  return h("div.page", {},
    h("div.thumb", {}, p.drawing ? art.scene(p.drawing, data.settings, p.label || "") : p.picture ? h("img", { src: `api/pages/${p.id}/picture?v=${p.picture}`, alt: `Page ${n + 1}`, loading: "lazy" }) : null),
    h("div.edit", {}, p.to_fix ? h("div.warn", {}, "This page needs its words typed in") : null, text,
      h("div.line", {}, save,
        p.picture && h("button", { onclick: guard(async (e) => {
          const b = e.target;
          b.disabled = true;
          try { text.value = (await post(`pages/${p.id}/look`)).text; text.oninput(); } finally { b.disabled = false; }
        }) }, "Read the photo again"),
        p.picture && h("button", { onclick: guard(async (e) => {
          const b = e.target;
          b.disabled = true;
          if (p.trimmed) await post(`pages/${p.id}/whole`);
          else if (!(await post(`pages/${p.id}/trim`)).trimmed) return void (b.textContent = "Nothing to trim");
          await load();
        }) }, p.trimmed ? "Use the whole photo" : "Trim to the page"),
        p.voice && h("button", { onclick: guard(() => play(`api/pages/${p.id}/voice`)) }, "Hear her tell it"),
        deleteButton("Delete page", "Press again to delete it", change(() => remove(`pages/${p.id}`))))));
}

function bookRow(b) {
  const story = b.kind === "story", fix = b.pages.filter((p) => p.to_fix).length;
  const title = h("input", { value: b.title, maxlength: 80, "aria-label": "Title" });
  const more = h("input", { type: "file", accept: "image/*", multiple: true, hidden: true, onchange: (e) => scan([...e.target.files], b.id) });
  const d = h("details", { open: open.has(b.id) || fix > 0 },
    h("summary", {}, `${b.title} (${plural(b.pages.length, "page")})`, fix ? h("span.warn", {}, " needs your help") : null, b.ready ? null : h("span.warn", {}, " isn’t finished yet")),
    h("div.line", {}, h("div.grow", { style: { flex: "1 1 200px" } }, title), h("button", { onclick: change(() => put(`books/${b.id}`, { title: title.value })) }, "Rename"),
      !story && h("label.button", {}, "Add pages", more),
      !b.ready && h("button.primary", { onclick: change(() => post(`books/${b.id}/finish`)) }, "Put it on her shelf"),
      !story && b.pages.some((p) => p.picture && !p.trimmed) && h("button", { onclick: guard(async (e) => {
        const button = e.target, pages = b.pages.filter((p) => p.picture && !p.trimmed);
        button.disabled = true;
        for (const [i, p] of pages.entries()) {
          button.textContent = `Trimming ${i + 1} of ${pages.length}…`;
          await post(`pages/${p.id}/trim`);
        }
        await load();
      }) }, "Trim the photos"),
      deleteButton(story ? "Delete story" : "Delete book", story ? "Press again: her recording goes too" : "Press again to delete it", change(() => remove(`books/${b.id}`)))),
    b.pages.map((p, n) => pageRow(p, n, story)));
  d.addEventListener("toggle", () => (d.open ? open.add(b.id) : open.delete(b.id)));
  return d;
}

function books() {
  for (const [id, kind, none] of [["shelf", "book", "No books yet. Add one above."], ["stories", "story", "No stories yet. She makes them with “Make a story”."]]) {
    const some = data.books.filter((b) => b.kind === kind);
    $(id).replaceChildren(...(some.length ? some.map(bookRow) : [h("p.note", {}, none)]));
  }
}

/** Big phone photos are shrunk here first, so a whole book uploads quickly. */
async function shrink(file) {
  let picture;
  try {
    picture = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return file; // the server may still be able to open it
  }
  const scale = Math.min(1, 1800 / Math.max(picture.width, picture.height));
  const c = h("canvas", { width: Math.round(picture.width * scale), height: Math.round(picture.height * scale) });
  c.getContext("2d").drawImage(picture, 0, 0, c.width, c.height);
  return new Promise((ok) => c.toBlob((b) => ok(b || file), "image/jpeg", 0.9));
}

let scanning = false;
const scan = guard(async (files, book) => {
  if (!files.length || scanning) return;
  scanning = true;
  $("photos").disabled = true;
  let done = 0, blank = 0;
  try {
    if (!book) {
      const n = data.books.filter((b) => b.kind === "book").length + 1;
      book = (await post("books", { title: $("title").value.trim() || `Book ${n}` })).book;
    }
    open.add(book);
    for (const file of files) {
      $("scanning").textContent = `Finding the words on page ${done + 1} of ${files.length}…`;
      const { text } = await api(`${API}/scan?book=${book}`, { method: "POST", body: await shrink(file) });
      done++;
      if (!text) blank++;
    }
    $("title").value = "";
  } finally {
    scanning = false;
    $("photos").disabled = false;
    $("scanning").textContent = done ? `Added ${plural(done, "page")}. ${blank ? `${plural(blank, "page")} had no words I could find. ` : ""}Check the words below.` : "";
    await load();
  }
});
$("photos").onchange = (e) => { const files = [...e.target.files]; e.target.value = ""; scan(files); };

function words() {
  const next = (w) => (w.due <= data.today ? "Next time it’s on a page" : `After ${new Date(`${w.due}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "long" })}`);
  $("words").replaceChildren(data.words.length
    ? h("table", {}, h("thead", {}, h("tr", {}, ["Word", "On her own", "Asked again"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, data.words.map((w) => h("tr", {}, h("th", { scope: "row" }, w.word), h("td", {}, `${w.alone} of ${plural(w.tried, "time")}`), h("td", {}, next(w))))))
    : h("p.note", {}, "Words appear here as she reads them."));
}

function sounds() {
  $("sounds").replaceChildren(...data.sounds.map((s) => {
    const known = s.stage >= 2;
    return h(known ? "button.on" : "button", { "aria-pressed": String(known), title: `${art.STAGES[s.stage]}, like ${s.like}`, onclick: change(() => put(`sounds/${s.id}`, { known: !known })) }, s.id);
  }));
}

let taking = null;
function recordings() {
  $("recordings").replaceChildren(...data.sounds.map((s) => {
    const b = h("button", {}, s.recorded ? "Again" : "Record");
    b.onclick = guard(async () => {
      if (taking) return taking.stop();
      try {
        taking = await record({ wait: 5, gap: 0.5, limit: 4 });
        b.textContent = "Listening…";
        b.classList.add("recording");
        const sound = await taking.done;
        if (!sound) throw new Error(`I didn’t hear anything for “${s.id}”. Try again, a little louder.`);
        await api(`${API}/sounds/${s.id}/recording`, { method: "POST", body: sound });
        await play(sound);
      } finally {
        taking = null;
        closeMic();
        await load();
      }
    });
    return h("div.item", {}, h("b", {}, s.id), h("span.grow", {}, `${s.at_end ? "ends" : "as in"} ${s.like}`),
      s.recorded && h("button.quiet", { "aria-label": `Play ${s.id}`, onclick: guard(() => play(`api/sounds/${s.id}?v=${s.recorded}`)) }, "Play"), b);
  }));
}

function said() {
  $("said").replaceChildren(...data.said_like.map((s) => h("div.item", {},
    h("b", {}, s.word), h("span.grow", {}, `said like “${s.like}”`),
    h("button", { "aria-label": `Hear ${s.like}`, onclick: guard(() => speak(s.like)) }, "Hear it"),
    h("button", { "aria-label": `Say ${s.word} as it’s spelled`, onclick: change(() => remove(`said/${encodeURIComponent(s.word)}`)) }, "Remove"))));
}
$("hear-said").onclick = guard(async () => { if ($("said-as").reportValidity()) await speak($("said-as").value.trim()); });
$("say-like").onsubmit = (e) => {
  e.preventDefault();
  change(async () => {
    await put("said", { word: $("said-word").value, like: $("said-as").value });
    e.target.reset();
  })();
};

function settings() {
  $("per-page").replaceChildren($("per-page").firstElementChild, ...[1, 2, 3].map((n) =>
    h(data.settings.per_page === n ? "button.on" : "button", { "aria-pressed": String(data.settings.per_page === n), onclick: change(() => put("settings", { per_page: n })) }, String(n))));
  $("her-voice").checked = data.settings.her_voice;
  $("listening").textContent = `${data.checks_words ? "The app listens to the words she reads." : "The app isn’t listening to her words yet, so sit beside her and tap whether she read each one."} ${
    data.writes_stories ? "It writes down her stories." : "It can’t write down her stories yet: they’re recorded, and you type the words above."}`;
}
$("her-voice").onchange = change((e) => put("settings", { her_voice: e.target.checked }));

guard(load)();
