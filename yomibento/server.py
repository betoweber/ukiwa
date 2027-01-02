"""The study app's server, run two ways.

local:  on the computer, only reachable from it. Takes what the overlay saved (inbox.jsonl) and writes saved.txt.
hosted: the online copy of the study data, behind a password.

Every answer is JSON unless said otherwise. Errors are {"error": "text"} with a 4xx or 5xx status; the text is
English and the page translates it (web/pt.js).
Every POST, PATCH and DELETE needs the header X-Yomibento: 1 and a JSON object (or nothing) as body.

WORD     = {id, word, kana, romaji, meaning, entry: int|null, note, sentence, translation,
            known: bool, added: ISO time, card: {due: ISO time, stability: float|null, ...}}
SENTENCE = {id, text, translation, seen: int, at: unix seconds,
            words?: [{surface, kana?, romaji?, base?, type?, note?: [english, portuguese], parts?: [[text, [english, portuguese]]], entries?: [id]}]}
ENTRY    = {id: int, kanji: [str], kana: [str], common: bool,
            senses: [{pos: [str], pos_text: [str], misc: [str], misc_text: [str], gloss: [str], info: [str], example: [ja, en]|null}]}

GET    /api/state                  {hosted: bool, sync: {on: bool, error?: str, version?: str (of the online copy, "" when it does not say),
                                    update?: ""|updating (it is getting this version)|rebuild (it cannot, by itself)}, level: ""|beginner|intermediate|advanced,
                                    theme: grape|tako|matcha|milk|plain, appearance: auto|light|dark, language: en|pt, new: bool (no language was chosen yet), version: str, update: ""|str (a newer version there is),
                                    overlay: bool (the overlay is installed; false when hosted),
                                    report: bool (a problem was told in the overlay and its page has not been left yet),
                                    place: the page the overlay has just opened Study for, or "",
                                    progress: {words, known, strong, due, kana, sentences, reviews, streak}}
GET    /api/events                 event stream. Events: "study" (words, lines, reviews or kana changed; data null),
                                   "sync" (data as state.sync), "settings" (data null),
                                   "report" (as state.report became true; data null), "place" (data: a page),
                                   "update" (data as GET /api/update). Keep it open while the page is open:
                                   without any page connected, a server with no window of its own ends after a few minutes.
GET    /api/settings               local: {level, theme, appearance, language, voice, voices: [id], updates: auto|ask|off, sync_url, sync_password: bool (one is saved)}
                                   hosted: {level, theme, appearance, language, voice, voices}
PATCH  /api/settings               any of the keys above; answers like GET. sync_password "" removes it.

GET    /api/computer               {study: bool (it starts with the computer), overlay: null without it, or {listens: desktop|ours|unbound (who has
                                    the shortcut), key: str, startup: bool, reading, translation, size, ground: str}} (local only)
PATCH  /api/computer               one of study, key, startup, reading, translation, size, ground -> the same + {done: bool}
GET    /api/computer/programs      {programs: [{id, name, at: chosen|open|late, off, pause: bool, lock: ""|guard|other (why it is never paused)}]}
PATCH  /api/computer/programs      {id, to: open|never|pause|run} -> the same + {done: bool}
POST   /api/computer/listen        {on: bool} -> {}   for up to 20 seconds the shortcut does not read the screen; then
GET    /api/computer/pressed       {pressed: bool} says whether it was pressed
POST   /api/computer/intro         {on: bool} -> {step}   the introduction begins, with the overlay open beside it, or ends
GET    /api/computer/intro         {step: ""|ready|taken|line|word|nothing|closed}: what the overlay did last (local only)

GET    /api/update                 {version, latest: ""|str, page: URL, by_itself: bool (it can be installed from here), checked: unix seconds or 0,
                                    state: idle|checking|downloading|ready|installing|restarting|failed, done: percent, error: str} (local only)
POST   /api/update                 {do: "check"|"install"} -> the same. Installing goes on after the answer and ends with a new server.

GET    /api/report                 {id: str, text, translation, picture: bool, whole: bool (all of the screen)}: what the overlay handed over with a problem (local only)
GET    /api/report/picture         the game's window, a PNG
DELETE /api/report/<id>            {} forgets both
POST   /api/report                 {kind, japanese, translation, more, picture: a JPEG in base64 or ""} -> {}. Sends it to the makers of Ukiwa.

GET    /api/search?q=&limit=20     [ENTRY + {saved: bool}]   Japanese, romaji or English. limit up to 50.
GET    /api/suggest?q=&limit=8     [{id: int, word, kana, gloss}]   words beginning with the kana (or romaji) q, best first.
GET    /api/convert?q=             [{text, read: int, gloss, id?: int, word?, kana?}]   what the kana q can be written as, best first: `read` is how many
                                    of its characters text stands for; id, word and kana are the dictionary's (食べる for 食べました).
GET    /api/entry/<id>             ENTRY + {romaji, kanji_info: [{literal, on: [], kun: [], meaning: [], strokes, jlpt, grade}],
                                            saved: WORD|null}

GET    /api/words?q=&show=all|learning|known&sort=new|old|due|kana&limit=100&offset=0
                                   {total: int (matching q and show), words: [WORD]}   limit up to 1000.
POST   /api/words                  {entry: id, word?, kana?, note?, sentence?, translation?}
                                   or {word, meaning, kana?, note?} for a word of one's own. Answers WORD (the old one if saved already).
PATCH  /api/words/<id>             any of {meaning, kana, note, known}; answers WORD.
DELETE /api/words/<id>             {}
POST   /api/words/<id>/restore     {} -> WORD as it was before it was removed (404 if it is not a removed word)
POST   /api/words/bulk             {ids: [str], action: "known"|"learning"|"delete"} -> {count: int}

GET    /api/sentences?q=&limit=100&offset=0     {total: int, sentences: [SENTENCE]}, newest first
DELETE /api/sentences/<id>         {}
POST   /api/sentences/<id>/restore {} -> SENTENCE, the same way

GET    /api/due?limit=50&offset=0  {total: int, words: [WORD + {next}]}, the most overdue first. next: [ISO time x 4], when the
                                   word would come back after grade 1, 2, 3 or 4 (the real date varies a little).
POST   /api/review                 {word: id, grade: 1|2|3|4} -> WORD + {next}
POST   /api/review/undo            {word?: id} -> WORD as before the last grade, or 409 if there is nothing to undo or the last grade
                                   was about another word

GET    /api/kana                   {char: {id, right, wrong, streak, at}}
POST   /api/kana                   {char, right: bool} -> that row

GET    /api/export/anki, /api/export/json        downloads
POST   /api/import                 {data: what /api/export/json gave} -> {count}. Adds the rows that are missing, replaces nothing.
POST   /api/window                 {} -> {shown: bool}. Used by a second "yomibento study" (local only).
POST   /api/login                  {password} sets the cookie (hosted only)
POST   /api/sync                   {rows, since, choices, version: of the app} -> {rows, choices: {theme|appearance|language|level|voice: [value, when chosen in ms]}, id: of this database, last: its newest seq,
                                    version, update: ""|updating|rebuild (online.py)} (hosted only)
"""
import base64
import hashlib
import hmac
import json
import os
import queue
import re
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlparse

from . import config, convert, dictionary, lines, online, report, speech, startup, update
from .kana import from_romaji, has_kanji, hiragana, romaji
from .store import Store

TYPES = {"html": "text/html", "js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "png": "image/png",
         "json": "application/json", "webmanifest": "application/manifest+json", "woff2": "font/woff2", "ico": "image/x-icon"}


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class App:
    def __init__(self, hosted=False, password=""):
        config.DATA.mkdir(parents=True, exist_ok=True)
        self.hosted, self.password = hosted, password
        config.adopt(hosted)
        self.store = Store(config.STUDY)
        self.listeners, self.sync_state = set(), {"on": False}
        self.guessing, self.writing = threading.Lock(), threading.Lock()
        self.changed, self.stop, self.failures = threading.Event(), threading.Event(), {}
        self.new_lines = True  # there may be lines without their words
        self.updates = None if hosted else update.Updates(lambda: self.tell("update", self.updates.facts()))
        self.follower = online.Follower() if hosted else None
        self.report = None  # the text and the picture of a problem told in the overlay
        self.place = ("", 0)  # the page the overlay opened Study for, and when
        self.show = None  # opens or raises the window, when this process has one
        self.seen = time.monotonic()  # when a page last asked for something

    # Live updates

    def tell(self, name, data=None):
        for q in list(self.listeners):
            q.put((name, data))

    def touched(self):
        self.write_saved()
        self.tell("study")
        self.changed.set()

    def write_saved(self):
        """saved.txt, which tells the overlay which words are already kept."""
        if self.hosted:
            return
        with self.writing:
            if not self.store.words_changed:
                return
            self.store.words_changed = False
            words = sorted((w for w in self.store.all("word") if w.get("entry")), key=lambda w: w["entry"])
            text = "".join(f"{w['entry']}{' known' if w['known'] else ''}\n" for w in words)
            try:
                if not config.SAVED.is_file() or config.SAVED.read_text("utf-8") != text:
                    config.write(config.SAVED, text)
            except OSError as error:
                self.store.words_changed = True
                print("could not write saved.txt:", repr(error), flush=True)

    def sync_forever(self):
        begun = 0  # when the online copy began to update itself
        while not self.stop.is_set():
            self.changed.clear()
            state = {"on": False}
            try:
                if config.load()["sync_url"]:
                    from . import sync  # the network code is only loaded by those who sync
                    chosen = config.choices()
                    state = sync.run(self.store)
                    if config.choices() != chosen:
                        self.tell("settings")
                    self.write_saved()
                    if self.store.arrived:
                        self.store.arrived = False
                        self.tell("study")
                if state.get("update") == "updating":
                    begun = begun or time.monotonic()
                elif state.get("error") and begun and time.monotonic() - begun < 180:
                    state = self.sync_state  # it is starting again as the new version
                else:
                    begun = 0
                if state != self.sync_state:
                    self.sync_state = state
                    self.tell("sync", state)
            except Exception as error:
                if not self.stop.is_set():
                    print("sync:", repr(error), flush=True)
            self.changed.wait(10 if begun else 60)
            self.stop.wait(2)

    # Words

    def save_entry(self, entry_id, fields, **more):
        """Keep a dictionary word, from the app or from the overlay's inbox."""
        entry = dictionary.entry(entry_id)
        if not entry:
            raise Problem(404, "That word is not in the dictionary.")
        usually_kana = "uk" in entry["senses"][0]["misc"]
        kana = _text(fields, "kana", 60) or entry["kana"][0]
        spelled = [entry["kanji"][0]] if entry["kanji"] and not usually_kana else []
        chosen = _text(fields, "word", 60)
        word = chosen if chosen in entry["kanji"] + entry["kana"] else (spelled or [kana])[0]
        return self.store.save_word(
            word, kana, "; ".join(entry["senses"][0]["gloss"][:4]), entry["id"], note=_text(fields, "note"),
            sentence=_text(fields, "sentence"), translation=_text(fields, "translation"), **more)

    # The overlay's inbox

    def take_inbox(self):
        """Import what the overlay appended. Safe to repeat. Returns True if anything was taken."""
        taking, took = config.INBOX.with_name("inbox.taking"), False
        while True:
            if not taking.exists():
                if not config.INBOX.exists():
                    break
                config.INBOX.replace(taking)
                time.sleep(0.05)  # an append that already had the file open lands before we read
            bad = []
            for raw in taking.read_bytes().split(b"\n"):
                if not raw.strip():
                    continue
                try:
                    self._take(json.loads(raw.decode("utf-8")))
                except (ValueError, TypeError, KeyError, OverflowError, RecursionError, Problem):
                    bad.append(raw + b"\n")
            if bad:
                with open(config.INBOX.with_name("inbox.bad"), "ab") as out:
                    out.write(b"".join(bad))
            taking.unlink()
            took = self.new_lines = True
        if took:
            self.touched()
        return took

    def _take(self, row):
        at = row["at"]
        if not isinstance(at, (int, float)) or not 0 < at < 1e11:
            raise ValueError("at")
        if row["type"] == "line":
            text = _text(row, "text", 2000, True)
            key = hashlib.sha1(text.encode()).hexdigest()[:20]
            removed = self.store.removed("sentence", key)
            old = self.store.get("sentence", key)
            if (old and old["at"] >= at) or (removed and removed[1].get("at", 0) >= at):
                return
            self.keep_line(key, {"text": text, "translation": _text(row, "translation"), "source": _text(row, "source", 200), "seen": 1, "at": at})
        elif row["type"] == "word":
            if not isinstance(row["entry"], int):
                raise ValueError("entry")
            removed = self.store.removed("word", str(row["entry"]))
            if removed and removed[0] >= at:  # removed here after it was saved there
                return
            self.save_entry(row["entry"], row, added=datetime.fromtimestamp(at, timezone.utc).isoformat())
        else:
            raise ValueError("type")

    def keep_line(self, key, line):
        """Keep a line once: with what was kept of the same passage, whether more or less of it was read then."""
        mine, same = lines.rows(line["text"]), []
        for s in self.store.all("sentence"):
            theirs = lines.rows(s["text"])
            if s["id"] == key or lines.holds(mine, theirs):
                same.append(s)
            elif lines.holds(theirs, mine):  # a part of what is there already
                if line["at"] != s["at"]:  # not the same reading, imported again
                    later = {"source": line["source"]} if line.get("source") and line["at"] >= s["at"] else {}
                    self.store.update("sentence", s["id"], {"seen": s.get("seen", 1) + line["seen"], "at": max(s["at"], line["at"])} | later)
                return
        # Where it was read last, among those that say.
        named = max((r for r in [line, *same] if r.get("source")), key=lambda r: r["at"], default=None)
        if named:
            line["source"] = named["source"]
        for s in same:
            line["seen"] += s.get("seen", 1)
            line["at"] = max(line["at"], s["at"])
            if lines.rows(s["text"]) == mine:
                line["translation"] = line["translation"] or s.get("translation", "")
            if s["id"] == key:
                line = {k: s[k] for k in ("words", "split") if k in s} | line
            else:
                self.store.delete("sentence", s["id"])
        self.store.put("sentence", key, line)

    def join_lines(self):
        """Once: put together the lines that older versions kept several times."""
        if self.store.state("lines_joined"):
            return
        rows = {s["id"]: lines.rows(s["text"]) for s in sorted(self.store.all("sentence"), key=lambda s: -s["at"])}
        for key, mine in rows.items():
            line = self.store.get("sentence", key)  # None when it was joined with one before
            if line and any(k != key and (lines.holds(mine, other) or lines.holds(other, mine)) for k, other in rows.items()):
                self.store.delete("sentence", key)
                line.pop("id")
                self.keep_line(key, {"seen": 1} | line)
        self.store.state("lines_joined", 1)
        self.touched()

    def split_lines(self):
        """Give the lines that have none their words. Lines the reader could not do wait until more arrive."""
        self.new_lines = False
        waiting = [s for s in self.store.all("sentence") if s.get("split") != lines.VERSION]
        for at in range(0, len(waiting), 100):
            if self.stop.is_set():
                return
            some = waiting[at:at + 100]
            for s, words in zip(some, lines.split([s["text"] for s in some])):
                if words and self.store.get("sentence", s["id"]):
                    self.store.update("sentence", s["id"], {"words": words, "split": lines.VERSION})
            self.touched()

    def watch_inbox(self):
        taking, failed = config.INBOX.with_name("inbox.taking"), None
        chosen = config.choices()
        self.join_lines()
        while not self.stop.is_set():
            if (now := config.choices()) != chosen:  # a theme or language chosen in the overlay
                chosen = now
                self.tell("settings")
                self.changed.set()
            if page := startup.place():
                self.place = (page, time.monotonic())
                self.tell("place", page)
            if told := report.take():
                self.report = told
                self.tell("report")
            found = [p.stat().st_mtime_ns for p in (config.INBOX, taking) if p.exists()]
            if found and found != failed:
                try:
                    self.take_inbox()
                    failed = None
                except Exception as error:  # the file stays and is tried again when something changes
                    failed = found
                    if not self.stop.is_set():
                        print("inbox:", repr(error), flush=True)
            try:
                if self.new_lines:
                    self.split_lines()
            except Exception as error:
                if not self.stop.is_set():
                    print("lines:", repr(error), flush=True)
            self.stop.wait(1)

    # Settings

    def settings(self):
        settings = config.load()
        mine = {name: config.chosen(settings, name) for name in config.CHOICES} | {"voices": speech.voices()}
        if self.hosted:
            return mine
        return mine | {"updates": settings["updates"] if settings["updates"] in config.UPDATES else config.DEFAULTS["updates"], "sync_url": settings["sync_url"], "sync_password": bool(settings["sync_password"])}

    def change_settings(self, body):
        mine = {}
        for name, known in config.CHOICES.items():
            if name in body:
                if body[name] not in known:
                    raise Problem(400, f"Check the field “{name}”.")
                mine[name] = body[name]
        if not self.hosted:
            if "updates" in body:
                if body["updates"] not in config.UPDATES:
                    raise Problem(400, "Check the field “updates”.")
                mine["updates"] = body["updates"]
            for key in ("sync_url", "sync_password"):
                if key in body:
                    mine[key] = _text(body, key, 300)
        if mine:
            config.save(mine)
        if mine.get("level") and not self.hosted:
            startup.read_like(mine["level"])
        self.changed.set()
        self.tell("settings")

    # Export

    def export(self, kind):
        words = sorted(self.store.all("word"), key=lambda w: w["added"])
        if kind == "json":
            data = {k: self.store.all(k) for k in ("word", "sentence", "review", "kana")}
            return "application/json", json.dumps(data, ensure_ascii=False, indent=1)
        import csv
        import io
        out = io.StringIO()
        out.write("#separator:tab\n#html:false\n#columns:Word\tReading\tRomaji\tMeaning\tSentence\tTranslation\tNote\n")
        rows = csv.writer(out, delimiter="\t", lineterminator="\n")
        for w in words:
            rows.writerow([w["word"], w["kana"], romaji(w["kana"]), w["meaning"], w["sentence"], w["translation"], w["note"]])
        return "text/tab-separated-values", out.getvalue()


def _text(body, key, limit=2000, required=False):
    value = body.get(key, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise Problem(400, f"Check the field “{key}”.")
    return value.strip()


def _number(query, key, default, most):
    return max(0, min(int(query.get(key) or default), most))


def _page(name, rows, query, default, most):
    start = _number(query, "offset", 0, 10**9)
    return {"total": len(rows), name: rows[start:start + _number(query, "limit", default, most)]}


def _word(w):
    return w | {"romaji": romaji(w["kana"])}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    app: App

    def log_message(self, *args):
        pass

    # Access

    def _cookie(self):
        return hmac.new(self.app.password.encode(), b"yomibento-session", hashlib.sha256).hexdigest()

    def _guess(self, given):
        """Is this the password? Ten wrong tries from one address block that address for five minutes."""
        # The proxy adds the real address last; anything before it was sent by the visitor.
        address = ",".join(self.headers.get_all("X-Forwarded-For", [])).split(",")[-1].strip() or self.client_address[0]
        now, failures = time.time(), self.app.failures
        with self.app.guessing:
            for a in [a for a, tries in failures.items() if now - tries[-1] >= 300]:
                del failures[a]
            tries = [t for t in failures.get(address, []) if now - t < 300]
            if len(tries) >= 10:
                raise Problem(429, "Too many tries. Wait five minutes.")
            if hmac.compare_digest(given.encode(), self.app.password.encode()):
                failures.pop(address, None)
                return True
            failures[address] = [*tries, now]
            return False

    def _allowed(self):
        if not self.app.hosted:
            # Only this computer, and not a web page that points its own name at it.
            return urlparse("//" + self.headers.get("Host", "")).hostname in ("127.0.0.1", "localhost")
        given = self.headers.get("Authorization", "")
        if given:
            return self._guess(base64.b64decode(given.removeprefix("Basic ")).decode().removeprefix(":"))
        cookie = re.search(r"(?:^|;\s*)yomibento=([0-9a-f]{64})", self.headers.get("Cookie", ""))
        return bool(cookie) and hmac.compare_digest(cookie[1], self._cookie())

    def _login(self, body):
        if not self._guess(_text(body, "password", 200)):
            raise Problem(401, "Wrong password.")
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return self._send(200, "application/json", "{}", {
            "Set-Cookie": f"yomibento={self._cookie()}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict{secure}"})

    # Plumbing

    def _send(self, status, kind, body, headers=None):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith(("text/", "application/j")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        self._send(status, "application/json", json.dumps(data, ensure_ascii=False))

    def _handle(self, method):
        url = urlparse(self.path)
        try:
            body = {}
            if method != "GET":
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 <= length <= (8_000_000 if self.app.hosted else 100_000_000):
                    self.close_connection = True
                    raise Problem(413, "Too large.")
                raw = self.rfile.read(length)
                if self.headers.get("X-Yomibento") != "1":  # other sites cannot send this header
                    raise Problem(403, "Not allowed.")
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise Problem(400, "Bad request.")
            if not url.path.startswith("/api/"):
                return self._file(url.path)
            if self.app.hosted and url.path == "/api/login":
                return self._login(body)
            if not self._allowed():
                raise Problem(401, "Sign in first.")
            self.app.seen = time.monotonic()
            self._api(method, url.path.removeprefix("/api/"), body, {k: v[0] for k, v in parse_qs(url.query).items()})
        except Problem as p:
            self._json({"error": str(p)}, p.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except KeyError:
            self._json({"error": "Not found."}, 404)
        except (ValueError, TypeError, OverflowError, RecursionError):
            self._json({"error": "Bad request."}, 400)
        except Exception as error:
            print("error:", repr(error), flush=True)
            self._json({"error": "That did not work: " + type(error).__name__}, 500)

    do_GET = lambda self: self._handle("GET")
    do_POST = lambda self: self._handle("POST")
    do_PATCH = lambda self: self._handle("PATCH")
    do_DELETE = lambda self: self._handle("DELETE")

    def _file(self, path):
        name = "index.html" if path == "/" else path.lstrip("/")
        file = config.WEB / name
        # Plain names beside index.html, and the drawings in art/. Nothing else, so no way up.
        if not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9]+|art/[a-z0-9-]+\.svg", name) or not file.is_file():
            return self._send(404, "text/plain", "Not found")
        self._send(200, TYPES.get(file.suffix[1:], "application/octet-stream"), file.read_bytes())

    def _events(self):
        q = queue.Queue()
        self.app.listeners.add(q)
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.wfile.write(b": hello\n\n")
            self.wfile.flush()
            while True:
                try:
                    name, data = q.get(timeout=20)
                    self.wfile.write(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": still here\n\n")
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.app.listeners.discard(q)
            self.app.seen = time.monotonic()

    # Routes

    def _api(self, method, path, body, query):
        app, store = self.app, self.app.store
        head, _, item = path.partition("/")
        route = (method, head)
        restore = item.endswith("/restore")
        item = unquote(item.removesuffix("/restore"))  # an id of one's own word is Japanese, percent-encoded
        if route == ("GET", "events"):
            return self._events()
        if route == ("GET", "state"):
            settings = config.load()
            return self._json({"hosted": app.hosted, "sync": app.sync_state, "progress": store.progress(), **{name: config.chosen(settings, name) for name in ("level", "theme", "appearance", "language")}, "new": not settings.get("language_at"), "version": update.VERSION, "update": app.updates.facts()["latest"] if app.updates else "",
                               "overlay": not app.hosted and bool(config.overlay_program()), "report": bool(app.report), "place": app.place[0] if time.monotonic() - app.place[1] < 10 else "", "speech": speech.available()})
        if route == ("GET", "speak"):
            text = query.get("text", "").strip()[:400]
            if not text:
                raise Problem(400, "Bad request.")
            if not speech.available():
                raise Problem(503, "Pronunciation voice is not installed.")
            kind, audio = speech.speak_audio(text)
            if not audio:
                raise Problem(503 if not kind else 400, "Pronunciation voice is not installed." if not kind else "Bad request.")
            return self._send(200, kind, audio, {"Cache-Control": "no-cache"})
        if head == "settings":
            if method == "PATCH":
                app.change_settings(body)
            elif method != "GET":
                raise KeyError(path)
            return self._json(app.settings())
        if route == ("GET", "computer") and item == "pressed" and not app.hosted:
            return self._json({"pressed": startup.pressed()})
        if head == "computer" and item == "intro" and not app.hosted:
            if method == "POST":
                startup.introduce(body.get("on") is True)
            return self._json({"step": startup.introduced()})
        if route == ("POST", "computer") and item == "listen" and not app.hosted:
            startup.listen(body.get("on") is True)
            return self._json({})
        if head == "computer" and not app.hosted:
            if method not in ("GET", "PATCH") or item not in ("", "programs"):
                raise KeyError(path)
            if method == "GET":
                return self._json({"programs": startup.programs()} if item else startup.facts())
            if item:
                program, to = body.get("id"), body.get("to")
                if not isinstance(program, str) or not 0 < len(program) < 8192 or to not in ("open", "never", "pause", "run"):
                    raise Problem(400, "Bad request.")
                return self._json(startup.change_program(program, to))
            name, value = next(iter(body.items())) if len(body) == 1 else ("", "")
            if name not in startup.STRIP + ("study",) or not isinstance(value, bool if name in ("startup", "study") else str) or len(str(value)) > 40:
                raise Problem(400, "Bad request.")
            return self._json(startup.change(name, value))
        if route == ("POST", "report") and not item:
            status = report.send(body)
            if status == 429:
                raise Problem(429, "There were too many reports today. Try again tomorrow.")
            if not status:
                raise Problem(502, "The report could not be sent. Is this computer online?")
            if status != 201:
                raise Problem(502, "The report could not be sent. Try again in a moment.")
            return self._json({})
        if head == "report" and not app.hosted:
            if method == "DELETE":
                if app.report and app.report[0]["id"] == item:  # not one that came after it
                    app.report = None
                return self._json({})
            about, picture = app.report or ({"id": "", "text": "", "translation": "", "whole": False}, None)
            if route == ("GET", "report") and not item:
                return self._json(about | {"picture": bool(picture)})
            if route == ("GET", "report") and item == "picture" and picture:
                return self._send(200, "image/png", picture)
            raise KeyError(path)
        if head == "update" and app.updates:
            if method == "POST":
                if body.get("do") == "install":
                    app.updates.install()
                elif body.get("do") == "check":
                    app.updates.check()
                else:
                    raise Problem(400, "Bad request.")
            return self._json(app.updates.facts())
        if route == ("GET", "search"):
            found = dictionary.search(query.get("q", "")[:100], _number(query, "limit", 20, 50))
            return self._json([e | {"saved": bool(store.get("word", str(e["id"])))} for e in found])
        if route == ("GET", "suggest"):
            return self._json(dictionary.suggest(query.get("q", "")[:60], _number(query, "limit", 8, 30)))
        if route == ("GET", "convert"):
            return self._json(convert.candidates(query.get("q", "")[:40]))
        if route == ("GET", "entry"):
            entry = dictionary.entry(int(item))
            if not entry:
                raise KeyError(item)
            letters = dict.fromkeys(c for c in "".join(entry["kanji"]) if has_kanji(c))
            saved = store.get("word", str(entry["id"]))
            return self._json(entry | {"romaji": romaji(entry["kana"][0]), "saved": saved and _word(saved),
                                       "kanji_info": [k for k in map(dictionary.kanji, letters) if k]})
        if route == ("GET", "words"):
            return self._json(self._words(query))
        if restore and route in (("POST", "words"), ("POST", "sentences")):
            row = store.restore(head.removesuffix("s"), item)
            if not row:
                raise KeyError(item)
            app.touched()
            return self._json(_word(row) if head == "words" else row)
        if restore:
            raise KeyError(path)
        if route == ("POST", "words") and item == "bulk":
            ids, action = body.get("ids"), body.get("action")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or action not in ("known", "learning", "delete"):
                raise Problem(400, "Bad request.")
            count = 0
            for i in dict.fromkeys(ids):
                if not store.get("word", i):
                    continue
                if action == "delete":
                    store.delete("word", i)
                else:
                    store.update("word", i, {"known": action == "known"})
                count += 1
            app.touched()
            return self._json({"count": count})
        if route == ("POST", "words"):
            if body.get("entry"):
                saved = app.save_entry(int(body["entry"]), body)
            else:
                word, kana, meaning = _text(body, "word", 60, True), _text(body, "kana", 60), _text(body, "meaning", 500, True)
                if not kana and not has_kanji(word):
                    kana = word
                saved = store.save_word(word, kana, meaning, note=_text(body, "note"), sentence=_text(body, "sentence"),
                                        translation=_text(body, "translation"))
            app.touched()
            return self._json(_word(saved))
        if route == ("PATCH", "words"):
            changes = {key: _text(body, key, limit, key == "meaning")
                       for key, limit in (("note", 2000), ("meaning", 500), ("kana", 60)) if key in body}
            if "known" in body:
                changes["known"] = body["known"] is True
            saved = store.update("word", item, changes)
            app.touched()
            return self._json(_word(saved))
        if route in (("DELETE", "words"), ("DELETE", "sentences")):
            store.delete(head.removesuffix("s"), item)
            app.touched()
            return self._json({})
        if route == ("GET", "due"):
            page = _page("words", store.due(), query, 50, 1000)
            return self._json(page | {"words": [_word(w) | {"next": store.preview(w)} for w in page["words"]]})
        if route == ("POST", "review") and item == "undo":
            saved = store.undo(body.get("word"))
            if not saved:
                raise Problem(409, "There is nothing to undo.")
            app.touched()
            return self._json(_word(saved))
        if route == ("POST", "review"):
            if body.get("grade") not in (1, 2, 3, 4):
                raise Problem(400, "Bad grade.")
            saved = store.review(str(body["word"]), body["grade"])
            app.touched()
            return self._json(_word(saved) | {"next": store.preview(saved)})
        if route == ("GET", "kana"):
            return self._json({k["id"]: k for k in store.all("kana")})
        if route == ("POST", "kana"):
            if not re.fullmatch(r"[ぁ-ゖァ-ヺ]{1,2}", str(body.get("char"))):
                raise Problem(400, "Bad kana.")
            saved = store.kana_answer(body["char"], body.get("right") is True)
            app.touched()
            return self._json(saved)
        if route == ("GET", "sentences"):
            q = query.get("q", "").strip().casefold()
            lines = [s for s in store.all("sentence") if not q or q in f"{s['text']}\n{s.get('translation', '')}\n{s.get('source', '')}".casefold()]
            lines.sort(key=lambda s: s["at"], reverse=True)
            return self._json(_page("sentences", lines, query, 100, 1000))
        if route == ("GET", "export"):
            kind, text = app.export("json" if item == "json" else "anki")
            name = "yomibento-backup.json" if item == "json" else "yomibento-anki.txt"
            return self._send(200, kind, text, {"Content-Disposition": f'attachment; filename="{name}"'})
        if route == ("POST", "import"):
            try:
                count = store.add_backup(body["data"])
            except (KeyError, AttributeError, TypeError, ValueError):
                raise Problem(400, "That file is not a backup made here.") from None
            app.new_lines = True
            app.touched()
            return self._json({"count": count})
        if route == ("POST", "sync") and app.hosted:
            rows, since = body.get("rows", []), int(body.get("since", 0))
            if store.merge(rows):
                app.tell("study")
            if config.take(body.get("choices")):
                app.tell("settings")
            return self._json({"rows": store.changes(since), "choices": config.choices(), "id": store.state("id"), "last": store.last(),
                               "version": update.VERSION, "update": app.follower.follow(body.get("version"))})
        if route == ("POST", "window") and not app.hosted:
            if app.show:
                app.show()
            return self._json({"shown": bool(app.show)})
        raise KeyError(path)

    def _words(self, query):
        words = self.app.store.all("word")
        show, q = query.get("show", "all"), query.get("q", "").strip().casefold()
        if show in ("learning", "known"):
            words = [w for w in words if w["known"] == (show == "known")]
        if q:
            kana = from_romaji(q) or hiragana(q)

            def found(w):
                text = "\n".join((w["word"], w["kana"], w["meaning"], w.get("note", ""))).casefold()
                return q in text or kana in hiragana(text) or q in romaji(w["kana"])
            words = [w for w in words if found(w)]
        sort = query.get("sort", "new")
        if sort == "due":
            words.sort(key=lambda w: (w["known"], w["card"]["due"]))
        elif sort == "kana":
            words.sort(key=lambda w: (hiragana(w["kana"] or w["word"]), w["word"]))
        else:
            words.sort(key=lambda w: w["added"], reverse=sort != "old")
        page = _page("words", words, query, 100, 1000)
        return page | {"words": [_word(w) for w in page["words"]]}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # on Windows it would let two servers share the port

    def server_bind(self):  # without looking up this computer's name, which takes half a minute on some Macs
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def serve(hosted=False, window=None):
    """Run until killed. `window(app, server)` runs beside it and may end it with server.shutdown().

    Raises OSError if the port is taken, before anything is opened.
    """
    password = os.environ.get("YOMIBENTO_PASSWORD", "")
    if hosted and len(password) < 12:
        raise SystemExit("Set YOMIBENTO_PASSWORD (at least 12 characters) before running the online copy.")
    handler = type("H", (Handler,), {})
    server = Server(("0.0.0.0" if hosted else "127.0.0.1", config.PORT), handler)
    app = handler.app = App(hosted, password)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    jobs = [app.follower.came_up] if hosted else [app.watch_inbox, app.sync_forever, app.updates.watch]
    if hosted:
        app.follower.quit = server.shutdown
    else:
        app.write_saved()
        app.updates.quit = server.shutdown
    if window:
        jobs.append(lambda: window(app, server))
    if os.environ.get("YOMIBENTO_FOLLOW"):
        jobs.append(lambda: _follow(server))
    for job in jobs:
        threading.Thread(target=job, daemon=True).start()
    print(f"listening on port {config.PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop.set()
        app.changed.set()
        if app.updates:
            app.updates.closing()
        server.server_close()
        app.store.close()  # Windows does not let anyone delete an open file
    return app


def _follow(server):
    """End when whoever started us closes our input (the tests). Reads the descriptor: a buffered read would crash Python at exit."""
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass
    server.shutdown()
