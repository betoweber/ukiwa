// What was read in games, newest first. The words of a line open their meaning, as in the overlay.
import { api, art, copyButton, day, debounce, el, failed, heading, icon, iconButton, ja, locale, memory, msg, onReach, pair, plural, reconcile, remove, ruby, saveButton, savedLink, segmented, shortDay, speakButton, t, toast, upTo } from "./common.js";
import { kanjiBlock, senses } from "./entry.js";
import { kanaField } from "./kana-input.js";
import { reportLine } from "./report.js";

const PAGE = 50;
// The reader's names for kinds of word, as the colours of the overlay group them.
const KINDS = { "名詞": ["noun", msg("noun")], "代名詞": ["noun", msg("pronoun")], "接頭辞": ["noun", msg("prefix")], "接尾辞": ["noun", msg("suffix")],
  "動詞": ["verb", msg("verb")], "形容詞": ["adjective", msg("adjective")], "形状詞": ["adjective", msg("na-adjective"), "ナ形容詞"],
  "助詞": ["particle", msg("particle")], "助動詞": ["particle", msg("auxiliary")],
  "副詞": ["other", msg("adverb")], "連体詞": ["other", msg("pre-noun word")], "接続詞": ["other", msg("conjunction")], "感動詞": ["other", msg("interjection")] };
const colour = w => KINDS[w.type]?.[0] || "other";
const inMine = both => both[locale() === "pt-BR" ? 1 : 0];
// The particles は and へ are written with one kana and said with another.
const spoken = w => w.type === "助詞" ? w.surface.replace(/は$/, "わ").replace(/へ$/, "え") : w.kana || w.surface;
let kept = "";

// The text of a piece of this page without readings, buttons and hidden translations, each paragraph on a line of its own.
function selected(piece, covered) {
  if (covered) for (const hidden of piece.querySelectorAll(".translation:not(.shown)")) hidden.remove();
  for (const extra of piece.querySelectorAll("rt, .over, .kind, .untranslated, .meta, .pages, .card-save, .close")) extra.remove();
  for (const space of piece.querySelectorAll("[data-text]")) space.textContent = space.dataset.text;
  for (const block of piece.querySelectorAll("p, li, .card-head")) block.append("\n");
  return piece.textContent.replace(/\n{2,}/g, "\n").trim();
}

export default async function lines(box, app) {
  let loaded = [], total = 0, turn = 0, loading = false;
  const count = el("p", { class: "soft count", role: "status" });
  const list = el("ul", { class: "lines covered" });
  const end = el("div", { class: "end" });
  const query = el("input", { type: "search", "aria-label": t("Search lines"), placeholder: t("Search lines"), value: kept });
  query.addEventListener("input", debounce(() => { if (kept !== query.value.trim()) { kept = query.value.trim(); load(true); } }));
  // Hidden at every visit: trying first is the exercise.
  const cover = el("label", { class: "check" }, el("input", { type: "checkbox", checked: true, onchange: e => {
    list.classList.toggle("covered", e.target.checked);
    if (e.target.checked) {
      for (const shown of list.querySelectorAll(".translation.shown")) shown.classList.remove("shown");
      for (const ask of list.querySelectorAll(".ask")) ask.setAttribute("aria-expanded", "false");
    }
  } }), t("Hide translations until clicked"));

  // From the form that was read down to the dictionary's, with the rule that leads from each to the next.
  const ladder = (steps, asRead) => el("ol", { class: "ladder" }, steps.map(([form, ending, rule, meaning], i) => {
    const marked = ending && form.endsWith(ending);
    return el("li", {},
      el("div", { class: "rung" }, el("span", { class: "form", lang: "ja" }, marked ? form.slice(0, -ending.length) : form, marked ? el("b", {}, ending) : ""), el("span", { class: "means", lang: "en" }, meaning), speakButton(i ? form : asRead, `${t("Listen")} ${form}`)),
      rule ? el("p", { class: "rule" }, "↓ " + inMine(rule)) : "");
  }));

  // The word under a line: its meanings one dictionary entry at a time, its sound, and saving it.
  function card(s, w, close) {
    const ids = w.entries || [], pages = el("div", { class: "pages" }), body = el("div", { class: "card-body" });
    const box = el("div", { class: "line-word", "data-kind": colour(w), role: "group", "aria-label": w.surface });
    const save = el("span", { class: "card-save" });
    const [, kind, own = w.type] = KINDS[w.type] || [];
    let at = 0;
    async function show(index) {
      at = index;
      pages.replaceChildren(...(ids.length > 1 ? [
        el("button", { class: "quiet", "aria-label": t("Previous meaning"), disabled: !at, onclick: () => show(at - 1) }, "‹"),
        el("span", {}, `${at + 1}/${ids.length}`),
        el("button", { class: "quiet", "aria-label": t("Next meaning"), disabled: at === ids.length - 1, onclick: () => show(at + 1) }, "›")] : []));
      if (!ids.length) return;
      try {
        const entry = await api("entry/" + ids[index]);
        if (at !== index) return;
        const spelled = entry.kanji[0] && !entry.senses[0].misc?.includes("uk") ? entry.kanji[0] : entry.kana[0];
        body.replaceChildren(
          spelled !== w.surface || ids.length > 1 ? el("p", { class: "from" }, ja(spelled, "headword"), entry.kana[0] !== spelled && ja(entry.kana[0], "soft")) : "",
          senses(entry, 4), ...(entry.kanji_info.length ? [el("details", {}, el("summary", {}, t("Kanji in this word")), ...kanjiBlock(entry.kanji_info).slice(1))] : []));
        const button = saveButton(t("Save {word}", { word: spelled }), { class: "primary", onclick: async () => {
          button.disabled = true;
          try {
            await api("words", { entry: entry.id, word: w.base || w.surface, sentence: s.text, translation: s.translation });
            button.replaceWith(savedLink(entry.id, "just-saved"));
            toast(t("Saved {word}", { word: spelled }));
            app.refresh();
          } catch (e) { button.disabled = false; toast(e.message); }
        } });
        save.replaceChildren(entry.saved ? savedLink(entry.id) : button);
      } catch (e) { body.replaceChildren(el("p", { class: "error" }, e.message)); }
    }
    // The steps of a conjugated word say more than the notes on its endings, and take their place.
    const steps = w.ladder?.length ? w.ladder : null;
    const notes = [w.note && [w.surface, w.note], ...(steps ? [] : w.parts || [])].filter(Boolean);
    box.append(
      el("div", { class: "card-head" },
        el("div", { class: "card-word" }, ruby(w.surface, w.kana, "headword"), app.romaji() && w.romaji ? el("span", { class: "romaji" }, w.romaji) : "",
          kind ? el("span", { class: "kind" }, pair(own, t(kind))) : ""),
        speakButton(spoken(w), t("Listen")), pages, save,
        iconButton("close", t("Close"), { class: "quiet close", onclick: close })),
      notes.length ? el("ul", { class: "notes" }, notes.map(([text, note]) => el("li", {}, ja(text), " ", inMine(note)))) : "",
      steps ? ladder(steps, spoken(w)) : "",
      body);
    if (!ids.length && !notes.length) body.append(el("p", { class: "soft" }, t("No dictionary entry.")));
    show(0);
    return box;
  }

  function text(s) {
    if (!s.words) return [el("p", { class: "line", lang: "ja" }, s.text)];
    const place = el("div", { class: "word-place" });
    let open = null;
    const close = () => { open?.setAttribute("aria-expanded", "false"); open?.focus({ preventScroll: true }); open = null; place.replaceChildren(); };
    const tile = w => !w.type ? el("span", { class: "plain" }, w.surface) : el("button", { class: "tile", "data-kind": colour(w), "aria-expanded": "false", onclick: e => {
      const pressed = e.currentTarget;
      if (open === pressed) return close();
      open?.setAttribute("aria-expanded", "false");
      open = pressed;
      pressed.setAttribute("aria-expanded", "true");
      place.replaceChildren(card(s, w, close));
    } }, ruby(w.surface, w.kana));
    // The line's own spaces and breaks stand between the words, as they did on the screen.
    let at = 0;
    const spread = [];
    for (const w of s.words) {
      if (!w.surface.trim()) continue;
      const from = s.text.indexOf(w.surface.trim(), at);
      if (from >= 0) {
        const between = s.text.slice(at, from);
        if (spread.length && between.includes("\n")) spread.push(el("span", { class: "break", "data-text": between }));
        else if (spread.length && /\s/.test(between)) spread.push(el("span", { class: "gap", "data-text": between }));
        at = from + w.surface.trim().length;
      }
      spread.push(tile(w));
    }
    return [el("p", { class: "line tiles", lang: "ja" }, spread), place];
  }

  // All of the line at once; only where its words are there to give the readings.
  const listen = s => s.words && speakButton(s.words.map(spoken).join(""));

  const row = s => {
    const said = s.translation && el("p", { class: "translation" }, s.translation);
    const read = s.seen > 1 ? plural(s.seen, "read {n} time", "read {n} times") : "";
    return el("li", {}, ...text(s),
      el("div", { class: "line-actions" }, listen(s), copyButton(s.text),
        said ? iconButton("translate", t("Show translation"), { class: "ask", "aria-expanded": "false", onclick: e => e.currentTarget.setAttribute("aria-expanded", String(said.classList.toggle("shown"))) })
          : el("p", { class: "soft untranslated" }, t("No translation."))),
      said || "",
      // On a phone the two buttons stand as a column at the side of the line, and the count under them.
      el("div", { class: "soft meta" },
        el("span", { class: "when" }, el("span", { title: day(s.at) }, shortDay(s.at)),
          s.source ? el("span", { class: "from", title: s.source }, s.source) : ""),
        read ? el("span", { class: "seen", title: read }, icon("eye"), el("span", { "aria-hidden": "true" }, String(s.seen)), el("span", { class: "sr" }, read)) : "",
        el("span", { class: "rail" },
          iconButton("report", t("Report a problem"), { class: "quiet", onclick: () => reportLine(s) }),
          iconButton("remove", t("Remove this line"), { class: "quiet danger", onclick: () => remove("sentences/" + encodeURIComponent(s.id), t("Line removed"), refresh) }))));
  };

  // What was selected with the mouse, as it was on the screen: the page has a box for each word and its reading above.
  const copying = e => {
    const chosen = getSelection();
    if (!chosen.rangeCount || chosen.isCollapsed || !chosen.getRangeAt(0).intersectsNode(list) || e.target.closest?.("input") || e.target.closest?.("textarea")) return;
    // Of a selection that goes past the lines, such as all of the page, only the lines.
    const part = chosen.getRangeAt(0).cloneRange();
    if (!list.contains(part.startContainer)) part.setStart(list, 0);
    if (!list.contains(part.endContainer)) part.setEnd(list, list.childNodes.length);
    const text = selected(part.cloneContents(), list.classList.contains("covered"));
    if (!text) return;
    e.preventDefault();
    e.clipboardData.setData("text/plain", text);
  };
  document.addEventListener("copy", copying);

  function put(rows, all) {
    loaded = rows;
    total = all;
    end.hidden = !loaded.length || loaded.length >= total;
    count.textContent = total ? plural(total, "{n} line", "{n} lines") + " · " + t("the translations are automatic") : "";
    reconcile(list, loaded, row);
    if (!total) list.replaceChildren(el("li", { class: "empty nothing" }, art("lines-empty"), el("p", {}, kept ? t("No lines match.")
      : app.state.hosted ? t("Lines you read on your computer show up here.")
        : app.state.overlay ? t("Lines you read with the overlay show up here.") : t("This page keeps the lines read with Ukiwa, which is not installed on this computer."))));
  }
  async function load(fresh) {
    if (loading && !fresh) return;
    const mine = fresh ? ++turn : turn;
    loading = true;
    try {
      const answer = await api("sentences?" + new URLSearchParams({ q: kept, limit: PAGE, offset: fresh ? 0 : loaded.length }));
      if (mine !== turn) return;
      const have = new Set(fresh ? [] : loaded.map(s => s.id));
      put([...(fresh ? [] : loaded), ...answer.sentences.filter(s => !have.has(s.id))], answer.total);
    } catch (e) { if (fresh) list.replaceChildren(failed(e.message, () => load(true))); else toast(e.message); } finally { if (mine === turn) loading = false; }
  }
  // Fetch again what is shown, after a change here or elsewhere.
  async function refresh() {
    const mine = turn;
    const answer = await upTo("sentences", { q: kept }, "sentences", Math.max(PAGE, loaded.length));
    if (mine === turn) put(answer.rows, answer.total);
  }

  const views = segmented(t("View"), [["list", pair("一覧", t("List"))], ["grid", pair("格子", t("Grid"))]], memory.get("lines") === "grid" ? "grid" : "list", v => {
    memory.set("lines", v);
    page.classList.toggle("grid", v === "grid");
  });
  views.classList.add("lines-view");
  const page = el("div", { class: "lines-page" + (memory.get("lines") === "grid" ? " grid" : "") },
    el("div", { class: "toolbar" }, kanaField(query, { name: "search", mode: "en" }), cover), count, list, end);
  box.replaceChildren(heading("台詞", t("Lines"), views), page);
  const stop = onReach(end, () => !end.hidden && load());
  await load(true);
  return { leave: () => { stop(); document.removeEventListener("copy", copying); }, refresh };
}
