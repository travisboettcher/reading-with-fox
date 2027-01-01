// A camera that waits for a page: it looks for words, and takes the picture once it has been held steady on them.

import { api, h } from "./core.js";

const EVERY = 150; // milliseconds between looks at how much the picture moves
// How different the picture is, out of 255. A hand that shakes by 2% of the picture's width makes about 8, another page about 25.
const MOVED = 9; // since it came to rest: the camera has moved
const CHANGED = 16; // since the last photo: this can be a new page
const BLURRY = 4; // since the last look: too fast for a sharp photo
const STEADY = 1200; // milliseconds of holding still before the picture is taken
const TINY = [24, 14];

/** How different two tiny pictures are. Each is compared with its own brightness, which the camera keeps adjusting. */
export function difference(a, b) {
  let meanA = 0, meanB = 0, sum = 0;
  for (let i = 0; i < a.length; i++) { meanA += a[i]; meanB += b[i]; }
  const brighter = (meanB - meanA) / a.length;
  for (let i = 0; i < a.length; i++) sum += Math.abs(b[i] - a[i] - brighter);
  return sum / a.length;
}

const canvas = (w, h_) => Object.assign(document.createElement("canvas"), { width: w, height: h_ });

/**
 * Start the camera. `onPage(photo)` is called with each picture it takes by itself, and not again until the view has changed.
 * `onSight(words)` is called when it starts or stops seeing words.
 * Returns {view, take(), pause(), resume(again), close()}. Throws if there's no camera or it isn't allowed.
 */
export async function openCamera({ onPage, onSight }) {
  if (!navigator.mediaDevices) throw new Error("No camera");
  const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 2560 }, height: { ideal: 1440 } } });
  const video = h("video", { autoplay: true, playsinline: true, muted: true });
  video.muted = true;
  video.srcObject = stream;
  const marks = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  marks.setAttribute("class", "marks");
  const view = h("div.finder", {}, video, marks);
  const small = canvas(...TINY), pen = small.getContext("2d", { willReadFrequently: true });
  let resting = null, since = 0, before = null; // the view it is being held on, and since when
  let words = 0, looked = 0, looking = false, taken = null, paused = false, closed = false, lock = null;

  const tiny = () => {
    pen.imageSmoothingQuality = "high";
    pen.drawImage(video, 0, 0, ...TINY);
    const { data } = pen.getImageData(0, 0, ...TINY);
    const grey = new Float32Array(data.length / 4);
    for (let i = 0; i < grey.length; i++) grey[i] = 0.3 * data[i * 4] + 0.6 * data[i * 4 + 1] + 0.1 * data[i * 4 + 2];
    return grey;
  };
  const picture = (side, quality) => {
    const scale = Math.min(1, side / Math.max(video.videoWidth, video.videoHeight));
    const c = canvas(Math.round(video.videoWidth * scale), Math.round(video.videoHeight * scale));
    c.getContext("2d").drawImage(video, 0, 0, c.width, c.height);
    return new Promise((ok) => c.toBlob((blob) => ok({ blob, width: c.width, height: c.height }), "image/jpeg", quality));
  };
  const show = (boxes, width = 1, height = 1) => {
    marks.setAttribute("viewBox", `0 0 ${width} ${height}`);
    marks.replaceChildren(...boxes.map((points) => {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
      p.setAttribute("points", points.join(" "));
      return p;
    }));
    if (!!boxes.length !== !!words) onSight?.(boxes.length);
    words = boxes.length;
  };
  const look = async (held) => {
    looking = true;
    try {
      const { blob, width, height } = await picture(736, 0.8);
      const seen = await api("api/glance", { method: "POST", body: blob });
      if (!closed && !paused && resting === held) show(seen.words, width, height);
    } catch { /* the button still works */ } finally {
      looking = false;
      looked = performance.now();
    }
  };
  const take = async () => {
    if (!video.videoWidth) return null;
    taken = tiny();
    view.classList.remove("flash");
    void view.offsetWidth; // so the flash plays again
    view.classList.add("flash");
    show([]);
    return (await picture(2560, 0.92)).blob;
  };

  const timer = setInterval(() => {
    if (paused || !video.videoWidth) return;
    const now = performance.now(), seen = tiny(), calm = before && difference(before, seen) < BLURRY;
    before = seen;
    if (taken && difference(taken, seen) > CHANGED) taken = null;
    if (!resting || difference(resting, seen) > MOVED) {
      [resting, since, looked] = [seen, now, 0];
      if (words) show([]);
      return;
    }
    if (taken) return; // still the page it has just taken
    if (now - since > 400 && !looking && now - looked > 900) look(resting);
    if (words && calm && now - since > STEADY) take().then((photo) => photo && !closed && onPage(photo));
  }, EVERY);

  const awake = async () => { try { lock = await navigator.wakeLock?.request("screen"); } catch { /* the screen may go dark */ } };
  awake();
  return {
    view, take,
    pause() { paused = true; show([]); },
    /** `again`: the page it has just taken counts as a new one. */
    resume(again) { paused = false; resting = null; if (again) taken = null; video.play().catch(() => {}); },
    close() {
      closed = true;
      clearInterval(timer);
      lock?.release().catch(() => {});
      stream.getTracks().forEach((t) => t.stop());
    },
  };
}
