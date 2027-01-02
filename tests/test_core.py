import ast
import base64
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import install
from yomibento import config, dictionary, speech, startup, sync, update
from yomibento.kana import from_romaji, romaji
from yomibento.store import Store

basic = lambda password: "Basic " + base64.b64encode(f":{password}".encode()).decode()

ROOT = Path(__file__).resolve().parent.parent


def tiny_dictionary(folder):
    """A few words in the form of the real source files, so the tests need no download."""
    def word(number, kanji, kana, gloss, common=True, misc=(), pos="n"):
        forms = lambda texts: [{"text": t, "common": common, "tags": []} for t in texts]
        return {"id": str(number), "kanji": forms(kanji), "kana": forms(kana),
                "sense": [{"partOfSpeech": [pos], "misc": list(misc), "info": [], "gloss": [{"text": gloss}], "examples": []}]}
    words = [word(1, ["猫"], ["ねこ"], "cat"), word(8, ["猫車"], ["ねこぐるま"], "wheelbarrow", common=False), word(2, ["猫舌"], ["ねこじた"], "sensitive tongue"),
             word(3, ["寝言"], ["ねごと"], "sleep talking"), word(4, ["根"], ["ね"], "root"),
             word(5, ["子"], ["ね"], "rat (zodiac)", common=False), word(6, ["願い"], ["ねがい"], "wish"),
             word(7, [], ["コーヒー"], "coffee"),
             word(9, ["好き"], ["すき"], "liked", pos="adj-na"), word(10, ["食べる"], ["たべる"], "to eat", pos="v1"), word(11, ["行く"], ["いく"], "to go", pos="v5k-s"),
             word(12, ["来る"], ["くる"], "to come", pos="vk"), word(13, ["飲む"], ["のむ"], "to drink", pos="v5m"), word(14, ["高い"], ["たかい"], "high", pos="adj-i")]
    words[0]["sense"].append(words[1]["sense"][0] | {"misc": ["abbr"], "related": [["猫車", 1]]})
    source = folder / "jmdict.json"
    source.write_text(json.dumps({"tags": {"n": "noun"}, "dictDate": "test", "words": words}, ensure_ascii=False), "utf-8")
    kanji = folder / "kanjidic.json"
    kanji.write_text(json.dumps({"characters": [{"literal": "猫", "misc": {"strokeCounts": [11]}, "readingMeaning": None}]}), "utf-8")
    dictionary.build(source, kanji, folder / "dictionary.sqlite")


class Server:
    """`yomibento serve` or `host` in its own process, stopped the way that lets it close its database."""

    def __init__(self, folder, command="serve", **env):
        for _ in range(3):  # another program may take the free port before our server does
            wrong = self.start(folder, command, env)
            if "server_bind" not in wrong:
                break
        if wrong:
            raise RuntimeError("the server did not start: " + wrong)

    def start(self, folder, command, env):
        """Returns why it did not start, or nothing."""
        with socket.socket() as s:
            s.bind(("0.0.0.0" if command == "host" else "127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.env = os.environ | {"YOMIBENTO_DATA": str(folder), "YOMIBENTO_DICTIONARY": str(Path(folder) / "dictionary.sqlite"),
                                 "YOMIBENTO_PORT": str(port), "YOMIBENTO_FOLLOW": "1", "YOMIBENTO_UPDATES": "off", "YOMIBENTO_REPORTS": "off"} | env
        self.process = subprocess.Popen([sys.executable, "-m", "yomibento", command], cwd=env.get("FROM", ROOT), env=self.env,
                                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            if self.process.poll() is not None:
                break
            try:
                urllib.request.urlopen(self.url + "/api/state", timeout=5)
                return ""
            except urllib.error.HTTPError:
                return ""
            except OSError:
                time.sleep(0.1)
        return self.stop()[1] or "it said nothing"

    def stop(self):
        """(exit code, what it wrote to standard error)"""
        try:
            _, errors = self.process.communicate(timeout=15)  # closes its input
        except subprocess.TimeoutExpired:
            self.process.kill()
            _, errors = self.process.communicate()
        return self.process.returncode, errors.decode("utf-8", "replace")

    def call(self, path, body=None, method=None, **headers):
        request = urllib.request.Request(self.url + path, None if body is None else json.dumps(body).encode(),
                                         {"X-Yomibento": "1"} | headers, method=method)
        with urllib.request.urlopen(request, timeout=20) as answer:
            return json.load(answer), answer.headers

    def get(self, path, body=None, method=None):
        return self.call(path, body, method)[0]

    def status(self, *args, **kw):
        try:
            self.call(*args, **kw)
            return 200
        except urllib.error.HTTPError as e:
            return e.code


class Kana(unittest.TestCase):
    def test_every_kana_has_example_words(self):
        page = (ROOT / "yomibento/web/kana-page.js").read_text("utf-8")
        rows = json.loads((ROOT / "yomibento/web/kana-words.json").read_text("utf-8"))
        self.assertEqual(len({(r[1], r[2]) for r in rows}), len(rows))
        for number, kana, kanji, english, portuguese in rows:
            self.assertRegex(kana, r"^[ぁ-ゖァ-ヺー]+$")
            self.assertTrue(isinstance(number, int) and english and portuguese, kana)
        hiragana = lambda text: "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in text)
        parts = [set(re.findall(r".[ゃゅょ]|.", hiragana(r[1]))) for r in rows]
        singles = [c for c in re.search(r'title: msg\("Basic"\).*?title: msg\("Combined"\)', page, re.S)[0] if "ぁ" <= c <= "ゖ"]
        kana = singles + [a + b for a in "きしちにひみりぎじびぴ" for b in "ゃゅょ"]
        self.assertEqual(len(kana), 104)
        for c in kana:
            self.assertGreaterEqual(sum(c in p for p in parts), 2, c)
        sounds = json.loads((ROOT / "yomibento/web/kana-sounds.json").read_text("utf-8"))
        self.assertEqual(set(sounds), set(singles))
        self.assertTrue(all(len(said) == 2 and all(said) for said in sounds.values()))
        # The lesson has a word to read as soon as a row is learned.
        known = set()
        for row in ("あいうえお", "かきくけこ", "さしすせそ", "たちつてと", "なにぬねの", "はひふへほ", "まみむめも", "やゆよ", "らりるれろ", "わをん"):
            known |= set(row)
            self.assertGreaterEqual(sum(len(r[1]) > 1 and set(r[1]) <= known for r in rows), 3, row)

    def test_both_ways(self):
        for kana, latin in {"きょう": "kyou", "がっこう": "gakkou", "まっちゃ": "matcha", "しんよう": "shin'you", "つづく": "tsuzuku",
                            "ダーリン": "daarin", "ファム": "famu", "じゃない": "janai"}.items():
            self.assertEqual(romaji(kana), latin)
        for latin, kana in {"kyou": "きょう", "gakkou": "がっこう", "matcha": "まっちゃ", "konnichiha": "こんにちは", "shin'you": "しんよう",
                            "onna": "おんな", "hello": "", "syasin": "しゃしん"}.items():
            self.assertEqual(from_romaji(latin), kana, latin)


class Rows(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.folder.name) / "a.sqlite")

    def tearDown(self):
        self.store.close()  # Windows does not delete open files
        self.folder.cleanup()

    def test_review_and_undo(self):
        self.store.save_word("魂", "たましい", "soul", 1)
        before = self.store.get("word", "1")
        self.assertEqual(len(self.store.due()), 1)
        self.store.review("1", 4)
        self.assertEqual(self.store.due(), [])
        self.assertEqual(self.store.progress()["reviews"], 1)
        self.assertIsNone(self.store.undo("another word"))
        self.assertEqual(self.store.undo()["card"], before["card"])
        self.assertEqual((len(self.store.due()), self.store.progress()["reviews"]), (1, 0))
        self.assertIsNone(self.store.undo())

    def test_saving_twice_keeps_the_note(self):
        self.store.save_word("魂", "たましい", "soul", 1)
        self.store.update("word", "1", {"note": "mine"})
        self.assertEqual(self.store.save_word("魂", "たましい", "soul", 1)["note"], "mine")

    def test_backup(self):
        for i in range(3):
            self.store.save_word(f"魂{i}", "たましい", "soul", i + 1)
        self.store.review("1", 3)
        self.store.kana_answer("あ", True)
        backup = {k: self.store.all(k) for k in ("word", "sentence", "review", "kana")}
        self.store.update("word", "2", {"note": "newer"})
        self.store.delete("word", "3")
        self.assertEqual(self.store.add_backup(backup), 1)
        self.assertEqual((self.store.get("word", "2")["note"], self.store.get("word", "3")["word"]), ("newer", "魂2"))
        other = Store(Path(self.folder.name) / "b.sqlite")
        self.assertEqual(other.add_backup(json.loads(json.dumps(backup))), 5)
        self.assertEqual(other.progress()["reviews"], 1)
        with self.assertRaises((ValueError, KeyError, TypeError)):
            other.add_backup({"word": [backup["word"][0], {"id": "9", "word": 5}]})
        other.close()

    def test_newest_row_wins(self):
        self.store.put("word", "1", {"note": "new"}, updated=20)
        row = {"kind": "word", "id": "1", "updated": 10, "deleted": 0, "data": '{"note": "old"}'}
        self.assertEqual(self.store.merge([row]), 0)
        self.assertEqual(self.store.merge([row | {"updated": 30, "deleted": 1}]), 1)
        self.assertIsNone(self.store.get("word", "1"))

    def test_rows_of_earlier_versions(self):
        old = self.store.save_word("魂", "たましい", "soul", 1) | {"written": 3}
        old.pop("id")
        row = {"kind": "word", "id": "2", "updated": time.time(), "deleted": 0, "data": json.dumps(old)}
        self.assertEqual(self.store.merge([row]), 1)
        self.assertEqual(self.store.update("word", "2", {"known": True})["written"], 3)
        self.assertEqual(self.store.progress()["words"], 2)
        self.assertIn('"written": 3', [r for r in self.store.changes(0) if r["id"] == "2"][0]["data"])


class Local(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.data = Path(self.folder.name)
        tiny_dictionary(self.data)
        self.server = None

    def tearDown(self):
        if self.server:
            code, errors = self.server.stop()
            self.assertEqual((code, "Traceback" in errors, "Fatal" in errors), (0, False, False), errors)
        self.folder.cleanup()

    def start(self):
        self.server = Server(self.data)
        return self.server

    def until(self, check):
        for _ in range(100):
            if check():
                return
            time.sleep(0.1)
        self.fail("it did not happen")

    def read(self, name):
        try:
            return (self.data / name).read_text("utf-8")
        except FileNotFoundError:
            return ""

    def append(self, *lines):
        with open(self.data / "inbox.jsonl", "ab") as out:
            out.write(b"".join((x if isinstance(x, str) else json.dumps(x)).encode() + b"\n" for x in lines))

    def test_inbox(self):
        line = {"type": "line", "at": 1000.0, "text": "猫だ。", "translation": "A cat."}
        word = {"type": "word", "at": 1001.0, "entry": 1, "word": "猫", "sentence": "猫だ。", "translation": "A cat."}
        self.append(line, "{broken", word, {"type": "word", "at": 1002.0, "entry": 999}, {"type": "word"})
        server = self.start()  # imported at the start
        self.until(lambda: self.read("saved.txt") == "1\n" and not (self.data / "inbox.taking").exists())
        self.assertEqual(len(self.read("inbox.bad").splitlines()), 3)
        first = server.get("/api/words")["words"][0]
        self.assertEqual((first["word"], first["meaning"], first["sentence"], first["romaji"]), ("猫", "cat", "猫だ。", "neko"))
        self.append(line, word)  # the same again, while running
        self.until(lambda: not (self.data / "inbox.jsonl").exists() and not (self.data / "inbox.taking").exists())
        self.assertEqual(server.get("/api/sentences")["sentences"][0]["seen"], 1)
        self.assertEqual(server.get("/api/words")["words"], [first])
        self.append(line | {"at": 2000.0, "source": "Okami"})
        self.until(lambda: server.get("/api/sentences?q=cat")["sentences"][0]["seen"] == 2)
        self.append(line | {"at": 3000.0})  # read again where nothing tells from what: what is known stays
        self.until(lambda: server.get("/api/sentences?q=okami")["sentences"][0]["seen"] == 3)
        server.get("/api/words/1", method="DELETE")
        self.assertEqual(self.read("saved.txt"), "")
        self.append(word)  # an old save does not bring a removed word back
        self.until(lambda: not (self.data / "inbox.jsonl").exists() and not (self.data / "inbox.taking").exists())
        self.assertEqual(server.get("/api/words")["total"], 0)

    def test_report(self):
        """A problem told in the overlay: its text and the game's window reach the page, and leave nothing on the disk."""
        server, image = self.start(), self.data / "yomibento-report-17.rgba"
        self.assertFalse(server.get("/api/state")["report"])

        def tell(**more):
            image.write_bytes(bytes(n % 256 for n in range(4 * 3 * 4)))
            told = {"at": int(time.time()), "text": "猫だ。", "translation": "A cat.", "image": str(image), "width": 4, "height": 3, "part": [1, 1, 2, 2]}
            (self.data / "report.json").write_text(json.dumps(told | more), "utf-8")
            self.until(lambda: not (self.data / "report.json").exists() and not image.exists())
        tell()
        self.until(lambda: server.get("/api/state")["report"])
        told = server.get("/api/report")
        self.assertEqual((told["text"], told["translation"], told["picture"]), ("猫だ。", "A cat.", True))
        with urllib.request.urlopen(server.url + "/api/report/picture", timeout=5) as answer:
            png = answer.read()
        self.assertEqual(png[:8] + png[16:24], b"\x89PNG\r\n\x1a\n" + bytes([0, 0, 0, 2, 0, 0, 0, 2]))
        size = int.from_bytes(png[33:37], "big")
        # Without the transparency: the pixels 5, 6, 9 and 10 of twelve.
        self.assertEqual(zlib.decompress(png[41:41 + size]), bytes([0, 20, 21, 22, 24, 25, 26, 0, 36, 37, 38, 40, 41, 42]))
        server.get("/api/report/1", method="DELETE")  # another one
        self.assertTrue(server.get("/api/state")["report"])
        server.get("/api/report/" + told["id"], method="DELETE")
        self.assertFalse(server.get("/api/state")["report"])
        tell(at=1)  # from long ago
        time.sleep(0.2)
        self.assertFalse(server.get("/api/state")["report"])
        tell(part=[3, 0, 2, 2])  # beyond the picture: only the text
        self.until(lambda: server.get("/api/state")["report"])
        self.assertFalse(server.get("/api/report")["picture"])

    def test_opened_at_a_page(self):
        """The overlay opens Study at its own settings: told once, and not when it was long ago or is no page."""
        server, asked = self.start(), self.data / "study.open"
        place = lambda: server.get("/api/state")["place"]
        self.assertEqual(place(), "")

        def ask(text, age=0):
            asked.with_suffix(".new").write_text(text)
            os.utime(asked.with_suffix(".new"), (time.time() - age,) * 2)
            asked.with_suffix(".new").replace(asked)
            self.until(lambda: not asked.exists())
            time.sleep(0.1)
        ask("settings/overlay", age=300)
        self.assertEqual(place(), "")
        ask("javascript:alert(1)")
        self.assertEqual(place(), "")
        ask("settings/overlay\n")
        self.assertEqual(place(), "settings/overlay")

    def test_report_is_sent(self):
        """Only at the button, and only what the page shows."""
        came, status = [], [201]

        class Receiver(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                came.append((self.headers["X-Yomibento"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(status[0])
                self.end_headers()

            def log_message(self, *args):
                pass
        receiver = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        threading.Thread(target=receiver.serve_forever, daemon=True).start()
        self.addCleanup(receiver.server_close)
        self.addCleanup(receiver.shutdown)
        server = self.server = Server(self.data, YOMIBENTO_REPORTS=f"http://127.0.0.1:{receiver.server_port}/report")
        told = {"kind": "Wrong word", "japanese": "猫だ。", "translation": "A cat.", "more": "", "picture": "/9j/AA=="}
        self.assertEqual(server.get("/api/report", told | {"other": "x"}), {})
        self.assertEqual(came[0][0], "1")
        self.assertEqual({name: came[0][1][name] for name in told}, told)
        self.assertEqual(sorted(came[0][1]), sorted([*told, "version", "system"]))
        for status[0], expected in ((429, 429), (500, 502)):
            self.assertEqual(server.status("/api/report", told), expected)

    def test_a_passage_is_kept_once(self):
        server = self.start()
        kept = lambda: [(s["text"], s["translation"], s["seen"]) for s in server.get("/api/sentences")["sentences"]]
        one, two, three = "創造に まるばつ なんてない", "クリームで会いにいけますか", "今なら会いにいけますか"
        self.append({"type": "line", "at": 1000, "text": f"{one}\n{two}", "translation": "a"}, {"type": "line", "at": 1001, "text": "まる"})
        self.until(lambda: kept() == [("まる", "", 1), (f"{one}\n{two}", "a", 1)])
        # The same without its spaces, and then with one row more.
        self.append({"type": "line", "at": 1002, "text": f"{one}\n{two}".replace(" ", "")})
        self.until(lambda: kept()[0] == (f"{one}\n{two}".replace(" ", ""), "a", 2))
        self.append({"type": "line", "at": 1003, "text": f"{one}\n{two}\n{three}", "translation": "b"})
        whole = (f"{one}\n{two}\n{three}", "b", 3)
        self.until(lambda: kept() == [whole, ("まる", "", 1)])
        # A part of it, twice the same, and a word that is somewhere in it.
        part = {"type": "line", "at": 1004, "text": two, "translation": "c"}
        self.append(part, part, {"type": "line", "at": 1005, "text": "今なら"})
        self.until(lambda: kept() == [("今なら", "", 1), whole[:2] + (4,), ("まる", "", 1)])

    def test_lines_of_older_versions_are_joined_once(self):
        store = Store(self.data / "study.sqlite")
        a, b = "想像に まるばつ\n冷静に 白黒でもない", "クリームで会いにいけますか"
        for i, (text, seen) in enumerate([(a, 2), (a.replace(" ", ""), 1), (f"{a}\n{b}", 3), ("えっ", 1), (b, 1)]):
            store.put("sentence", str(i), {"text": text, "translation": "", "seen": seen, "at": 1000 + i})
        store.close()
        server = self.start()
        kept = lambda: [(s["id"], s["text"], s["seen"]) for s in server.get("/api/sentences")["sentences"]]
        self.until(lambda: kept() == [("2", f"{a}\n{b}", 7), ("3", "えっ", 1)])

    def test_words_of_lines(self):
        from yomibento import lines
        asked = []

        def run(command, text):
            asked.append((command[1], text))
            if command[1] == "portuguese":
                return "o tópico\n"
            words = [{"surface": "猫", "kana": "ねこ", "romaji": "neko", "base": "猫", "type": "名詞", "note": "", "parts": [], "entries": [{"id": 1, "senses": []}]},
                     {"surface": "は", "kana": "", "romaji": "wa", "base": "は", "type": "助詞", "note": "the topic", "parts": [], "entries": []}, {"surface": "。", "plain": True}]
            return "\n".join(json.dumps(x) for x in ({"id": 0, "event": "line", "line": {"text": "猫は。", "words": words}}, {"id": 0, "event": "done"},
                                                     {"id": 1, "event": "error", "message": "no"}))
        with mock.patch.object(lines, "_run", run), mock.patch.object(config, "overlay_program", lambda: "yomibento"):
            first, second = lines.split(["猫は。", "?"])
        self.assertEqual([k for k, _ in asked], ["worker", "portuguese"])
        self.assertEqual([w["surface"] for w in first], ["猫", "は", "。"])
        self.assertEqual((first[0]["entries"], first[1]["note"], first[2]), ([1], ["the topic", "o tópico"], {"surface": "。"}))
        self.assertIsNone(second)
        with mock.patch.object(config, "overlay_program", lambda: None):
            self.assertEqual(lines.split(["猫"]), [None])

    def test_leftover_of_an_interrupted_import(self):
        (self.data / "inbox.taking").write_text(json.dumps({"type": "word", "at": 5, "entry": 2}) + "\n", "utf-8")
        self.start()
        self.until(lambda: self.read("saved.txt") == "2\n" and not (self.data / "inbox.taking").exists())

    def test_words(self):
        server = self.start()
        for entry in (1, 2, 3):
            server.get("/api/words", {"entry": entry})
        server.get("/api/words", {"word": "ぺこ", "meaning": "hungry"})
        self.assertEqual(self.read("saved.txt"), "1\n2\n3\n")
        server.get("/api/words/2", {"known": True, "meaning": "cannot eat hot things", "kana": "ねこじた", "note": "mine"}, "PATCH")
        self.assertEqual(self.read("saved.txt"), "1\n2 known\n3\n")
        page = server.get("/api/words?sort=kana&limit=2&offset=1")
        self.assertEqual((page["total"], [w["kana"] for w in page["words"]]), (4, ["ねこじた", "ねごと"]))
        self.assertEqual(server.get("/api/words?show=known")["total"], 1)
        for q in ("neko", "ネコ", "mine"):
            self.assertIn("2", [w["id"] for w in server.get("/api/words?q=" + urllib.parse.quote(q))["words"]], q)
        self.assertEqual(server.get("/api/words/bulk", {"ids": ["1", "3", "nothing"], "action": "known"}), {"count": 2})
        self.assertEqual(server.get("/api/due")["total"], 1)
        self.assertEqual(server.status("/api/words/2", {"meaning": ""}, "PATCH"), 400)
        self.assertEqual(server.status("/api/words", {"entry": 999}), 404)

    def test_remove_and_restore(self):
        server = self.start()
        server.get("/api/words", {"entry": 1})
        own = server.get("/api/words", {"word": "ぺこ/ぺこ", "meaning": "hungry"})
        for word in ("1", own["id"]):
            path = "/api/words/" + urllib.parse.quote(word, safe="")
            before = server.get(path, {"note": "mine"}, "PATCH")
            self.assertEqual(server.status(path + "/restore", {}), 404)  # it was not removed
            server.get(path, method="DELETE")
            self.assertEqual(server.get("/api/words?q=mine")["total"], 0)
            self.assertEqual(server.get(path + "/restore", {}), before)
            self.assertEqual(server.get("/api/words?q=mine")["total"], 1)
            server.get(path, {"note": ""}, "PATCH")
        self.assertEqual(self.read("saved.txt"), "1\n")
        self.append({"type": "line", "at": 1000.0, "text": "猫だ。"})
        self.until(lambda: server.get("/api/sentences")["total"] == 1)
        line = server.get("/api/sentences")["sentences"][0]
        server.get("/api/sentences/" + line["id"], method="DELETE")
        self.assertEqual(server.get("/api/sentences/" + line["id"] + "/restore", {}), line)
        self.assertEqual(server.get("/api/sentences")["sentences"], [line])
        self.assertEqual(server.status("/api/sentences/nothing/restore", {}), 404)

    def test_review_and_undo(self):
        server = self.start()
        self.assertEqual(server.status("/api/review/undo", {}), 409)
        before = server.get("/api/words", {"entry": 1})
        later = server.get("/api/due")["words"][0]["next"]
        self.assertEqual((len(later), later == sorted(later)), (4, True))
        self.assertEqual(len(server.get("/api/review", {"word": "1", "grade": 3})["next"]), 4)
        self.assertEqual(server.get("/api/due"), {"total": 0, "words": []})
        self.assertEqual(server.get("/api/review/undo", {}), before)
        self.assertEqual(server.get("/api/due?limit=1")["total"], 1)

    def test_dictionary(self):
        server = self.start()
        found = server.get("/api/suggest?q=" + urllib.parse.quote("ね"))
        self.assertEqual([x["id"] for x in found], [4, 5, 1, 6, 3, 2, 8])  # exact, then common, then short
        self.assertEqual(found[2], {"id": 1, "word": "猫", "kana": "ねこ", "gloss": "cat"})
        self.assertEqual(server.get("/api/suggest?q=" + urllib.parse.quote("こーひ"))[0]["word"], "コーヒー")
        self.assertEqual(len(server.get("/api/suggest?q=ne&limit=2")), 2)
        # The keyboard on the screen: kana into words, forms, sentences and the beginning of what is written.
        convert = lambda kana: server.get("/api/convert?q=" + urllib.parse.quote(kana))
        self.assertEqual([c["text"] for c in convert("ねこ")][:3], ["猫", "ねこ", "ネコ"])
        self.assertEqual((convert("ねこ")[0]["id"], convert("ねこ")[0]["kana"], convert("ねこ")[0]["read"]), (1, "ねこ", 2))
        for kana, written in (("ねこがすき", "猫が好き"), ("たべました", "食べました"), ("いった", "行った"), ("いきたい", "行きたい"), ("きた", "来た"),
                              ("こない", "来ない"), ("のんで", "飲んで"), ("たかかった", "高かった"), ("ネコ", "猫"), ("に", "に")):
            self.assertEqual(convert(kana)[0]["text"], written, kana)
        self.assertEqual([convert("たべました")[0][k] for k in ("id", "word", "kana")], [10, "食べる", "たべる"])
        self.assertIn(("猫", 2), [(c["text"], c["read"]) for c in convert("ねこがすき")])
        self.assertEqual(convert(""), [])
        # The page asks several things at once.
        with ThreadPoolExecutor(8) as many:
            self.assertEqual(set(many.map(lambda i: server.get(f"/api/entry/{i % 7 + 1}")["id"] == i % 7 + 1, range(200))), {True})
        self.assertEqual(server.get("/api/search?q=cat&limit=1")[0]["saved"], False)
        entry = server.get("/api/entry/1")
        self.assertEqual((entry["saved"], entry["kanji_info"][0]["literal"], entry["romaji"]), (None, "猫", "neko"))
        self.assertEqual([s["short_for"] for s in entry["senses"]], [None, ["猫車", "ねこぐるま"]])
        self.assertTrue(dictionary.is_current(self.data / "dictionary.sqlite"))
        self.assertFalse(dictionary.is_current(self.data / "study.sqlite"))
        self.assertEqual(server.status("/api/entry/999"), 404)

    def test_settings_and_state(self):
        server = self.start()
        settings = server.get("/api/settings")
        self.assertEqual(settings, {"level": "", "theme": "grape", "appearance": "auto", "language": "en", "voice": "jf_alpha", "voices": [], "updates": "ask", "sync_url": "", "sync_password": False})
        for level in config.LEVELS:
            self.assertEqual(server.get("/api/settings", {"level": level}, "PATCH")["level"], level)
        server.get("/api/settings", {"reading": "kana", "freeze": True, "sync_password": "a-long-password"}, "PATCH")
        # What happens in a game is the overlay's own business.
        self.assertFalse((Path(self.folder.name) / "overlay.json").exists())
        self.assertIs(server.get("/api/settings")["sync_password"], True)
        self.assertEqual(server.status("/api/settings", {"level": "expert"}, "PATCH"), 400)
        with ThreadPoolExecutor(8) as many:  # two windows saving at once
            list(many.map(lambda i: server.get("/api/settings", {"level": ("advanced", "beginner")[i % 2], "sync_url": "x" * i}, "PATCH"), range(60)))
        self.assertIn(json.loads(self.read("config.json"))["level"], ("advanced", "beginner"))
        self.assertIs(server.get("/api/settings", {"level": "advanced", "sync_url": ""}, "PATCH")["sync_password"], True)
        state = server.get("/api/state")
        self.assertEqual(sorted(state), ["appearance", "hosted", "language", "level", "new", "overlay", "place", "progress", "report", "speech", "sync", "theme", "update", "version"])
        self.assertEqual(state["level"], "advanced")

    def test_theme(self):
        server = self.start()
        for theme in config.THEMES:
            self.assertEqual(server.get("/api/settings", {"theme": theme}, "PATCH")["theme"], theme)
            self.assertEqual(json.loads(self.read("shared.json"))["theme"], theme)
            self.assertEqual(server.get("/api/state")["theme"], theme)
        self.assertEqual(server.status("/api/settings", {"theme": "neon"}, "PATCH"), 400)
        self.assertEqual(server.get("/api/settings")["theme"], config.THEMES[-1])
        (Path(self.folder.name) / "shared.json").write_text('{"theme": "neon"}')
        self.assertEqual(server.get("/api/settings")["theme"], "grape")
        self.assertEqual(server.get("/api/state")["theme"], "grape")

    def test_the_level_that_is_no_more(self):
        """Until 0.3.0 there was "fluent" too: whoever chose it has the nearest one, and keeps it when syncing."""
        (self.data / "config.json").write_text('{"level": "fluent", "level_at": 77}', "utf-8")
        server = self.start()
        self.assertEqual((server.get("/api/state")["level"], server.get("/api/settings")["level"]), ("advanced", "advanced"))
        with mock.patch.multiple(config, CONFIG=self.data / "config.json", SHARED=self.data / "shared.json"):
            self.assertEqual(config.choices()["level"], ["advanced", 77])
            # From a copy that is still older, and has it too.
            config.save({"level": "beginner"})
            self.assertTrue(config.take({"level": ["fluent", 9 ** 15]}))
            self.assertEqual(config.load()["level"], "advanced")
        self.assertEqual(server.status("/api/settings", {"level": "fluent"}, "PATCH"), 400)

    def test_light_or_dark(self):
        server = self.start()
        self.assertEqual(server.get("/api/state")["appearance"], "auto")
        for appearance in config.APPEARANCES[::-1]:
            self.assertEqual(server.get("/api/settings", {"appearance": appearance}, "PATCH")["appearance"], appearance)
            self.assertEqual(server.get("/api/state")["appearance"], appearance)
        self.assertEqual(server.status("/api/settings", {"appearance": "neon"}, "PATCH"), 400)
        # The overlay stays as it is.
        self.assertFalse((Path(self.folder.name) / "shared.json").exists() and "appearance" in self.read("shared.json"))

    def test_language(self):
        server = self.start()
        for language in config.LANGUAGES[::-1] + ("pt",):
            self.assertEqual(server.get("/api/settings", {"language": language}, "PATCH")["language"], language)
            self.assertEqual(json.loads(self.read("shared.json"))["language"], language)
            self.assertEqual(server.get("/api/state")["language"], language)
        self.assertEqual(server.status("/api/settings", {"language": "fr"}, "PATCH"), 400)
        self.assertEqual(server.get("/api/settings")["language"], "pt")
        (Path(self.folder.name) / "shared.json").write_text('{"language": "fr"}')
        self.assertEqual(server.get("/api/settings")["language"], "en")
        with urllib.request.urlopen(server.url + "/pt.js", timeout=20) as table:
            self.assertEqual(table.headers["Content-Type"].split(";")[0], "text/javascript")

    @unittest.skipUnless(sys.platform == "linux", "a program that is a script, and a folder of its own for what starts")
    def test_shortcut_and_start_with_the_computer(self):
        fake = self.data / "bin/yomibento"
        fake.parent.mkdir()
        fake.write_text(f"""#!/bin/sh
cd "{self.data}"
if [ "$1" = setting ]; then
  done=0
  if [ "$3" = Ctrl+Alt+Q ]; then done=1; elif [ -n "$2" ]; then printf %s "$3" >"$2"; fi
  starts=false; [ "$(cat startup)" = on ] && starts=true
  echo "{{\\"listens\\":\\"desktop\\",\\"key\\":\\"$(cat key)\\",\\"startup\\":$starts,\\"size\\":\\"$(cat size)\\"}}"
  exit $done
elif [ "$1" = program ]; then
  [ -z "$2" ] || echo "$2 $3" >>chosen
  [ "$3" = pause ] && exit 1
  echo '[{{"id":"/a b","name":"勇者","at":"open","off":false,"pause":false,"lock":""}}]'
elif [ "$1" = background ] || [ "$1" = close ]; then
  echo "$1" >>asked
fi
""")
        fake.chmod(0o755)
        (self.data / "key").write_text("Ctrl+Alt+J")
        (self.data / "startup").write_text("off")
        (self.data / "size").write_text("normal")
        self.server = Server(self.data, XDG_CONFIG_HOME=str(self.data / "home"))
        ask = lambda body: self.server.get("/api/computer", body, "PATCH")
        strip = {"listens": "desktop", "key": "Ctrl+Alt+J", "startup": False, "size": "normal"}
        self.assertEqual(self.server.get("/api/computer"), {"overlay": strip, "study": False})
        self.assertEqual(ask({"key": "Ctrl+Alt+K"}), {"overlay": strip | {"key": "Ctrl+Alt+K"}, "study": False, "done": True})
        taken = ask({"key": "Ctrl+Alt+Q"})
        self.assertEqual((taken["done"], taken["overlay"]["key"]), (False, "Ctrl+Alt+K"))
        self.assertEqual(ask({"size": "large"})["overlay"]["size"], "large")
        # What is chosen for a program. What the overlay refuses is not done.
        programs = self.server.get("/api/computer/programs")["programs"]
        self.assertEqual([p["name"] for p in programs], ["勇者"])
        choose = lambda body: self.server.get("/api/computer/programs", body, "PATCH")
        self.assertEqual(choose({"id": "/a b", "to": "never"}), {"programs": programs, "done": True})
        self.assertFalse(choose({"id": "/a b", "to": "pause"})["done"])
        self.assertEqual(self.read("chosen"), "/a b never\n/a b pause\n")
        for body in ({"id": "/a b"}, {"id": "", "to": "never"}, {"id": "/a b", "to": "delete"}):
            self.assertEqual(self.server.status("/api/computer/programs", body, "PATCH"), 400)
        # Each on its own.
        entry = self.data / "home/autostart/yomibento-study.desktop"
        both = lambda body: (lambda now: (now["overlay"]["startup"], now["study"]))(ask(body))
        self.assertEqual(both({"study": True}), (False, True))
        self.assertIn(" -m yomibento study\n", entry.read_text("utf-8"))
        self.assertEqual(both({"startup": True}), (True, True))
        self.assertEqual(both({"study": False}), (True, False))
        self.assertFalse(entry.exists())
        for body in ({"key": 5}, {"study": "yes"}, {"startup": "on"}, {"pinned": "x"}, {"size": "large", "ground": "80"}, {}):
            self.assertEqual(self.server.status("/api/computer", body, "PATCH"), 400)
        # How much help the strip gives goes with the level.
        for level, reading in {"intermediate": "kana", "advanced": "none", "beginner": "romaji"}.items():
            self.server.get("/api/settings", {"level": level}, "PATCH")
            self.assertEqual(self.read("reading"), reading)
        # The shortcut in use, pressed while the page waits for a new one.
        self.server.get("/api/computer/listen", {"on": True})
        self.assertFalse(self.server.get("/api/computer/pressed")["pressed"])
        since = self.read("shortcut.wait")
        self.assertAlmostEqual(int(since) / 1000, time.time(), delta=10)
        (self.data / "shortcut.wait").write_text(since + " pressed")
        self.assertTrue(self.server.get("/api/computer/pressed")["pressed"])
        self.server.get("/api/computer/listen", {"on": False})
        self.assertFalse((self.data / "shortcut.wait").exists())
        # Both programs know the introduction's line: the overlay reads only that one while it goes on.
        line = re.search(r'TEST_LINE: str = "(.+)"', (ROOT / "overlay/settings.blood").read_text("utf-8"))[1]
        words = re.search(r"const LINE = (.+?);\n", (config.WEB / "intro.js").read_text("utf-8"), re.S)[1]
        self.assertEqual("".join(re.findall(r'\["([^"]+)"', words)), line)
        # The introduction: the overlay runs beside it and tells how far one came, until it ends or is skipped.
        self.assertEqual(self.server.get("/api/computer/intro"), {"step": ""})
        self.assertEqual(self.server.get("/api/computer/intro", {"on": True}), {"step": ""})
        since = self.read("intro.wait")
        self.assertAlmostEqual(int(since) / 1000, time.time(), delta=10)
        for _ in range(100):
            if (self.data / "asked").exists():
                break
            time.sleep(0.05)
        self.assertEqual(self.read("asked"), "background\n")
        (self.data / "intro.wait").write_text(since + " line")
        self.assertEqual(self.server.get("/api/computer/intro"), {"step": "line"})
        self.assertEqual(self.server.get("/api/computer/intro", {"on": False}), {"step": ""})
        self.assertFalse((self.data / "intro.wait").exists())
        self.assertEqual(self.read("asked"), "background\nclose\n")
        # An overlay from before 0.1.1 knows neither.
        fake.write_text("#!/bin/sh\necho 'use: yomibento' >&2\nexit 2\n")
        self.assertEqual(self.server.get("/api/computer"), {"overlay": None, "study": False})

    def test_only_this_computer(self):
        server = self.start()
        self.assertEqual(server.status("/api/state", Host="evil.example"), 401)
        self.assertEqual(server.status("/api/words", {"entry": 1}, **{"X-Yomibento": "0"}), 403)
        for path in ("/api/capture", "/api/analyze", "/api/toggle", "/api/sync"):
            self.assertEqual(server.status(path, {}), 404, path)
        self.assertEqual(server.status("/../store.py"), 404)
        with urllib.request.urlopen(server.url + "/", timeout=20) as page:  # no inline scripts or styles
            self.assertNotIn("unsafe", page.headers["Content-Security-Policy"])
        self.assertEqual(server.get("/api/window", {}), {"shown": False})

    def test_drawings_and_nothing_else_from_a_folder(self):
        server = self.start()
        with urllib.request.urlopen(server.url + "/art/oops.svg", timeout=20) as drawing:
            self.assertEqual(drawing.headers["Content-Type"].split(";")[0], "image/svg+xml")
            self.assertIn(b"<svg", drawing.read(200))
        for path in ("/art/../server.py", "/art/../../store.py", "/art/..%2F..%2Fstore.py", "/art/%2e%2e/index.html",
                     "/art/../index.html", "/art/x/oops.svg", "/art/oops.js", "/art/", "/art", "/other/oops.svg"):
            self.assertEqual(server.status(path), 404, path)
        # Every drawing a page asks for is there, and no other.
        web = ROOT / "yomibento/web"
        code = "".join(f.read_text("utf-8") for f in web.glob("*.js"))
        asked = set(re.findall(r'"([a-z-]+)"', " ".join(re.findall(r"\bart\((.*)", code))))
        drawn = {f.stem for f in (web / "art").glob("*.svg")}
        self.assertEqual(drawn, drawn & asked)
        for name in re.findall(r'\bart\("([a-z-]+)"', code):
            self.assertIn(name, drawn)

    def test_study_loads_nothing_heavy(self):
        code = "import sys, yomibento.__main__, yomibento.server; print(*sys.modules)"
        loaded = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual([m for m in loaded if m.split(".")[0] in ("legacy", "fsrs", "urllib3", "PySide6", "numpy")], [])


class Releases:
    """What GitHub answers about the newest version, and its files."""

    def __init__(self, version, name="", content=b"", digest=None):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = content if self.path == "/file" else json.dumps({"tag_name": "v" + version, "assets": [{
                    "name": name, "size": len(content), "digest": "sha256:" + (digest or hashlib.sha256(content).hexdigest()),
                    "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/file"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/latest"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Update(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.data = Path(self.folder.name)
        tiny_dictionary(self.data)
        self.addCleanup(self.folder.cleanup)

    def start(self, releases, **env):
        self.addCleanup(releases.close)
        server = Server(self.data, YOMIBENTO_UPDATES=releases.url, **env)
        self.addCleanup(server.stop)
        return server

    def until(self, server, check):
        facts = None
        for _ in range(200):
            try:
                facts = server.get("/api/update")
                if check(facts):
                    return facts
            except OSError:  # between the old one and the new one
                pass
            time.sleep(0.1)
        self.fail(f"it did not happen: {facts}")

    def test_versions(self):
        self.assertTrue(update.newer("0.1.1", "0.1.0") and update.newer("0.10.0", "0.9.9") and update.newer("1.0", "0.9.9"))
        self.assertFalse(update.newer("0.1.0", "0.1.0") or update.newer("0.0.9", "0.1.0") or update.newer("", "0.1.0"))

    def test_a_source_only_says_so(self):
        server = self.start(Releases("99.0.0"))
        found = self.until(server, lambda f: f["checked"])  # by itself, soon after the start
        self.assertEqual((found["latest"], found["by_itself"], found["state"]), ("99.0.0", False, "idle"))
        self.assertEqual(server.get("/api/state")["update"], "99.0.0")
        self.assertEqual(server.get("/api/update", {"do": "install"})["state"], "idle")
        self.assertEqual(server.status("/api/update", {"do": "dance"}), 400)

    def test_off_asks_nobody(self):
        (self.data / "config.json").write_text('{"updates": "off"}')
        server = self.start(Releases("99.0.0"))
        time.sleep(4)
        self.assertEqual(server.get("/api/update")["checked"], 0)
        self.assertEqual(server.get("/api/update", {"do": "check"})["latest"], "99.0.0")
        self.assertEqual(server.status("/api/settings", {"updates": "often"}, "PATCH"), 400)

    @unittest.skipUnless(sys.platform == "linux", "the packages of the others are tried in tests/package.py")
    def test_installs_and_comes_back(self):
        app = self.data / "app"
        shutil.copytree(ROOT / "yomibento", app / "yomibento", ignore=shutil.ignore_patterns("__pycache__"))
        (app / "build.txt").write_text("0.0.1 old\n")
        (self.data / "venv/bin").mkdir(parents=True)
        (self.data / "venv/bin/python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        (self.data / "venv/bin/python").chmod(0o755)
        package = f'#!/bin/sh\necho "$@" >"{self.data}/asked"\necho "99.0.0 new" >"{app}/build.txt"\n'.encode()
        env = {"PYTHONPATH": str(app), "XDG_RUNTIME_DIR": self.folder.name, "FROM": str(app)}
        broken = self.start(Releases("99.0.0", update.PACKAGE, package, "0" * 64), **env)
        self.until(broken, lambda f: f["latest"])
        broken.get("/api/update", {"do": "install"})
        self.assertIn("downloaded", self.until(broken, lambda f: f["state"] == "failed")["error"])
        self.assertFalse((self.data / "asked").exists())
        server = self.start(Releases("99.0.0", update.PACKAGE, package), **env)
        self.assertEqual(self.until(server, lambda f: f["latest"])["version"], "0.0.1")
        server.get("/api/update", {"do": "install"})
        found = self.until(server, lambda f: f["version"] == "99.0.0" and f["checked"])
        self.assertEqual((found["latest"], found["state"]), ("", "idle"))
        self.assertEqual((self.data / "asked").read_text().split(), ["--install", "--no-translation"])


class Online(unittest.TestCase):
    PASSWORD = "長いパスワード-for-tests"

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        tiny_dictionary(Path(self.folder.name))
        self.server = Server(self.folder.name, "host", YOMIBENTO_PASSWORD=self.PASSWORD)

    def tearDown(self):
        code, errors = self.server.stop()
        self.assertEqual((code, "Traceback" in errors), (0, False), errors)
        self.folder.cleanup()

    def test_password(self):
        status = self.server.status
        for path in ("/api/state", "/api/words", "/api/settings", "/api/export/json", "/api/events"):
            self.assertEqual(status(path), 401)
        self.assertEqual(status("/api/sync", {"rows": []}), 401)
        self.assertEqual(status("/api/state", Authorization=basic("wrong")), 401)
        _, headers = self.server.call("/api/login", {"password": self.PASSWORD})
        self.assertIn("HttpOnly; SameSite=Strict", headers["Set-Cookie"])
        self.assertEqual(status("/api/state", Cookie=headers["Set-Cookie"].split(";")[0]), 200)

    def test_settings_have_only_the_level(self):
        auth = {"Authorization": basic(self.PASSWORD)}
        body = {"level": "advanced", "reading": "none", "sync_url": "https://example.org"}
        mine = {"level": "advanced", "theme": "grape", "appearance": "auto", "language": "en", "voice": "jf_alpha", "voices": []}
        self.assertEqual(self.server.call("/api/settings", body, "PATCH", **auth)[0], mine)
        self.assertEqual(self.server.call("/api/settings", **auth)[0], mine)
        self.assertFalse((Path(self.folder.name) / "overlay.json").exists())
        self.assertFalse((Path(self.folder.name) / "saved.txt").exists())
        self.assertEqual(self.server.status("/api/window", {}, **auth), 404)

    def test_guessing_is_limited_for_each_address(self):
        call, status = self.server.call, self.server.status
        cookie = call("/api/login", {"password": self.PASSWORD})[1]["Set-Cookie"].split(";")[0]
        bad, good = basic("wrong"), basic(self.PASSWORD)
        for i in range(10):  # the visitor cannot escape by inventing addresses in front
            there = {"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.5"}
            self.assertEqual(status("/api/login", {"password": "no"}, **there) if i % 2 else
                             status("/api/state", Authorization=bad, **there), 401)
        there = {"X-Forwarded-For": "203.0.113.5"}
        self.assertEqual(status("/api/state", Authorization=good, **there), 429)
        self.assertEqual(status("/api/login", {"password": self.PASSWORD}, **there), 429)
        self.assertEqual(status("/api/state", Cookie=cookie, **there), 200)
        self.assertEqual(status("/api/state", Authorization=good, **{"X-Forwarded-For": "198.51.100.7"}), 200)

    def test_one_theme_everywhere(self):
        auth = {"Authorization": basic(self.PASSWORD)}
        there = lambda: self.server.call("/api/settings", **auth)[0]
        choose = lambda body: self.server.call("/api/settings", body, "PATCH", **auth)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            shared = lambda: json.loads((folder / "shared.json").read_text("utf-8"))
            # From 0.1.0: Study and the overlay each had a theme of their own.
            (folder / "config.json").write_text(json.dumps({"theme": "plain", "level": "beginner", "sync_url": self.server.url, "sync_password": self.PASSWORD}), "utf-8")
            (folder / "overlay.json").write_text('{"theme":"tako","language":"pt"}', "utf-8")
            here = Server(folder)
            try:
                mine = here.get("/api/settings")
                self.assertEqual((mine["theme"], mine["language"]), ("plain", "pt"))
                self.assertNotIn("theme", (folder / "config.json").read_text("utf-8"))
                self.assertIs(mine["sync_password"], True)
                def soon(check):
                    for _ in range(100):
                        if check():
                            return
                        time.sleep(0.1)
                    self.fail("the choice did not arrive")
                soon(lambda: there() == {"level": "beginner", "theme": "plain", "appearance": "auto", "language": "pt", "voice": "jf_alpha", "voices": []})
                # Chosen online, then something here wakes the exchange.
                choose({"theme": "milk", "appearance": "dark"})
                here.get("/api/settings", {"level": "advanced"}, "PATCH")
                soon(lambda: here.get("/api/settings")["theme"] == "milk" == shared()["theme"] and there()["level"] == "advanced")
                self.assertEqual(here.get("/api/settings")["appearance"], "dark")
                # Chosen in the overlay, which writes the file.
                config.write(folder / "shared.json", json.dumps(shared() | {"theme": "matcha", "theme_at": shared()["theme_at"] + 1}))
                soon(lambda: there()["theme"] == "matcha" == here.get("/api/settings")["theme"])
                # An older version sends none, and nonsense changes nothing.
                for choices in ({}, {"choices": None}, {"choices": {"theme": ["neon", 9 ** 20], "level": ["fluent", "now"]}}):
                    self.server.call("/api/sync", {"rows": [], "since": 0} | choices, **auth)
                self.assertEqual(there(), {"level": "advanced", "theme": "matcha", "appearance": "dark", "language": "pt", "voice": "jf_alpha", "voices": []})
            finally:
                here.stop()

    def test_two_devices_meet(self):
        with tempfile.TemporaryDirectory() as folder:
            one, two = Store(folder + "/one"), Store(folder + "/two")
            original = config.load
            for name in ("CONFIG", "SHARED"):  # never the tester's own
                away = mock.patch.object(config, name, Path(folder) / f"{name}.json")
                away.start()
                self.addCleanup(away.stop)
            config.load = lambda: config.DEFAULTS | {"sync_url": self.server.url, "sync_password": self.PASSWORD}
            try:
                one.save_word("猫", "ねこ", "cat", 1)
                for i in range(700):
                    one.put("sentence", str(i), {"text": str(i), "at": i})
                self.assertEqual(sync.run(one), {"on": True, "error": "", "version": update.VERSION, "update": ""})
                two.words_changed = False
                self.assertEqual(sync.run(two)["error"], "")
                self.assertTrue(two.words_changed)  # so saved.txt is written again
                self.assertEqual(len(two.all("sentence")), 700)
                two.review("1", 3)
                one.delete("sentence", "5")
                one.delete("sentence", "6")
                for s in (one, two):
                    sync.run(s)
                self.assertIsNone(two.get("sentence", "6"))
                one.restore("sentence", "6")  # a restored row travels like any change
                for s in (two, one, two):
                    sync.run(s)
                self.assertEqual(one.progress()["reviews"], 1)
                self.assertEqual(one.get("word", "1"), two.get("word", "1"))
                self.assertIsNone(two.get("sentence", "5"))
                self.assertEqual(two.get("sentence", "6")["text"], "6")
                # The same address with an empty database: everything goes there again, long rows in several batches.
                for i in range(300):
                    one.put("sentence", "long" + str(i), {"text": "長" * 2000, "translation": "\n" * 2000, "at": i})
                with tempfile.TemporaryDirectory() as empty:
                    other = Server(empty, "host", YOMIBENTO_PASSWORD=self.PASSWORD)
                    config.load = lambda: config.DEFAULTS | {"sync_url": other.url, "sync_password": self.PASSWORD}
                    one.state("remote", other.url)
                    two.close()
                    two = Store(folder + "/three")
                    try:
                        for s in (one, two):
                            self.assertEqual(sync.run(s)["error"], "")
                    finally:
                        other.stop()
                    self.assertEqual(len(two.all("sentence")), len(one.all("sentence")))
            finally:
                config.load = original
                one.close()
                two.close()


# Just enough of JavaScript to find its strings.
TOKEN = re.compile(r"""(?P<space>\s+|//[^\n]*|/\*.*?\*/)|(?P<string>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|(?P<template>`)|(?P<word>[\w$]+)|(?P<punct>.)""", re.S)
REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")


def tokens(code, i=0, inside=False):
    """[(kind, text)] and where it ended. A template gives its fixed parts, with {} for each value."""
    out, depth, last = [], 0, ""
    while i < len(code):
        if code[i] == "/" and code[i:i + 2] not in ("//", "/*") and (last in "(,=:[!&|?{};+-*%<>~^" or last == "return"):
            found = REGEX.match(code, i)
            if found:
                i, last = found.end(), ")"
                continue
        found = TOKEN.match(code, i)
        kind, text, i = found.lastgroup, found[0], found.end()
        if kind == "space":
            continue
        if kind == "template":
            fixed = ""
            while code[i] != "`":
                if code.startswith("${", i):
                    inner, i = tokens(code, i + 2, True)
                    out += inner
                    fixed += "{}"
                else:
                    size = 2 if code[i] == "\\" else 1
                    fixed, i = fixed + code[i:i + size], i + size
            i += 1
            out.append(("template", fixed))
            last = ")"
            continue
        if inside and text in ("{", "}"):
            if text == "}" and not depth:
                return out, i
            depth += 1 if text == "{" else -1
        out.append((kind, text[1:-1] if kind == "string" else text))
        last = text if kind == "punct" or text == "return" else ")"
    return out, i


@unittest.skipIf(sys.platform == "win32", "the online copy runs in a container")
class Follows(unittest.TestCase):
    """The online copy becomes the version that the app has."""
    AUTH = {"Authorization": basic(Online.PASSWORD)}

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.data = Path(self.folder.name).resolve()
        self.program = self.data / "program"
        tiny_dictionary(self.data)

    def package(self, version, main=None):
        with tempfile.TemporaryDirectory() as made:
            made = Path(made)
            shutil.copytree(ROOT / "yomibento", made / "yomibento", ignore=shutil.ignore_patterns("__pycache__"))
            (made / "packaging").mkdir()
            (made / "packaging/version.txt").write_text(version + "\n")
            if main:
                (made / "yomibento/__main__.py").write_text(main)
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w:gz") as archive:
                for name in ("yomibento", "packaging"):
                    archive.add(made / name, name)
            return out.getvalue()

    def start(self, content, digest=None):
        releases = Releases("99.0.0", "Ukiwa-online.tar.gz", content, digest)
        self.addCleanup(releases.close)
        server = Server(self.data, "host", YOMIBENTO_PASSWORD=Online.PASSWORD, YOMIBENTO_PROGRAM=str(self.program), YOMIBENTO_UPDATES=releases.url)
        self.addCleanup(server.stop)
        return server

    def say(self, server, version):
        return server.call("/api/sync", {"rows": [], "since": 0, "version": version}, **self.AUTH)[0]

    def until(self, check):
        for _ in range(200):
            try:
                if check():
                    return
            except OSError:  # between the old one and the new one
                pass
            time.sleep(0.1)
        self.fail("it did not happen")

    def test_becomes_the_version_of_the_app(self):
        server = self.start(self.package("99.0.0"))
        for version in (update.VERSION, "0.0.1", "../99.0.0", "99", None, 99, ["99.0.0"]):
            self.assertEqual(self.say(server, version)["update"], "", version)
        self.assertFalse(self.program.exists())
        server.call("/api/words", {"word": "猫", "kana": "ねこ", "meaning": "cat"}, **self.AUTH)
        self.assertEqual([self.say(server, "99.0.0")[k] for k in ("version", "update")], [update.VERSION, "updating"])
        self.until(lambda: self.say(server, "99.0.0")["version"] == "99.0.0")
        self.assertEqual(self.say(server, "99.0.0")["update"], "")
        self.assertEqual(server.call("/api/words", **self.AUTH)[0]["words"][0]["word"], "猫")
        self.until(lambda: [f.name for f in self.program.iterdir()] == ["99.0.0"])
        # The container starts again: the image's version hands over to it.
        server.stop()
        self.assertEqual(self.say(self.start(b""), "99.0.0")["version"], "99.0.0")

    def test_a_damaged_download_changes_nothing(self):
        server = self.start(self.package("99.0.0"), "0" * 64)
        self.assertEqual(self.say(server, "99.0.0")["update"], "updating")
        self.until(lambda: self.say(server, "99.0.0")["update"] == "")
        self.assertEqual(self.say(server, "99.0.0")["version"], update.VERSION)
        self.assertFalse(self.program.exists())

    def test_what_needs_a_new_image_says_so(self):
        server = self.start(self.package("99.0.0", "raise SystemExit('the dictionary is of another form')"))
        self.assertEqual(self.say(server, "99.0.0")["update"], "updating")
        self.until(lambda: self.say(server, "99.0.0")["update"] == "rebuild")
        # It says so before it clears away what it tried.
        self.until(lambda: [f.name for f in self.program.iterdir()] == ["failed"])

    def test_gives_up_on_a_version_that_does_not_start(self):
        with tarfile.open(fileobj=io.BytesIO(self.package("99.0.0", "raise SystemExit(3)"))) as archive:
            archive.extractall(self.program / "99.0.0", filter="data")
        for _ in range(3):
            with self.assertRaises(RuntimeError):
                self.start(b"")
        self.assertEqual([self.say(self.start(b""), "99.0.0")[k] for k in ("version", "update")], [update.VERSION, "rebuild"])


class Portuguese(unittest.TestCase):
    """web/pt.js against everything the app can say in English."""

    # Text in the code that is not to be translated: names, and a list of romaji.
    AS_IT_IS = {"Ukiwa", "Ukiwa Study", "Hero, won't you save this village?", "Fn+", "X-Yomibento", "Content-Type", "English", "Português (Brasil)",
                "ky sh ch ny hy my ry gy j by py", "result error", "Ctrl", "Alt", "Shift", "Meta",
                "Wikimedia Commons", "CC BY 4.0", "JMdict", "Tatoeba", "CC BY 2.0 FR", "CC BY-SA 4.0", "CC BY 3.0", "PaddleOCR", "Kellenok", "Sugoi V4", "Koniwa", "Kokoro-82M", "GNU AGPL 3.0",
                # A drawing of the style sheet that a script puts together: a bead on a slider.
                "radial-gradient(circle at calc(12px + (100% - 24px) * {}) 50%,var(--{}) 3px,var(--surface) 3.5px,var(--surface) 5px,transparent 5.5px)"}

    @classmethod
    def setUpClass(cls):
        def once(pairs):
            keys = [k for k, _ in pairs]
            assert len(keys) == len(set(keys)), "twice in pt.js: " + str({k for k in keys if keys.count(k) > 1})
            return dict(pairs)
        text = (config.WEB / "pt.js").read_text("utf-8")
        cls.table = json.loads(text[text.index("{"):text.rindex("}") + 1], object_pairs_hook=once)
        cls.marked, cls.bare = set(), []
        for file in sorted(config.WEB.glob("*.js")):
            if file.name != "pt.js":
                cls.read(file)

    @classmethod
    def read(cls, file):
        """The texts marked with t(), msg() or plural(), and those that look like text and are not."""
        found = tokens(file.read_text("utf-8"))[0]
        marked = set()
        for n, (_, word) in enumerate(found):
            if word in ("t", "msg", "plural") and found[n + 1] == ("punct", "("):
                depth, argument = 0, 0
                for m in range(n + 1, len(found)):
                    kind, text = found[m]
                    if kind == "punct" and text in "([{":
                        depth += 1
                    elif kind == "punct" and text in ")]}":
                        depth -= 1
                        if not depth:
                            break
                    elif (kind, text) == ("punct", ",") and depth == 1:
                        argument += 1
                    elif kind == "string" and depth == 1 and argument in ((1, 2) if word == "plural" else (0,)):
                        marked.add(m)
        for n, (kind, text) in enumerate(found):
            if n in marked:
                cls.marked.add(json.loads(f'"{text}"'))
            elif kind in ("string", "template") and not text.startswith("https://") and re.search(
                    r"[A-Z][a-z]|[A-Za-z]{2,}[.…?!]( |$)|[A-Za-z]{2,},? [A-Za-z]{2,}", text.replace("{}", " ")):
                before = [t for _, t in found[max(0, n - 3):n]]
                # A class, a selector, the name of an attribute, of a key or of a route.
                if not (before[-2:] in (["class", ":"], ["api", "("], ["querySelector", "("], ["querySelectorAll", "("],
                                        ["closest", "("], ["setAttribute", "("]) or before == ["=", "=", "="] or text in cls.AS_IT_IS):
                    cls.bare.append(f"{file.name}: {text}")

    def said_by_python(self):
        """The messages of the server and of the starter, with {} where a value goes."""
        def text(node):
            if isinstance(node, ast.Constant):
                return [node.value] if isinstance(node.value, str) and node.value else []
            if isinstance(node, ast.JoinedStr):
                return ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)]
            if isinstance(node, ast.BinOp):
                return [(text(node.left) or ["{}"])[0] + (text(node.right) or ["{}"])[0]]
            if isinstance(node, ast.IfExp):
                return text(node.body) + text(node.orelse)
            return []
        said = []
        for name in ("server.py", "sync.py", "update.py", "__main__.py"):
            for node in ast.walk(ast.parse((ROOT / "yomibento" / name).read_text("utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("Problem", "say"):
                    said += text(node.args[1 if node.func.id == "Problem" else 0])
                if isinstance(node, ast.Call):
                    said += [t for k in node.keywords if k.arg == "error" for t in text(k.value)]
                if isinstance(node, ast.Dict):
                    said += [t for k, v in zip(node.keys, node.values) if getattr(k, "value", "") == "error" for t in text(v)]
        return said

    def tags(self):
        """The parts of speech and notes of the dictionary that install.py fetches."""
        listed = json.loads((ROOT / "tests/jmdict_tags.json").read_text("utf-8"))
        self.assertTrue(f'VERSION = "{listed["version"]}"' in (ROOT / "install.py").read_text("utf-8"),
                        "another dictionary: list its parts of speech and notes again")
        return set(listed["pos"] + listed["misc"])

    @staticmethod
    def covers(key, message):
        """Whether the page finds this key for a message, as told() in common.js does."""
        return key == message or "{" in key and re.fullmatch(".+".join(map(re.escape, re.split(r"\{\w+\}", key))), message)

    def test_everything_has_its_portuguese(self):
        self.assertEqual(self.bare, [], "text that is not marked with t(), msg() or plural()")
        said = self.said_by_python()
        self.assertEqual(sorted(self.marked - set(self.table)), [], "in the code")
        self.assertEqual(sorted({s for s in said if not any(self.covers(k, s) for k in self.table)}), [], "said by the server")
        self.assertEqual(sorted(self.tags() - set(self.table)), [], "in the dictionary")

    def test_nothing_is_left_over(self):
        said, used = self.said_by_python(), self.marked | self.tags()
        self.assertEqual([k for k in self.table if k not in used and not any(self.covers(k, s) for s in said)], [])

    def test_values_have_their_places(self):
        for english, portuguese in self.table.items():
            self.assertTrue(portuguese.strip(), english)
            self.assertLessEqual(set(re.findall(r"\{\w+\}", portuguese)), set(re.findall(r"\{\w+\}", english)), english)


class Name(unittest.TestCase):
    """What a version from before 0.3.0 left under its name."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def renewed(self, system, files):
        with mock.patch.object(startup.sys, "platform", system), mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.folder)), \
                mock.patch.object(startup.Path, "home", return_value=self.folder):
            for name, text in files.items():
                startup._entry().parent.mkdir(parents=True, exist_ok=True)
                startup._entry().with_name(name).write_text(text, "utf-8")
            startup.renew()
            return {p.name: p.read_text("utf-8") for p in startup._entry().parent.iterdir()}

    def test_what_starts_with_the_computer_goes_on(self):
        ours = "[Desktop Entry]\nType=Application\nName=Yomibento{}\nExec=\"/home/a/yomibento\" background\nX-Yomibento=1\nX-GNOME-Autostart-enabled=false\n"
        self.assertEqual(self.renewed("linux", {"yomibento-study.desktop": ours.format(" Study"), "yomibento.desktop": ours.format(""), "other.desktop": "Name=Yomibento\n"}),
                         {"yomibento-study.desktop": ours.format(" Study").replace("Name=Yomibento", "Name=Ukiwa"),
                          "yomibento.desktop": ours.format("").replace("Name=Yomibento", "Name=Ukiwa"), "other.desktop": "Name=Yomibento\n"})

    def test_what_starts_with_the_mac_goes_on(self):
        plist = "<string>io.github.betoweber.yomibento</string><string>/usr/bin/open</string><string>/Users/a/Applications/{}.app</string>"
        self.assertEqual(self.renewed("darwin", {"io.github.betoweber.yomibento-study.plist": plist.format("Yomibento Study"), "io.github.betoweber.yomibento.plist": plist.format("Yomibento")}),
                         {"io.github.betoweber.yomibento-study.plist": plist.format("Ukiwa Study"), "io.github.betoweber.yomibento.plist": plist.format("Ukiwa")})

    def test_the_mac_app_leaves_its_first_place(self):
        before = self.folder / "Yomibento.app"
        with mock.patch.object(install, "MAC_APP_BEFORE", before):
            (before / "Contents").mkdir(parents=True)
            (before / "Contents/Info.plist").write_text("somebody else's", "utf-8")
            install.remove_app_before()
            self.assertTrue(before.exists())
            (before / "Contents/Info.plist").write_text(f"<string>{install.BUNDLE}</string>", "utf-8")
            install.remove_app_before()
            self.assertFalse(before.exists())
            if os.name != "nt":
                before.symlink_to("Ukiwa.app")
                install.remove_app_before()
                self.assertFalse(os.path.lexists(before))


class Icon(unittest.TestCase):
    def test_every_desktop_can_draw_it(self):
        """Qt, which draws the menu and the task bar of KDE, paints what cuts a shape as a black shape of its own."""
        root = Path(__file__).parents[1]
        for path in [*(root / "yomibento/web" / name for name in ("ukiwa.svg", "small.svg", "name.svg")), *(root / "packaging").glob("*.svg")]:
            used = set(re.findall(r"<([\w:]+)", path.read_text("utf-8")))
            self.assertLessEqual(used, {"svg", "g", "path", "circle", "rect"}, path)
            self.assertNotRegex(path.read_text("utf-8"), r"url\(|style=|clip-path|mask=|filter=", path)

    def test_the_menu_names_one_that_is_there(self):
        self.assertTrue(install.ICON.is_file())
        # A desktop keeps the picture of a path it has drawn before: this one was wrong until 0.3.1.
        self.assertNotEqual(install.ICON.name, "icon.svg")


class Gnome(unittest.TestCase):
    """The shortcut that install.py gives to GNOME, with a list that stands in for its settings."""

    def setUp(self):
        self.kept = {"custom-keybindings": "['/others/one/']"}

    def gsettings(self, command, **_):
        _, verb, where, *rest = command
        if verb == "get":
            return mock.Mock(stdout=self.kept[rest[0]] + "\n")
        if verb == "set":
            self.kept[rest[0]] = rest[1]
        elif verb == "reset-recursively":
            for key in ("name", "command", "binding"):
                self.kept.pop(key)
        return mock.Mock(stdout="")

    def shortcut(self, keys, wanted=True):
        with mock.patch.object(install.subprocess, "run", self.gsettings), \
                mock.patch.object(install, "SHORTCUTS", [("toggle", "Ukiwa", keys)]):
            self.assertTrue(install.gnome_shortcuts(wanted))

    def test_any_key(self):
        for keys, written in {"Ctrl+Alt+J": "<Ctrl><Alt>j", "F8": "F8", "Shift+F8": "<Shift>F8", "Ctrl+F12": "<Ctrl>F12", "Alt+Shift+7": "<Alt><Shift>7",
                              "Ctrl+space": "<Ctrl>space", "Meta+Insert": "<Super>Insert", "PageUp": "Page_Up", "Ctrl+PageDown": "<Ctrl>Page_Down"}.items():
            self.setUp()
            self.shortcut(keys)
            self.assertEqual(ast.literal_eval(self.kept["binding"]), written)

    def test_who_had_the_overlay_keeps_the_old_key(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.multiple(install, DATA=Path(folder), OVERLAY=Path(folder) / "bin/yomibento"):
            file = Path(folder) / "overlay.json"

            def key():
                install.first_key()
                return json.loads(file.read_text("utf-8"))["read_key"]
            self.assertEqual(key(), "Shift+F8")
            (Path(folder) / "models/ocr").mkdir(parents=True)
            self.assertEqual(key(), "Shift+F8")  # an installation that stopped halfway and goes on
            file.unlink()
            self.assertEqual(key(), "Ctrl+Alt+J")
            file.write_text('{"read_key":"F9","size":"large"}')
            self.assertEqual(key(), "F9")
            file.write_text('{"size":"large"}')
            self.assertEqual(key(), "Ctrl+Alt+J")
            self.assertEqual(json.loads(file.read_text("utf-8"))["size"], "large")

    def test_plasma_keeps_the_key_of_our_entry(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(install, "APPS", Path(folder)):
            entry = Path(folder) / "yomibento-toggle.desktop"
            self.assertEqual(install.plasma_key("toggle", "Shift+F8"), "Shift+F8")
            entry.write_text("[Desktop Entry]\nX-KDE-Shortcuts=Ctrl+Alt+J\n")
            self.assertEqual(install.plasma_key("toggle", "Shift+F8"), "Shift+F8")  # somebody else's
            entry.write_text("[Desktop Entry]\nX-Yomibento=1\nX-KDE-Shortcuts=Ctrl+Alt+J\n")
            self.assertEqual(install.plasma_key("toggle", "Shift+F8"), "Ctrl+Alt+J")

    def test_a_key_you_changed_stays_and_goes_with_the_program(self):
        self.shortcut("Ctrl+Alt+J")
        self.assertEqual(len(ast.literal_eval(self.kept["custom-keybindings"])), 2)
        self.kept["binding"] = "'F9'"
        self.shortcut("Ctrl+Alt+J")
        self.assertEqual(self.kept["binding"], "'F9'")
        self.shortcut("Ctrl+Alt+J", wanted=False)
        self.assertEqual(self.kept, {"custom-keybindings": "['/others/one/']"})


class Sounds(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        models = Path(folder.name) / "models/tts"
        for file in (*(models / f"{voice}.bin" for voice in config.VOICES), models / "kokoro.onnx"):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        for patch in (mock.patch.object(config, "VOICE", Path(folder.name)),
                      mock.patch.object(speech, "_ort_lib_path", lambda: models / "kokoro.onnx"),
                      mock.patch.object(speech, "speak", lambda text, voice: f"{voice}: {text}".encode())):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_kana_alone_is_its_recording_in_every_voice(self):
        for voice in config.VOICES:
            with mock.patch.object(config, "load", lambda: config.DEFAULTS | {"voice": voice}):
                self.assertEqual(speech.chosen(), voice)
                for kana, name in speech.KANA_CLIP.items():
                    recording = "audio/mpeg", (config.WEB / f"audio/{name}.mp3").read_bytes()
                    katakana = "".join(chr(ord(c) + 96) for c in kana)
                    for text in (kana, katakana, f" {kana}？", f"「{katakana}…」"):
                        self.assertEqual(speech.speak_audio(text), recording, text)
                for text in ("いえ", "あっ", "えー", "か、き", "むらわ …！？"):
                    self.assertEqual(speech.speak_audio(text), ("audio/wav", f"{voice}: {text}".encode()))

    def test_without_the_voice_there_are_still_the_recordings(self):
        with mock.patch.object(speech, "_ort_lib_path", lambda: Path("nowhere")):
            self.assertEqual(speech.speak_audio("あ")[0], "audio/mpeg")
            self.assertEqual(speech.speak_audio("いえ"), (None, None))

    def test_every_letter_of_the_kana_page_has_a_recording(self):
        page = (config.WEB / "kana-page.js").read_text("utf-8")
        letters = set(re.findall(r"[ぁ-ん]", page[page.index("const GROUPS"):page.index("for (const group of GROUPS)")])) - set("ゃゅょ")
        letters |= {c + small for c in "きしちにひみりぎじびぴ" for small in "ゃゅょ"}
        self.assertEqual(len(letters), 104)
        self.assertLessEqual(letters, set(speech.KANA_CLIP))

    def test_the_recordings(self):
        files = {f.stem: f.read_bytes() for f in (config.WEB / "audio").glob("*.mp3")}
        self.assertEqual(set(files), set(speech.KANA_CLIP.values()))
        self.assertEqual(len(set(files.values())), 104, "two kana with one recording")
        for name, data in files.items():
            self.assertRegex(data[:400], rb"Fukujinzuke.*CC BY 4\.0", name)
            self.assertTrue(2000 < len(data) < 8000, f"{name}: {len(data)}")
        credit = (config.WEB / "audio/CREDITS.txt").read_text("utf-8")
        for part in ("Fukujinzuke", "https://commons.wikimedia.org/wiki/", "https://creativecommons.org/licenses/by/4.0/", "Changes"):
            self.assertIn(part, credit)


class Licence(unittest.TestCase):
    """The licence goes along with every package, and Study says where the source is."""

    def test_every_package_has_the_terms(self):
        root = Path(config.__file__).parents[1]
        text = (root / "LICENSE").read_text("utf-8")
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0",
                         "not the text of https://www.gnu.org/licenses/agpl-3.0.txt")
        for file in ("packaging/bundle.py", "overlay/pack.sh", "deploy/Dockerfile", ".github/workflows/release.yml"):
            for name in ("LICENSE", "ADDITIONAL-TERMS.md", "TRADEMARKS.md"):
                self.assertIn(name, (root / file).read_text("utf-8"), file)
                self.assertTrue((root / name).is_file(), name)
        self.assertIn('[msg("Source code"), "https://github.com/', (config.WEB / "settings.js").read_text("utf-8"))


class Homebrew(unittest.TestCase):
    def test_both_names_install_the_same(self):
        new, old = ((ROOT / f"Casks/{name}.rb").read_text("utf-8").split(f'cask "{name}" do')[1] for name in ("ukiwa", "yomibento"))
        self.assertEqual(new, old)

    def test_it_updates_the_name_it_was_installed_by(self):
        for name in ("ukiwa", "yomibento"):
            with mock.patch.object(update, "HOME", Path(f"/opt/homebrew/Caskroom/{name}/0.3.0/yomibento")), mock.patch.object(sys, "platform", "darwin"):
                self.assertEqual(update.Updates._command(mock.Mock())[1][-1], name)


class Site(unittest.TestCase):
    """The download page, site/, which site/build.py writes from site/src/."""

    def test_its_pictures_are_there(self):
        for picture in re.findall(r"url\((img/.*?)\)", (ROOT / "site/site.css").read_text("utf-8")):
            self.assertTrue((ROOT / "site" / picture).is_file(), picture)

    def test_the_page_is_the_one_in_src(self):
        sys.path.insert(0, str(ROOT / "site"))
        self.addCleanup(sys.path.remove, str(ROOT / "site"))
        import build
        files = build.build()
        for name, text in files.items():
            self.assertEqual((ROOT / "site" / name).read_text("utf-8"), text, f"run site/build.py: {name}")
        cut = (ROOT / "site/src/letters.txt").read_text("utf-8")
        self.assertEqual(set(build.letters(files)) - set(cut), set(), "run site/build.py --fonts")

    def test_everything_it_shows_is_there_and_ours(self):
        for name, language in (("index.html", "en"), ("pt.html", "pt")):
            page = (ROOT / "site" / name).read_text("utf-8")
            for link in re.findall(r'<(?:img|link|script)[^>]*?(?:src|href)="(.*?)"', page):
                # Its own address is for search engines; the rest is asked for from wherever the page is.
                link = link.removeprefix("https://ukiwa.app/") or "index.html"
                self.assertTrue((ROOT / "site" / link).is_file(), link)
            for sound in re.findall(r'data-say="(.*?)"', page):
                self.assertTrue((ROOT / "site/voice" / f"{sound}.mp3").is_file(), sound)
            # What Discord and others show of a shared link: a whole address, with the picture of the same language.
            picture = re.search(r'"og:image" content="https://ukiwa.app/(.*?)"', page)[1]
            self.assertTrue((ROOT / "site" / picture).is_file() and language in picture, picture)
            for shot, mode in re.findall(r'data-shot="([\w-]+)"( data-mode)?', page):
                for look in config.THEMES:
                    for light in ({"milk": ("light",), "plain": ("dark",)}.get(look, ("light", "dark")) if mode else ("",)):
                        file = "-".join(filter(None, (shot, look, light, language))) + ".webp"
                        self.assertTrue((ROOT / "site/img" / file).is_file(), file)


class Themes(unittest.TestCase):
    """The colour table in web/app.css."""

    def test_every_theme_is_readable(self):
        css = (Path(config.__file__).parent / "web" / "app.css").read_text()
        blocks = dict(re.findall(r"\[data-look=(\w+)\]\{(.*?)\}", css, re.S))
        self.assertEqual(tuple(blocks), config.THEMES)
        settings = (Path(config.__file__).parent / "web" / "looks.js").read_text()
        offered = settings.split("const THEMES")[1].split("];")[0]
        self.assertEqual(tuple(re.findall(r'\["(\w+)",', offered)), config.THEMES)
        for theme, block in blocks.items():
            for light in (0, 1):  # by day, by night
                c = {}
                for name, value in (d.strip().split(":", 1) for d in block.split(";")):
                    found = re.findall(r"#[0-9a-f]{6}", value)
                    if found:
                        c[name[2:]] = found[min(light, len(found) - 1)]
                pairs = [(text, back) for text in ("ink", "soft", "accent", "shu") for back in ("bg", "surface", "wash")]
                pairs += [("ink", "t-" + tint) for tint in ("primary", "pink", "mint", "sky", "lilac", "orange")]
                pairs += [("night", candy) for candy in ("pink", "mint", "sky", "lilac", "orange")]
                pairs += [(text, back) for text in ("nav-ink", "nav-soft", "nav-bad") for back in ("nav",)]
                pairs += [("nav-ink", "nav-hover"), ("on-primary", "primary"), ("on-accent", "accent")]
                for text, back in pairs:
                    self.assertGreaterEqual(contrast(c[text], c[back]), 4.5, f"{theme} {light}: {text} on {back}")


def contrast(a, b):
    def luminance(colour):
        parts = (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
        return sum(w * (p / 12.92 if p <= .04045 else ((p + .055) / 1.055) ** 2.4) for w, p in zip((.2126, .7152, .0722), parts))
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


if __name__ == "__main__":
    unittest.main()
