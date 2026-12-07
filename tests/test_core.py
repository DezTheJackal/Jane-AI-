"""Run: python -m unittest discover -s tests -v   (no network, no Ollama needed)."""

import json
import os
import stat
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

os.environ["JANE_CONFIG_DIR"] = tempfile.mkdtemp()

from jane import config                       # noqa: E402
from jane.assistant import Assistant          # noqa: E402


class FakeOllama(BaseHTTPRequestHandler):
    """Minimal Ollama: model 'good' streams, 'nothink' rejects think=true, others 404."""
    seen: list = []

    def log_message(self, *a):
        pass

    def _send(self, code, lines):
        self.send_response(code)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for obj in lines:
            self.wfile.write((json.dumps(obj) + "\n").encode())

    def do_GET(self):
        if self.path == "/api/version":
            self._send(200, [{"version": "0.40.10"}])
        elif self.path == "/api/tags":
            self._send(200, [{"models": [{"name": "good:latest"}]}])

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.seen.append(body)
        if self.path == "/api/pull":
            return self._send(200, [{"status": "pulling x", "total": 100, "completed": 50},
                                    {"status": "success"}])
        if body["model"] == "missing":
            return self._send(404, [{"error": "model 'missing' not found"}])
        if body["model"] == "nothink" and body.get("think"):
            return self._send(400, [{"error": "\"nothink\" does not support thinking"}])
        self._send(200, [{"message": {"content": "Hel"}, "done": False},
                         {"message": {"content": "lo."}, "done": False},
                         {"message": {"content": ""}, "done": True}])


def make_assistant(port, tag="good"):
    cfg = config.load()
    cfg["ollama_host"] = "http://127.0.0.1:%d" % port
    cfg["models"]["t"] = {"tag": tag, "note": "test"}
    cfg["model"] = "t"
    return Assistant(cfg)


class LocalCommands(unittest.TestCase):
    def setUp(self):
        self.a = Assistant(config.load())

    def local(self, text):
        return self.a._local(text)

    def test_no_false_positives(self):
        for text in ("what is the update status", "my birthday is tomorrow",
                     "research quantum computing", "what are the side effects of sometimes",
                     "maybe", "can you find my keys", "explain how the exit code works"):
            self.assertIsNone(self.local(text), text)

    def test_time_date_exit(self):
        self.assertTrue(self.local("what time is it?").startswith("The time is"))
        self.assertTrue(self.local("what's the date").startswith("Today is"))
        self.assertEqual(self.local("bye"), "Goodbye!")
        self.assertTrue(self.a.wants_exit)

    def test_search_is_encoded_and_not_mangled(self):
        with mock.patch("webbrowser.open", return_value=True) as op:
            self.local("search for research & development")
        self.assertEqual(op.call_args[0][0], "https://www.google.com/search?q=research+%26+development")
        with mock.patch("webbrowser.open", return_value=True) as op:
            self.local("open youtube lofi beats")
        self.assertIn("search_query=lofi+beats", op.call_args[0][0])

    def test_browser_failure_returns_link(self):
        with mock.patch("webbrowser.open", return_value=False):
            self.assertIn("https://github.com", self.local("open github"))


class Chat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_streaming_and_history(self):
        a = make_assistant(self.port)
        out = "".join(a.handle("hi there").chunks)
        self.assertEqual(out, "Hello.")
        self.assertEqual([m["role"] for m in a.history], ["user", "assistant"])
        sent = FakeOllama.seen[-1]
        self.assertEqual(sent["messages"][0]["role"], "system")
        self.assertIs(sent["think"], False)

    def test_error_rolls_back_history(self):
        a = make_assistant(self.port, "missing")
        out = "".join(a.handle("hi").chunks)
        self.assertIn("/pull", out)
        self.assertEqual(a.history, [])

    def test_think_unsupported_falls_back(self):
        a = make_assistant(self.port, "nothink")
        a.cfg["think"] = True
        self.assertEqual("".join(a.handle("hi").chunks), "Hello.")

    def test_history_is_trimmed(self):
        a = make_assistant(self.port)
        a.cfg["max_history"] = 4
        for i in range(6):
            "".join(a.handle("msg %d" % i).chunks)
        self.assertEqual(len(FakeOllama.seen[-1]["messages"]), 1 + 4)

    def test_models_and_pull(self):
        a = make_assistant(self.port)
        self.assertIn("installed", "".join(a.handle("/models").chunks))
        self.assertIn("Done.", "".join(a.handle("/pull t").chunks))
        self.assertIn("Unknown model", "".join(a.handle("/model nope").chunks))

    def test_backend_down(self):
        a = make_assistant(1)  # nothing listens on port 1
        out = "".join(a.handle("hello").chunks)
        self.assertIn("Cannot reach", out)
        self.assertEqual(a.history, [])


class Config(unittest.TestCase):
    def test_save_is_private_and_roundtrips(self):
        cfg = config.load()
        cfg["assistant_name"] = "Zed"
        self.assertTrue(config.save(cfg))
        mode = stat.S_IMODE(os.stat(config.CONFIG_FILE).st_mode)
        self.assertEqual(mode, 0o600)
        self.assertEqual(config.load()["assistant_name"], "Zed")
        os.remove(config.CONFIG_FILE)

    def test_legacy_v2_config_migrates(self):
        legacy = Path(tempfile.mkdtemp()) / "old.json"
        legacy.write_text(json.dumps({"openai_api_key": "k", "model": "gpt-3.5-turbo",
                                      "assistant_name": "Old"}))
        with mock.patch.object(config, "LEGACY_FILE", legacy):
            cfg = config.load()
        self.assertEqual(cfg["assistant_name"], "Old")
        self.assertEqual(cfg["backend"], "openai")
        self.assertIn(cfg["model"], cfg["models"])   # v2 OpenAI model name must not leak in


if __name__ == "__main__":
    unittest.main()
