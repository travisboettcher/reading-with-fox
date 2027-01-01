// Every picture in the app, drawn as SVG. All of it is fixed text from this file, never anything a person typed.

export const COATS = { orange: "#E8752A", blue: "#4F86C6", purple: "#8A63B8", green: "#4F9A66", pink: "#DB6F97" };
export const CRAYONS = {
  yellow: "#F7D65A", orange: "#E8752A", red: "#C2334D", pink: "#DB6F97", purple: "#8A63B8", blue: "#6FA8F0", green: "#5CBF7A",
  brown: "#8A5A33", black: "#1F2A44", white: "#FFFFFF",
};
export const FRIENDS = { fox: "fox", cat: "cat", snail: "snail", frog: "frog", rocket: "rocket", dragon: "dragon" };

const foxBody = (coat) => `<ellipse cx="150" cy="312" rx="98" ry="12" fill="#1F2A44" fill-opacity="0.12"/>
<path d="M205 290c60 6 92-34 78-84-6-22-22-34-34-30 8 34-10 60-52 70z" fill="${coat}"/>
<path d="M283 206c-6-22-22-34-34-30 4 16 2 30-6 42 16 8 32 4 40-12z" fill="#FFF8EA"/>
<path d="M92 306c-8-70 10-128 58-128s66 58 58 128z" fill="${coat}"/>
<path d="M118 306c-6-52 8-96 32-96s38 44 32 96z" fill="#FFF8EA"/>
<ellipse cx="112" cy="304" rx="24" ry="11" fill="#3A2E39"/>
<ellipse cx="188" cy="304" rx="24" ry="11" fill="#3A2E39"/>
<path d="M66 118 58 34c0-9 9-11 15-6l54 44z" fill="${coat}"/>
<path d="M234 118l8-84c0-9-9-11-15-6l-54 44z" fill="${coat}"/>
<path d="M76 88 72 52l30 26z" fill="#3A2E39"/>
<path d="M224 88l4-36-30 26z" fill="#3A2E39"/>
<path d="M150 58c58 0 98 34 98 76 0 24-46 70-98 70s-98-46-98-70c0-42 40-76 98-76z" fill="${coat}"/>
<path d="M150 204c-52 0-98-46-98-70 26-6 62 4 78 34 6 11 34 11 40 0 16-30 52-40 78-34 0 24-46 70-98 70z" fill="#FFF8EA"/>
<circle cx="110" cy="128" r="11" fill="#1F2A44"/><circle cx="114" cy="124" r="4" fill="#fff"/>
<circle cx="190" cy="128" r="11" fill="#1F2A44"/><circle cx="194" cy="124" r="4" fill="#fff"/>
<ellipse cx="150" cy="166" rx="13" ry="9" fill="#1F2A44"/>
<path d="M134 181q16 14 32 0" fill="none" stroke="#1F2A44" stroke-width="4" stroke-linecap="round"/>`;

const WEARS = {
  scarf: `<g><path d="M88 196c30 22 94 22 124 0l6 20c-34 24-102 24-136 0z" fill="#2B59C3"/><path d="M178 222l26-6 10 52-26 6z" fill="#2B59C3"/><path d="M184 246l26-6" stroke="#fff" stroke-width="5"/></g>`,
  glasses: `<g fill="none" stroke="#1F2A44" stroke-width="6"><circle cx="110" cy="128" r="25"/><circle cx="190" cy="128" r="25"/><path d="M135 126q15-9 30 0"/></g>`,
  beret: `<g><path d="M84 68c-8-34 42-52 88-44 44 8 52 34 32 44-34-10-86-10-120 0z" fill="#C2334D"/><path d="M150 24l5-15" stroke="#C2334D" stroke-width="7" stroke-linecap="round"/></g>`,
  crown: `<g><path d="M100 66 92 16l32 22 26-32 26 32 32-22-8 50c-30-9-70-9-100 0z" fill="#F5B82E"/></g>`,
  flowers: `<g stroke="#2F7A4B" stroke-width="7" fill="none"><path d="M84 76q66-46 132 0"/></g><g fill="#DB6F97"><circle cx="92" cy="68" r="14"/><circle cx="150" cy="48" r="16"/><circle cx="208" cy="68" r="14"/></g><g fill="#F7D65A"><circle cx="120" cy="54" r="12"/><circle cx="180" cy="54" r="12"/><circle cx="92" cy="68" r="5"/><circle cx="150" cy="48" r="6"/><circle cx="208" cy="68" r="5"/></g>`,
};

const OTHERS = {
  cat: `<path d="M118 130c34 0 36-40 20-56" fill="none" stroke="#77809A" stroke-width="13" stroke-linecap="round"/><path d="M42 146c-4-44 8-66 38-66s42 22 38 66z" fill="#8F98B2"/><path d="M38 66l-4-46 28 18h36l28-18-4 46c0 26-18 38-42 38S38 92 38 66z" fill="#8F98B2"/><circle cx="64" cy="64" r="7" fill="#1F2A44"/><circle cx="96" cy="64" r="7" fill="#1F2A44"/><path d="M74 78h12l-6 7z" fill="#DB6F97"/><path d="M20 74l28 4M20 90l28-4M140 74l-28 4M140 90l-28-4" stroke="#DDE2EE" stroke-width="3"/>`,
  frog: `<path d="M20 146c0-54 26-76 60-76s60 22 60 76z" fill="#4F9A66"/><circle cx="52" cy="54" r="22" fill="#4F9A66"/><circle cx="108" cy="54" r="22" fill="#4F9A66"/><circle cx="52" cy="52" r="12" fill="#fff"/><circle cx="108" cy="52" r="12" fill="#fff"/><circle cx="54" cy="52" r="6" fill="#1F2A44"/><circle cx="106" cy="52" r="6" fill="#1F2A44"/><path d="M46 92q34 26 68 0" fill="none" stroke="#1F2A44" stroke-width="5" stroke-linecap="round"/><path d="M52 146c0-22 12-32 28-32s28 10 28 32z" fill="#CFE8B8"/>`,
  rocket: `<path d="M64 120l16 36 16-36z" fill="#F5B82E"/><path d="M50 84l-24 40 28-4zM110 84l24 40-28-4z" fill="#C2334D"/><path d="M80 6c28 24 34 66 24 116H56C46 72 52 30 80 6z" fill="#DDE6F5"/><path d="M80 6c12 10 20 22 24 36H56c4-14 12-26 24-36z" fill="#C2334D"/><circle cx="80" cy="70" r="15" fill="#2B59C3"/>`,
  dragon: `<path d="M104 88l46-46-4 66zM56 88L10 42l4 66z" fill="#B79AD9"/><path d="M44 148c-4-46 8-68 36-68s40 22 36 68z" fill="#8A63B8"/><path d="M62 148c0-28 6-46 18-46s18 18 18 46z" fill="#F3D9A4"/><path d="M54 34L48 8l20 16zM106 34l6-26-20 16z" fill="#F5B82E"/><rect x="40" y="24" width="80" height="66" rx="32" fill="#8A63B8"/><circle cx="62" cy="50" r="7" fill="#1F2A44"/><circle cx="98" cy="50" r="7" fill="#1F2A44"/><path d="M62 70q18 12 36 0" fill="none" stroke="#1F2A44" stroke-width="5" stroke-linecap="round"/>`,
  snail: `<path d="M14 142h118c18 0 20-20 16-46l-6-38h-20l2 50H40c-12 6-20 20-26 34z" fill="#E9C48B"/><path d="M126 60l-6-28M142 60l6-28" stroke="#E9C48B" stroke-width="6" stroke-linecap="round"/><circle cx="120" cy="30" r="6" fill="#1F2A44"/><circle cx="148" cy="30" r="6" fill="#1F2A44"/><circle cx="72" cy="86" r="42" fill="#DB6F97"/><path d="M72 86m-24 0a24 24 0 1 1 24 24a13 13 0 1 1 6-24" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round"/>`,
};

const SOIL = `<ellipse cx="60" cy="102" rx="44" ry="8" fill="#7A5230"/>`;
const PLANTS = [
  `<ellipse cx="60" cy="95" rx="9" ry="6" fill="#E3C35F"/>`,
  `<path d="M60 100V72" stroke="#2F7A4B" stroke-width="6" stroke-linecap="round"/><path d="M60 78c-18 2-24-8-24-16 14-2 24 4 24 16zM60 74c0-12 10-18 24-16 0 8-6 18-24 16z" fill="#4F9A66"/>`,
  `<path d="M60 100V44" stroke="#2F7A4B" stroke-width="6" stroke-linecap="round"/><path d="M60 84c-20 2-28-8-28-18 16-2 28 6 28 18zM60 76c0-14 12-20 28-18 0 10-8 20-28 18z" fill="#4F9A66"/><path d="M60 22c13 10 13 24 0 30-13-6-13-20 0-30z" fill="#DB6F97"/>`,
  `<path d="M60 100V44" stroke="#2F7A4B" stroke-width="6" stroke-linecap="round"/><path d="M60 90c-20 2-28-8-28-18 16-2 28 6 28 18zM60 84c0-14 12-20 28-18 0 10-8 20-28 18z" fill="#4F9A66"/><g fill="#F5B82E"><circle cx="60" cy="16" r="13"/><circle cx="80" cy="30" r="13"/><circle cx="72" cy="52" r="13"/><circle cx="48" cy="52" r="13"/><circle cx="40" cy="30" r="13"/></g><circle cx="60" cy="36" r="12" fill="#C2334D"/>`,
];
export const STAGES = ["Seed", "Sprout", "Bud", "Flower"];

const ICONS = {
  home: `<path d="M4 15L16 4l12 11M8 13v14h16V13"/>`,
  camera: `<rect x="3" y="9" width="26" height="18" rx="4"/><path d="M11 9l2-4h6l2 4"/><circle cx="16" cy="18" r="5"/>`,
  mic: `<rect x="11" y="3" width="10" height="16" rx="5"/><path d="M6 15c0 13 20 13 20 0M16 25v5"/>`,
  sound: `<path d="M4 12v8h5l8 7V5l-8 7zM21 11q4 5 0 10M25 7q7 9 0 18"/>`,
  again: `<path d="M26 16a10 10 0 1 1-3-7M24 3v7h-7"/>`,
  find: `<circle cx="14" cy="14" r="9"/><path d="M21 21l8 8"/>`,
  no: `<path d="M7 7l18 18M25 7L7 25"/>`,
  next: `<path d="M5 16h21M18 7l9 9-9 9"/>`,
  back: `<path d="M27 16H6M14 7l-9 9 9 9"/>`,
  yes: `<path d="M5 17l8 8L27 8"/>`,
  help: `<path d="M11 11c0-8 11-7 11 0 0 5-6 5-6 10M16 27v.5"/>`,
  undo: `<path d="M12 5L5 12l7 7M6 12h12a8 8 0 0 1 0 16h-5"/>`,
  plus: `<path d="M16 5v22M5 16h22"/>`,
  star: `<path d="M16 3l4 9 9 1-7 6 2 10-8-5-8 5 2-10-7-6 9-1z"/>`,
};

function svg(box, body, label) {
  const holder = document.createElement("div");
  holder.innerHTML = `<svg viewBox="${box}">${body}</svg>`;
  const e = holder.firstChild;
  if (label) { e.setAttribute("role", "img"); e.setAttribute("aria-label", label); } else e.setAttribute("aria-hidden", "true");
  return e;
}

/** `look` is {coat, hat, extra} as the server names them. */
export const fox = (look, label = "Fox") =>
  svg("0 0 300 330", foxBody(COATS[look.coat] || COATS.orange) + (WEARS[look.extra] || "") + (WEARS[look.hat] || ""), label);
export const friend = (kind, look) => (kind === "fox" ? fox(look) : svg("0 0 160 160", OTHERS[kind], kind));
export const plant = (stage) => svg("0 0 120 110", SOIL + PLANTS[stage], STAGES[stage]);
export const icon = (name) => {
  const e = svg("0 0 32 32", ICONS[name]);
  e.classList.add("icon");
  return e;
};
export const drop = () => {
  const e = svg("0 0 24 30", `<path d="M12 2c6 9 9 13 9 18a9 9 0 0 1-18 0c0-5 3-9 9-18z" fill="#2B59C3"/>`);
  e.classList.add("drop");
  return e;
};
export const hills = () => {
  const e = svg("0 0 1180 300", `<path d="M0 100q260-120 560-40t620-60v310H0z" fill="#A9D2B4"/><path d="M0 210q300-70 620-10t560-30v140H0z" fill="#86BD96"/>`);
  e.setAttribute("preserveAspectRatio", "none");
  return e;
};

export const SCENE = { w: 780, h: 500, friend: 170 };
const NS = "http://www.w3.org/2000/svg";
export const linePath = (points) => {
  let d = `M${points[0]} ${points[1]}`;
  for (let i = 0; i < points.length; i += 2) d += `L${points[i]} ${points[i + 1]}`;
  return d;
};
export function lineOf({ colour, points }) {
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", linePath(points));
  p.setAttribute("stroke", CRAYONS[colour] || CRAYONS.black);
  return p;
}
export function placeFriend(e, x, y) {
  e.style.left = `${(x / SCENE.w) * 100}%`;
  e.style.top = `${(y / SCENE.h) * 100}%`;
}
/** A book page's photo, with the words on it that can light up: `places` has each word's shapes, or null. */
export function photo(src, { size: [w, h], places }) {
  const make = (name, props) => {
    const e = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(props)) e.setAttribute(k, v);
    return e;
  };
  const svg = make("svg", { viewBox: `0 0 ${w} ${h}`, class: "photo", role: "img", "aria-label": "The page of the book" });
  svg.append(make("image", { href: src, width: w, height: h }));
  const words = places.map((shapes) => {
    if (!shapes) return null;
    const word = make("g", { class: "spot" });
    word.append(...shapes.map((points) => make("polygon", { points: points.join(" ") })));
    svg.append(word);
    return word;
  });
  return { svg, words };
}

/** Her drawing. `label` is her own spelling, shown under the friend it names or at the bottom of the page. */
export function scene(drawing, look, label = "", word = "") {
  const box = document.createElement("div");
  box.className = "scene";
  const ink = document.createElementNS(NS, "svg");
  ink.setAttribute("viewBox", `0 0 ${SCENE.w} ${SCENE.h}`);
  ink.setAttribute("class", "ink");
  ink.setAttribute("role", "img");
  ink.setAttribute("aria-label", "Her drawing");
  ink.append(...drawing.lines.filter((l) => l.points.length > 1).map(lineOf));
  box.append(ink);
  let tagged = false;
  for (const f of drawing.friends) {
    const e = document.createElement("div");
    e.className = "friend";
    e.append(friend(f.kind, look));
    placeFriend(e, f.x, f.y);
    if (label && f.kind === word && !tagged) { e.append(tag(label)); tagged = true; }
    box.append(e);
  }
  if (label && !tagged) { const t = tag(label); t.classList.add("loose"); box.append(t); }
  return box;
}
function tag(text) {
  const t = document.createElement("span");
  t.className = "label";
  t.textContent = text;
  return t;
}
