export const $ = (s, root = document) => root.querySelector(s);

export function el(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k in e && k !== "lang" && typeof v !== "string") e[k] = v;
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...children.flat().filter(c => c != null && c !== false));
  return e;
}
export const ja = (text, cls = "") => el("span", { lang: "ja", class: cls }, text);
// A name in both languages. The Japanese comes first and larger: it is what is being learned.
export const pair = (japanese, meaning) => [ja(japanese), " ", el("span", { class: "tr" }, meaning)];

export const memory = {
  get: k => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } },
};

// English is written in the code and is also the key. pt.js has the Portuguese and is only
// fetched by those who choose it.
let portuguese = null;
export const locale = () => portuguese ? "pt-BR" : "en";
const fill = (text, values) => values ? text.replace(/\{(\w+)\}/g, (hole, name) => values[name] ?? hole) : text;
export const t = (text, values) => fill(portuguese?.[text] ?? text, values);
export const msg = text => text; // marks a text that is translated where it is shown
export const number = n => n.toLocaleString(locale());
export const plural = (n, one, many, values) => t(n === 1 ? one : many, { n: number(n), ...values });

// Changes the language of everything drawn from now on. Says whether it changed.
export async function speak(language) {
  const table = language === "pt" ? (await import("./pt.js").catch(() => null))?.default : null;
  if (table === undefined || table === portuguese) return false;
  portuguese = table;
  document.documentElement.lang = locale();
  memory.set("language", language);
  return true;
}

// A message of the server, which speaks English. One with a value in it is found by its pattern.
export function told(message) {
  if (!portuguese || portuguese[message]) return t(message);
  for (const key of Object.keys(portuguese)) {
    if (!key.includes("{")) continue;
    const pattern = key.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\w+)\}/g, "(?<$1>.+)");
    const found = message.match(new RegExp(`^${pattern}$`));
    if (found) return t(key, found.groups);
  }
  return message;
}

export async function api(path, body, method) {
  let r;
  try {
    r = await fetch("/api/" + path, body || method
      ? { method: method || "POST", headers: { "X-Yomibento": "1", "Content-Type": "application/json" }, body: JSON.stringify(body || {}) } : {});
  } catch {
    throw new Error(t(LOST));
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error ? told(data.error) : t("That did not work.")), { status: r.status });
  return data;
}

// The word with its reading above the kanji only: 食(た)べる, not (たべる) over 食べる.
export function ruby(word, kana, cls = "") {
  const span = el("span", { lang: "ja", class: cls });
  if (!kana || kana === word || !/[\u3400-\u9fff々]/.test(word)) {
    span.append(word);
    return span;
  }
  // Ruby does not wrap: a very long word gets its reading as a line of its own, above.
  if (word.length > 12) {
    span.append(el("span", { class: "over" }, kana), word);
    return span;
  }
  let start = 0, end = 0;
  while (start < word.length - 1 && word[start] === kana[start]) start++;
  while (end < word.length - start - 1 && word[word.length - 1 - end] === kana[kana.length - 1 - end]) end++;
  span.append(word.slice(0, start), el("ruby", {}, word.slice(start, word.length - end), el("rt", {}, kana.slice(start, kana.length - end))), word.slice(word.length - end));
  return span;
}

// One of the drawings in art/.
export const art = (name, cls = "") => el("img", { class: "art " + cls, src: `art/${name}.svg`, alt: "", loading: "lazy" });

// The drawing for a lost connection has to be here before the connection is lost.
let unplugged;
export function keepOffline() {
  if (unplugged) return;
  unplugged = new Image();
  unplugged.src = "art/offline.svg";
}
export function offline() {
  if (!unplugged) return art("offline");
  const picture = unplugged.cloneNode();
  picture.className = "art";
  picture.alt = "";
  return picture;
}
const LOST = msg("The app is not answering.");
export const trouble = message => message === t(LOST) ? offline() : art("oops");

// The circle a teacher draws around a right answer.
export function maru(cls = "") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", "maru " + cls);
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M58 9C32 4 8 24 8 52c0 24 20 40 44 39 25-1 41-19 40-43C91 24 72 8 47 11");
  path.setAttribute("pathLength", "1");
  svg.append(path);
  return svg;
}

// The way to the settings on a phone, where the tab bar has no room for them.
function gear() {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M10 5.4L10.3 2.9L13.7 2.9L14 5.4L15.2 5.9L17.3 4.4L19.6 6.7L18.1 8.8L18.6 10L21.1 10.3L21.1 13.7L18.6 14L18.1 15.2L19.6 17.3L17.3 19.6L15.2 18.1L14 18.6L13.7 21.1L10.3 21.1L10 18.6L8.8 18.1L6.7 19.6L4.4 17.3L5.9 15.2L5.4 14L2.9 13.7L2.9 10.3L5.4 10L5.9 8.8L4.4 6.7L6.7 4.4L8.8 5.9zM12 9a3 3 0 1 0 .01 0z");
  svg.append(path);
  return el("a", { class: "button gear", href: "#settings", "aria-label": t("Settings"), "aria-current": location.hash.startsWith("#settings") ? "page" : false }, svg);
}

export const heading = (japanese, title, ...extra) =>
  el("header", { class: "page-head" }, el("h1", {}, pair(japanese, title)), gear(), ...extra);

// A row of choices where one is on.
export function segmented(label, options, value, pick) {
  const group = el("div", { class: "segmented", role: "group", "aria-label": label });
  group.append(...options.map(([v, text]) => el("button", { type: "button", "data-value": v, "aria-pressed": String(v === value), onclick: e => {
    [...group.children].forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget)));
    pick(v);
  } }, text)));
  return group;
}

let timer;
export function toast(text, action, run) {
  const box = $("#toast");
  clearTimeout(timer);
  box.replaceChildren(el("span", {}, text), ...(action ? [el("button", { onclick: () => { box.replaceChildren(); run(); } }, action)] : []));
  timer = setTimeout(() => box.replaceChildren(), action ? 8000 : 4000);
}

// Removing happens at once; Undo brings the row back. `changed` redraws the list after either.
export async function remove(path, text, changed) {
  const act = async (url, method) => {
    try {
      await api(url, {}, method);
      await changed();
    } catch (e) { toast(e.message); }
  };
  await act(path, "DELETE");
  toast(text, t("Undo"), () => act(path + "/restore", "POST"));
}

// What a long list shows when it could not be fetched.
export const failed = (message, retry) => el("li", { class: "empty nothing", role: "alert" }, trouble(message), el("p", { class: "error" }, message), el("button", { onclick: retry }, t("Try again")));

// Brings a list in line with `items` without rebuilding it: rows that did not change stay as
// they are, so scrolling, focus and what was opened in them are kept.
export function reconcile(list, items, make) {
  const old = new Map([...list.children].map(row => [row.dataset.id, row]));
  items.forEach((item, i) => {
    let row = old.get(String(item.id));
    const signature = JSON.stringify(item);
    old.delete(String(item.id));
    if (!row || row.dataset.signature !== signature) {
      const made = make(item);
      made.dataset.id = item.id;
      made.dataset.signature = signature;
      if (row) {
        const focused = row.contains(document.activeElement);
        row.replaceWith(made);
        if (focused) made.querySelector("button")?.focus({ preventScroll: true });
      }
      row = made;
    }
    if (list.children[i] !== row) list.insertBefore(row, list.children[i] || null);
  });
  old.forEach(row => row.remove());
}

// The first `count` rows of a paged list, however many requests that takes.
export async function upTo(route, params, key, count) {
  const rows = [];
  let total = 0;
  do {
    const page = await api(route + "?" + new URLSearchParams({ ...params, limit: Math.min(1000, count - rows.length), offset: rows.length }));
    total = page.total;
    if (!page[key].length) break;
    rows.push(...page[key]);
  } while (rows.length < Math.min(count, total));
  return { rows, total };
}

// Calls `more` when the end of a long list comes near.
export function onReach(node, more) {
  const seen = new IntersectionObserver(entries => entries[0].isIntersecting && more(), { rootMargin: "600px" });
  seen.observe(node);
  return () => seen.disconnect();
}
export function debounce(run, ms = 250) {
  let wait;
  return (...args) => { clearTimeout(wait); wait = setTimeout(() => run(...args), ms); };
}
export const day = unix => new Date(typeof unix === "number" ? unix * 1000 : unix).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
export const shortDay = unix => new Date(typeof unix === "number" ? unix * 1000 : unix).toLocaleDateString(locale(), { day: "2-digit", month: "2-digit", year: "2-digit" });
export const origin = x => x.sentence || x.text ? t("Automatic translation") : "";

// Offline Japanese pronunciation via /api/speak (with Web Speech fallback when the voice is absent).
let audioPlayer = null, audioNode = null;
window.speechSynthesis?.getVoices(); // Chrome fills the list only after it is first asked for.
// `quiet`: nobody asked for it, so a browser that keeps pages silent until one is clicked may do so.
export function pronounce(text, node, quiet = false) {
  if (!text) return;
  if (audioPlayer) { audioPlayer.pause(); audioPlayer.currentTime = 0; }
  if (audioNode) audioNode.classList.remove("speaking");
  audioNode = node || null;
  if (audioNode) audioNode.classList.add("speaking");
  const done = () => { if (audioNode === node) { node?.classList.remove("speaking"); audioNode = null; } };
  const fallback = () => {
    if (audioPlayer !== a) return; // another word was asked for meanwhile
    // A browser without a Japanese voice would say nothing at all, and not tell.
    if (!window.speechSynthesis?.getVoices().some(v => v.lang.startsWith("ja"))) {
      done();
      return toast(t("Pronunciation voice is not installed."));
    }
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "ja-JP";
    u.onend = u.onerror = done;
    window.speechSynthesis.speak(u);
  };
  const a = new Audio("/api/speak?text=" + encodeURIComponent(text));
  audioPlayer = a;
  a.onended = done;
  a.onerror = fallback;
  a.play().catch(e => quiet && e.name === "NotAllowedError" ? done() : fallback());
}

const DRAWN = {
  speak: "M11 5L6 9H3v6h3l5 4V5zM15.5 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12",
  copy: "M9 9h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM4 16a2 2 0 0 1-1-2V5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2",
  done: "M5 12.5l4.5 4.5L19 7.5",
  translate: "M3 6h10M8 3.5V6M11 6c-1 4-4 7-7.5 8.5M5 8.5c1.2 2.6 3.2 4.6 6 6M12 20.5l4.5-10 4.5 10M13.6 17h5.8",
  remove: "M6.5 7l1 13h9l1-13M10 11v5.5M14 11v5.5|M4 7h16M9 7V4.5h6V7", // the lid moves by itself
  edit: "M4 20l1-4.5L16.5 4 20 7.5 8.5 19zM14 6.5l3.5 3.5",
  undo: "M8 5L4 9l4 4M4 9h10a5.5 5.5 0 0 1 0 11H9",
  add: "M12 5v14M5 12h14",
  report: "M6 21V4.5M6 5h12.5l-3 4.5 3 4.5H6",
  eye: "M2.5 12C4.8 7.5 8.1 5.5 12 5.5s7.2 2 9.5 6.5c-2.3 4.5-5.6 6.5-9.5 6.5S4.8 16.5 2.5 12zM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  close: "M6 6l12 12M18 6L6 18",
  table: "M3 4h18v16H3zM3 9h18M3 15h18M9 4v16",
  picture: "M3 4h18v16H3zM4 17l6-6 4 4 3-3 3 4M8 8v.01",
  send: "M3 11l17-7-6 16-3-7zM11 13l9-9",
  lines: "M4 3h16v13h-8l-5 5v-5H4zM8 8h8M8 12h6",
  back: "M19 12H5M11 6l-6 6 6 6",
  lock: "M5.5 11h13v9.5h-13zM8 11V7.5a4 4 0 0 1 8 0V11M12 15.5v.5",
  warning: "M12 4L2.5 20h19zM12 10v4.5M12 17v.01",
  save: "M5 4h11l4 4v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM8.5 4v4.5h6V4M8 20v-6h8v6",
};
export function icon(name) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.dataset.icon = name;
  svg.setAttribute("aria-hidden", "true");
  for (const part of DRAWN[name].split("|")) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", part);
    svg.append(path);
  }
  return svg;
}
export function speakButton(text, label) {
  return el("button", { type: "button", class: "speak", "aria-label": label || t("Listen"), title: label || t("Listen"), onclick: e => { e.stopPropagation(); pronounce(text, e.currentTarget); } },
    icon("speak"));
}
// A round button for what everybody knows by its picture; `label` is its name on hover and for a screen reader.
export const iconButton = (name, label, { class: more = "", ...props }) => el("button", { type: "button", class: "round " + more, "aria-label": label, title: label, ...props }, icon(name));

// Any other button: a drawing and short Japanese. What it means is its name for a screen reader, and with `captioned` stands small under it.
export const drawnButton = (name, japanese, label, { tag = "button", class: more = "", ...props }) =>
  el(tag, { ...(tag === "button" ? { type: "button" } : {}), class: "drawn " + more, "aria-label": label, title: label, ...props }, icon(name), ja(japanese));
export const captioned = button => el("div", { class: "captioned small" }, button, el("small", { "aria-hidden": "true" }, button.getAttribute("aria-label")));

// 保存 keeps a word, and turns into 保存済み. Both stand in the button, one of them unseen, so that it never changes its size.
const saveFace = () => [["save", "保存"], ["done", "保存済み"]].map(([drawn, text]) => el("span", { "aria-hidden": "true" }, icon(drawn), ja(text)));
export const saveButton = (label, { class: more = "", ...props }) => el("button", { type: "button", class: "save-word " + more, "aria-label": label, title: label, ...props }, saveFace());
export const savedLink = (id, more = "") => el("a", { class: "button saved save-word " + more, href: "#words/" + id, "aria-label": t("Saved. Open"), title: t("Saved. Open") }, saveFace());

async function toClipboard(text) {
  try { return await navigator.clipboard.writeText(text); } catch { /* refused, or not a secure address */ }
  // The old way copies only what is selected in the page.
  const before = document.activeElement, held = el("textarea", { class: "sr", readonly: true });
  held.value = text;
  document.body.append(held);
  held.select();
  const done = document.execCommand("copy");
  held.remove();
  before?.focus({ preventScroll: true });
  if (!done) throw new Error(t("The text could not be copied."));
}
export function copyButton(text) {
  let back;
  const button = iconButton("copy", t("Copy"), { class: "copy", onclick: async () => {
    try {
      await toClipboard(text);
      toast(t("Copied"));
      button.classList.add("done");
      clearTimeout(back);
      back = setTimeout(() => button.classList.remove("done"), 1800);
    } catch (e) { toast(e.message); }
  } });
  button.append(icon("done"));
  return button;
}
