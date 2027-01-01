// What both sides of the app share: building the page, talking to the server, speaking and recording.

/** h("button.big", {onclick}, "text", child…). Text always goes in as text, never as HTML. */
export function h(tag, props, ...children) {
  const [name, ...classes] = tag.split(".");
  const e = document.createElement(name || "div");
  if (classes.length) e.className = classes.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(e.style, v);
    else if (k === "value") e.value = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...children.flat().filter((c) => c != null && c !== false));
  return e;
}

export class ServerError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

export async function api(path, { method = "GET", json, body } = {}) {
  let r;
  try {
    r = await fetch(path, {
      method,
      ...(json !== undefined ? { body: JSON.stringify(json), headers: { "Content-Type": "application/json" } } : body ? { body } : {}),
    });
  } catch {
    throw new ServerError("Can't reach the server. Check that this device is on your home Wi-Fi or VPN, then reload the page.", 0);
  }
  if (!r.ok || !r.headers.get("content-type")?.includes("json")) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new ServerError(typeof detail === "string" ? detail : `The server had a problem (${r.status}).`, r.status);
  }
  return r.json();
}

// ---- Speaking ----

const player = new Audio();
let stopNow = null; // ends whatever is being said, quietly

export function hush() {
  speak.latest = null; // speech still on its way from the server is no longer wanted
  stopNow?.();
}

/** Play a sound to its end, or until hush(). `onTime` is called with the seconds so far. */
export function play(src, onTime) {
  hush();
  return new Promise((done, failed) => {
    let frame = 0;
    const url = src instanceof Blob ? URL.createObjectURL(src) : null;
    const finish = (error) => {
      if (stopNow !== finish) return;
      stopNow = null;
      cancelAnimationFrame(frame);
      player.onended = player.onerror = null;
      player.pause();
      if (url) URL.revokeObjectURL(url);
      if (error instanceof Error) failed(error);
      else done();
    };
    stopNow = finish;
    player.onended = () => finish();
    player.onerror = () => finish(new Error("That sound wouldn't play."));
    player.src = url || src;
    player.play().catch((e) => finish(e));
    if (onTime) {
      const tick = () => { onTime(player.currentTime); frame = requestAnimationFrame(tick); };
      tick();
    }
  });
}

const said = new Map();
/** Ask the server for this speech ahead of time, so there's no wait when it's needed. */
export function prepare(text, part) {
  const key = JSON.stringify([text, part]);
  if (!said.has(key)) {
    const p = api("api/say", { method: "POST", json: { text, ...part } }).then(async (s) => {
      const r = await fetch(s.sound); // into the browser's cache
      if (!r.ok) throw new ServerError("No sound", r.status);
      await r.blob();
      return s;
    });
    p.catch(() => said.delete(key));
    said.set(key, p);
  }
  return said.get(key);
}

/** For play(): calls `onWord` with each word's position as its time in `starts` comes. */
export const follow = (starts, onWord) => {
  let last = -1;
  return (t) => {
    const now = starts.findLastIndex((start) => start <= t + 0.03);
    if (now > last) onWord((last = now));
  };
};

/** Say it aloud. `onWord` gets the position of each word as it is spoken.
 *  `part` {start, stop} says only those words of the text, the way they sound in the whole of it. */
export async function speak(text, onWord, part) {
  hush();
  const alone = part ? text.split(/\s+/).slice(part.start, part.stop).join(" ") : text;
  const mine = {};
  speak.latest = mine;
  let s;
  try {
    s = await prepare(text, part);
  } catch {
    if (speak.latest === mine) await speakInBrowser(alone, onWord);
    return;
  }
  if (speak.latest !== mine) return;
  try {
    await play(s.sound, onWord && follow(s.times, onWord));
  } catch (e) {
    if (e.name === "NotAllowedError") return; // the browser wants a tap before any sound
    await speakInBrowser(alone, onWord);
  }
}

/** The browser's own voice, for when the server's isn't running. Only voices on this device: others send the words away. */
function speakInBrowser(text, onWord) {
  const synth = window.speechSynthesis;
  const voice = synth?.getVoices().filter((v) => v.localService && v.lang.startsWith("en")).sort((a, b) => b.default - a.default)[0];
  const words = text.split(/\s+/);
  return new Promise((done) => {
    let i = 0, timer = 0, bounded = false;
    const finish = () => {
      if (stopNow !== finish) return;
      stopNow = null;
      clearInterval(timer);
      synth?.cancel();
      done();
    };
    stopNow = finish;
    onWord?.(0);
    const step = () => { if (!bounded && ++i < words.length) onWord?.(i); else if (!voice && i >= words.length) finish(); };
    timer = setInterval(step, 420);
    if (!voice) return; // silent, but the words still light up in turn
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = 0.8;
    u.onboundary = (e) => {
      if (e.name && e.name !== "word") return;
      bounded = true;
      onWord?.(text.slice(0, e.charIndex).split(/\s+/).filter(Boolean).length);
    };
    u.onend = u.onerror = finish;
    synth.cancel();
    synth.speak(u);
    setTimeout(finish, 4000 + words.length * 900); // some browsers never say they've finished
  });
}
window.speechSynthesis?.getVoices(); // starts loading the list

// ---- Recording ----

let stream = null, context = null, analyser = null, recording = null;

export class NoMic extends Error {}

export async function openMic() {
  if (stream?.active) return;
  if (!window.isSecureContext || !navigator.mediaDevices || !window.MediaRecorder) throw new NoMic("This browser can't record sound.");
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: true, channelCount: 1 } });
  } catch (e) {
    throw new NoMic(e.name === "NotAllowedError" ? "The microphone is blocked. Allow it for this page in the browser's settings." : "No microphone was found.");
  }
  context ||= new AudioContext();
  await context.resume();
  analyser = context.createAnalyser();
  context.createMediaStreamSource(stream).connect(analyser);
}

export function closeMic() {
  recording?.cancel();
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
}

function loudness() {
  const data = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(data);
  return Math.sqrt(data.reduce((sum, x) => sum + x * x, 0) / data.length);
}

/**
 * Record until she stops talking. Resolves to the sound, or null if she stayed quiet or it was cancelled.
 * `wait`: seconds to wait for her to begin. `gap`: seconds of quiet that mean she's finished. `limit`: longest recording.
 * Returns {done, stop(), cancel()}; `onLevel` gets 0 to 1 for the picture on screen.
 */
export async function record({ wait = 6, gap = 0.9, limit = 8, onLevel } = {}) {
  await openMic();
  recording?.cancel();
  const type = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported(t));
  const rec = new MediaRecorder(stream, type ? { mimeType: type } : {});
  const parts = [];
  let spoke = 0, lastLoud = 0, floor = 0.01, timer = 0, keep = true;
  const began = performance.now();
  rec.ondataavailable = (e) => parts.push(e.data);
  const stop = () => { if (rec.state !== "inactive") rec.stop(); };
  const me = { stop, cancel: () => { keep = false; stop(); } };
  me.done = new Promise((done) => {
    rec.onstop = () => {
      clearInterval(timer);
      if (recording === me) recording = null;
      done(keep && spoke >= 2 && parts.length ? new Blob(parts, { type: rec.mimeType }) : null);
    };
  });
  recording = me;
  rec.start();
  timer = setInterval(() => {
    const now = performance.now(), loud = loudness();
    onLevel?.(Math.min(1, loud * 8));
    // The quietest it has been lately is the room; her voice stands well above that.
    floor = Math.min(floor * 1.02 + 0.00002, Math.max(loud, 0.002));
    if (loud > Math.max(0.012, floor * 3.5)) { spoke++; lastLoud = now; }
    const seconds = (now - began) / 1000;
    if (seconds > limit || (spoke < 2 ? seconds > wait : now - lastLoud > gap * 1000)) stop();
  }, 50);
  return me;
}
