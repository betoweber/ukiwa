// What the strip over the game is set to. The overlay keeps it and is asked each time (/api/computer).
import { api, el, icon, iconButton, ja, msg, pair, segmented, t, toast } from "./common.js";
import { catchKeys, keycaps } from "./shortcut.js";

const TRANSLATIONS = [["show", msg("Shown")], ["tap", msg("When asked")], ["off", msg("Hidden")]];
// What each level in Study sets in the strip, and the names of those for who chose another one before.
const READS = { beginner: "romaji", intermediate: "kana", advanced: "none" };
const READINGS = { romaji: msg("Kana and romaji"), kana: msg("Kana"), none: msg("None") };
const SIZES = ["70", "85", "100", "115", "130"];
const GROUNDS = ["100", "90", "75", "60", "45", "30", "15"];
// What lies behind the small strip, to see how its letters take to it (overlay/tone.blood).
const BEHIND = [["dark", msg("Dark screen")], ["mixed", msg("Mixed screen")], ["light", msg("Light screen")]];
const GROUPS = [["chosen", "設定済み", msg("With a choice")], ["open", "起動中", msg("Open now")], ["late", "最近", msg("Used lately")]];
const WORDS = [["勇者", "ゆうしゃ", "noun"], ["よ", "", "particle"], ["この", "", "other"], ["村", "むら", "noun"], ["を", "", "particle"]];

const row = (japanese, name, ...body) => el("div", { class: "strip-row" }, el("h3", {}, pair(japanese, name)), el("div", {}, ...body));

// A bar with as many stops as there are values. `show` follows the hand, `pick` gets what it stays on.
function slider(name, kind, values, value, say, ends, show, pick) {
  const input = el("input", { type: "range", min: 0, max: values.length - 1, step: 1, "aria-label": name, onchange: () => pick(values[input.value]), oninput: () => moved() });
  const moved = () => {
    const part = i => i / (values.length - 1);
    input.style.setProperty("--at", part(input.value));
    // A bead on the bar for each stop, whole at both ends.
    input.style.setProperty("--dots", values.map((_, i) => `radial-gradient(circle at calc(12px + (100% - 24px) * ${part(i)}) 50%,var(--${i <= input.value ? "accent" : "edge"}) 3px,var(--surface) 3.5px,var(--surface) 5px,transparent 5.5px)`).join());
    input.setAttribute("aria-valuetext", say(values[input.value]));
    show(values[input.value]);
  };
  input.value = Math.max(0, values.indexOf(value));
  moved();
  return el("div", { class: "slider " + kind }, el("span", { lang: "ja", "aria-hidden": "true" }, ends), input, el("span", { lang: "ja", "aria-hidden": "true" }, ends));
}

// `facts` are the overlay's (GET /api/computer), `level` answers the one chosen in Study.
export function overlaySettings(facts, level) {
  let said = null, listening = null, programs = null, last = Promise.resolve();
  const box = el("section", { class: "overlay", id: "overlay" });

  // One change after the other, so that the last one stays.
  const change = (name, value) => last = last.then(async () => {
    try {
      const now = await api("computer", { [name]: value }, "PATCH");
      if (now.overlay) facts = now.overlay;
      if (!now.done) throw new Error(t("That did not work."));
      toast(t("Saved"));
    } catch (e) {
      toast(e.message);
      draw();
    }
  });

  // What came of a new shortcut stands beside it.
  async function choose(keys) {
    try {
      const now = await api("computer", { key: keys }, "PATCH");
      if (now.overlay) facts = now.overlay;
      said = now.done ? { text: t("Saved") } : { text: t("Another program already uses {keys}.", { keys }), wrong: true };
    } catch (e) { said = { text: e.message, wrong: true }; }
    drawKeys();
  }

  function listen() {
    listening = catchKeys(facts.key, keys => {
      listening = null;
      if (keys === facts.key) said = { text: t("This is already the shortcut."), wrong: true };
      if (keys && keys !== facts.key) choose(keys); else drawKeys();
    });
    said = null;
    drawKeys();
  }

  const keys = () => el("div", { class: "shortcut" }, ...facts.listens === "unbound"
    ? [el("p", { class: "soft" }, t("In your system's keyboard settings, bind the command “yomibento toggle” to a key."))]
    : [listening ? el("p", { class: "waiting", role: "status" }, t("Press the new keys… (Esc cancels)")) : keycaps(facts.key),
      listening ? null : iconButton("edit", t("Change"), { onclick: listen }),
      said ? el("p", { class: "said " + (said.wrong ? "error" : "soft"), role: "status" }, said.text) : null].filter(Boolean));

  function drawKeys() {
    const old = box.querySelector(".shortcut");
    if (!old) return;
    const held = old.contains(document.activeElement), made = keys();
    old.replaceWith(made);
    if (held) made.querySelector("button")?.focus({ preventScroll: true });
  }

  // Both bars change the same small strip over a small game.
  function look() {
    const strip = el("div", { class: "sample-strip", lang: "ja" }, WORDS.map(([word, kana, kind]) => el("span", { class: kind }, el("small", {}, kana), word)));
    let behind = "mixed", ground = Number(facts.ground);
    const sample = el("div", { class: "sample" });
    // The same choice the overlay makes from the screen: under 75 the letters are dark over light, and get an edge.
    const tone = () => {
      const milk = document.documentElement.dataset.look === "milk", dark = behind === "light" || behind === "mixed" && milk;
      sample.dataset.behind = behind;
      strip.dataset.flipped = ground < 75 && dark !== milk;
      strip.classList.toggle("edged", ground < 75);
      for (const dot of sample.querySelectorAll("button")) dot.setAttribute("aria-pressed", String(dot.value === behind));
    };
    strip.setAttribute("aria-hidden", "true");
    sample.append(strip, el("div", { class: "behind" }, BEHIND.map(([id, name]) =>
      el("button", { type: "button", value: id, "aria-label": t(name), title: t(name), onclick: () => { behind = id; tone(); } }))));
    tone();
    // Another theme turns the letters the other way.
    const watch = new MutationObserver(() => sample.isConnected ? tone() : watch.disconnect());
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-look"] });
    return el("div", { class: "strip-look" },
      row("大きさ", t("Size"), slider(t("Size"), "size", SIZES, facts.size, v => v + " %", "あ", v => strip.style.setProperty("--scale", v / 100), v => change("size", v))),
      row("背景", t("Background"), slider(t("Background"), "ground", GROUNDS, facts.ground, v => v + " %", "", v => { ground = Number(v); strip.style.setProperty("--ground", v + "%"); tone(); }, v => change("ground", v))),
      sample);
  }

  function readings() {
    const same = READS[level()] || "romaji";
    const all = [[same, t("Same as above")], ["unknown", t("Unknown words only")]];
    if (!all.some(([id]) => id === facts.reading)) all.push([facts.reading, t(READINGS[facts.reading])]);
    return segmented(t("Readings"), all, facts.reading, v => change("reading", v));
  }

  async function choice(p, to, button) {
    const before = { off: p.off, pause: p.pause };
    if (to === "open" || to === "never") p.off = to === "never"; else p.pause = to === "pause";
    drawRow(p, button);
    try {
      const now = await api("computer/programs", { id: p.id, to }, "PATCH");
      if (!now.done) throw new Error(t("That did not work."));
      toast(t("Saved"));
    } catch (e) {
      Object.assign(p, before);
      drawRow(p, button);
      toast(e.message);
    }
  }

  const toggle = (on, name, pick, more = {}) => el("button", { type: "button", class: "switch", role: "switch", "aria-checked": String(on), "aria-label": name, onclick: pick, ...more });

  function program(p) {
    const made = el("li", { class: p.off ? "off" : "" }, el("span", { class: "called", title: p.name }, p.name),
      toggle(!p.off, t("Open here: {name}", { name: p.name }), () => choice(p, p.off ? "open" : "never", 0)),
      p.lock ? el("span", { class: "locked", role: "img", tabindex: p.lock === "guard" ? 0 : -1, "aria-label": lock(p), title: lock(p) }, p.lock === "guard" ? icon("lock") : "—")
        : toggle(p.pause, t("Pause here: {name}", { name: p.name }), () => choice(p, p.pause ? "run" : "pause", 1), { disabled: p.off }));
    p.row = made;
    return made;
  }
  const lock = p => p.lock === "guard" ? t("{name}: known anti-cheat, never pauses", { name: p.name }) : t("{name}: cannot be paused", { name: p.name });
  function drawRow(p, button) {
    const old = p.row, held = old.contains(document.activeElement);
    old.replaceWith(program(p));
    if (held) p.row.querySelectorAll("button")[button]?.focus({ preventScroll: true });
  }

  const head = (jp, name, n) => [ja(jp), " ", el("span", { class: "tr" }, `${name} · ${n}`)];
  function list() {
    if (!programs) return el("p", { class: "soft", role: "status" }, t("One moment…"));
    if (!programs.length) return el("p", { class: "soft" }, t("Open a game or use Ukiwa over a window, and it will show up here."));
    return el("div", { class: "programs" },
      el("div", { class: "columns", "aria-hidden": "true" }, el("span", {}), el("span", {}, pair("開く", t("Open here"))), el("span", {}, pair("停止", t("Pause here")))),
      GROUPS.map(([at, jp, name]) => {
        const some = programs.filter(p => p.at === at);
        if (!some.length) return null;
        const rows = el("ul", {}, some.map(program));
        return at === "late" ? el("details", { class: "less" }, el("summary", {}, ...head(jp, t(name), some.length)), rows)
          : [el("h4", {}, ...head(jp, t(name), some.length)), rows];
      }).flat());
  }

  function drawPrograms() {
    const old = box.querySelector(".program-list"), open = old?.querySelector("details")?.open;
    if (!old) return;
    old.replaceChildren(list());
    if (open && old.querySelector("details")) old.querySelector("details").open = true;
  }
  async function load() {
    const before = JSON.stringify(programs, (k, v) => k === "row" ? undefined : v);
    try { ({ programs } = await api("computer/programs")); } catch { programs ||= []; }
    if (JSON.stringify(programs) !== before) drawPrograms();
  }

  function draw() {
    box.replaceChildren(
      el("div", { class: "overlay-head" }, el("h2", { tabindex: -1 }, pair("オーバーレイ", t("Overlay"))), el("p", { class: "soft" }, t("Changes apply in the strip at once."))),
      el("div", { class: "strip-card" },
        row("ショートカット", t("Shortcut"), keys()),
        look(),
        row("訳", t("Translation"), segmented(t("Translation"), TRANSLATIONS.map(([id, name]) => [id, t(name)]), facts.translation, v => change("translation", v)),
          el("p", { class: "soft" }, t("Automatic (あ→A). It can be wrong."))),
        row("読み方", t("Readings"), readings())),
      el("div", { class: "strip-card" },
        el("h3", {}, pair("アプリ別", t("By program"))),
        el("div", {}, el("p", { class: "caution" }, icon("warning"), t("An anti-cheat can mistake a program that sits over the game for a cheat. In online games, use Ukiwa at your own risk.")),
          el("div", { class: "program-list" }, list()))));
  }
  draw();
  load();
  return {
    box, draw, load,
    // Asked again: changed in the strip's menu, or by another level.
    now(other) {
      if (listening || JSON.stringify(other) === JSON.stringify(facts)) return;
      facts = other;
      draw();
    },
    show() {
      box.scrollIntoView({ block: "start", behavior: "instant" });
      box.querySelector("h2").focus({ preventScroll: true });
    },
    leave: () => listening?.(),
  };
}
