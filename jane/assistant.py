"""Core logic shared by the CLI and GUI: local commands, slash commands, chat."""

from __future__ import annotations

import datetime as dt
import re
import webbrowser
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import quote_plus

from . import config
from .llm import LLMError, OllamaBackend, make_backend

SITES = {
    "google": "https://www.google.com", "youtube": "https://www.youtube.com",
    "github": "https://github.com", "linkedin": "https://www.linkedin.com",
    "twitter": "https://twitter.com", "facebook": "https://www.facebook.com",
    "reddit": "https://www.reddit.com", "gmail": "https://mail.google.com",
}
SEARCH_URL = {"google": "https://www.google.com/search?q=%s",
              "youtube": "https://www.youtube.com/results?search_query=%s"}

# Anchored patterns: they must not fire on "update", "birthday", "research", ...
RE_EXIT = re.compile(r"^(?:exit|quit|bye|goodbye|good bye)[.!]?$", re.I)
RE_HELP = re.compile(r"^(?:help|what can you do\??)$", re.I)
RE_TIME = re.compile(r"^(?:what(?:'s| is)? (?:the )?(?:current )?time(?: is it)?|what time is it|time)\??$", re.I)
RE_DATE = re.compile(r"^(?:what(?:'s| is)? (?:the |today'?s )?(?:date|day)(?: today)?|what day is it|date|today)\??$", re.I)
RE_OPEN = re.compile(r"^(?:open|go to)\s+(%s)(?:\s+(?:and\s+)?(?:search\s+)?(?:for\s+)?(.+))?$" % "|".join(SITES), re.I)
RE_SEARCH = re.compile(r"^(?:search|look up|google)\s+(?:(youtube|google)\s+)?(?:for\s+)?(.+)$", re.I)
RE_YT = re.compile(r"^youtube\s+(.+)$", re.I)

HELP = """Local commands: time, date, open <site>, search <topic>, youtube <topic>, exit
Anything else goes to the AI model.
Slash commands:
  /models            list models and what is installed
  /model <key>       switch model (e.g. /model dolphin3)
  /pull [key]        download the current (or given) model with Ollama
  /think on|off      reasoning mode for models that support it
  /clear             forget the conversation
  /status            backend, model, history size
  /quit              exit"""


@dataclass
class Reply:
    chunks: Iterator[str]
    speak: bool = True          # False for slash-command output (not read aloud)


def _one(text: str, speak: bool = True) -> Reply:
    return Reply(iter([text]), speak)


class Assistant:
    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or config.load()
        self.backend = make_backend(self.cfg, config.api_key(self.cfg))
        self.history: list[dict] = []
        self.wants_exit = False

    # ---- identity -------------------------------------------------------
    @property
    def name(self) -> str:
        return self.cfg["assistant_name"]

    @property
    def model_tag(self) -> str:
        if self.cfg["backend"] == "openai":
            return self.cfg["openai_model"]
        return self.cfg["models"][self.cfg["model"]]["tag"]

    def greeting(self) -> str:
        hour = dt.datetime.now().hour
        part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        return "Good %s! I'm %s. How can I help?" % (part, self.name)

    # ---- entry point ----------------------------------------------------
    def handle(self, text: str) -> Reply | None:
        text = text.strip()
        if not text:
            return None
        if text.startswith("/"):
            return self._slash(text)
        local = self._local(text)
        if local is not None:
            return _one(local)
        return Reply(self._chat(text))

    # ---- local commands (no model needed) -------------------------------
    def _local(self, text: str) -> str | None:
        if RE_EXIT.match(text):
            self.wants_exit = True
            return "Goodbye!"
        if RE_HELP.match(text):
            return HELP
        if RE_TIME.match(text):
            return "The time is " + dt.datetime.now().strftime("%I:%M %p").lstrip("0")
        if RE_DATE.match(text):
            return "Today is " + dt.datetime.now().strftime("%A, %B %d, %Y")
        m = RE_OPEN.match(text)
        if m:
            site, term = m.group(1).lower(), m.group(2)
            if term and site in SEARCH_URL:
                return self._browse(SEARCH_URL[site] % quote_plus(term), "Searching %s for %s" % (site.title(), term))
            return self._browse(SITES[site], "Opening " + site.title())
        m = RE_YT.match(text)
        if m:
            return self._browse(SEARCH_URL["youtube"] % quote_plus(m.group(1)), "Searching YouTube for " + m.group(1))
        m = RE_SEARCH.match(text)
        if m:
            engine = (m.group(1) or "google").lower()
            return self._browse(SEARCH_URL[engine] % quote_plus(m.group(2)), "Searching %s for %s" % (engine.title(), m.group(2)))
        return None

    @staticmethod
    def _browse(url: str, message: str) -> str:
        try:
            ok = webbrowser.open(url)
        except webbrowser.Error:
            ok = False
        return message if ok else "I couldn't open a browser. The link is: " + url

    # ---- slash commands -------------------------------------------------
    def _slash(self, text: str) -> Reply:
        cmd, _, arg = text[1:].partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd in ("quit", "exit"):
            self.wants_exit = True
            return _one("Goodbye!", False)
        if cmd == "help":
            return _one(HELP, False)
        if cmd == "clear":
            self.history.clear()
            return _one("Conversation cleared.", False)
        if cmd == "status":
            return _one("backend=%s model=%s history=%d msgs think=%s" % (
                self.cfg["backend"], self.model_tag, len(self.history), self.cfg["think"]), False)
        if cmd == "think":
            if arg not in ("on", "off"):
                return _one("Usage: /think on|off", False)
            self.cfg["think"] = arg == "on"
            return _one("Reasoning mode " + arg, False)
        if cmd == "models":
            return _one(self._models_table(), False)
        if cmd == "model":
            return _one(self.set_model(arg), False)
        if cmd == "pull":
            return Reply(self._pull(arg or self.cfg["model"]), False)
        return _one("Unknown command. Try /help", False)

    def set_model(self, key: str) -> str:
        if self.cfg["backend"] != "ollama":
            return "Model switching applies to the Ollama backend."
        if key not in self.cfg["models"]:
            return "Unknown model '%s'. Options: %s" % (key, ", ".join(self.cfg["models"]))
        self.cfg["model"] = key
        config.save(self.cfg)
        return "Model set to %s (%s)." % (key, self.model_tag)

    def _models_table(self) -> str:
        if not isinstance(self.backend, OllamaBackend):
            return "Using %s at %s" % (self.model_tag, self.cfg["openai_base_url"])
        try:
            installed = set(self.backend.list_models())
        except LLMError as exc:
            return "Ollama unavailable: %s\nInstall it from https://ollama.com" % exc
        rows = []
        for key, m in self.cfg["models"].items():
            have = m["tag"] in installed or m["tag"] + ":latest" in installed
            mark = "*" if key == self.cfg["model"] else " "
            rows.append("%s %-14s %-9s %s\n    %s" % (mark, key, "installed" if have else "missing", m["tag"], m["note"]))
        return "\n".join(rows)

    def _pull(self, key: str) -> Iterator[str]:
        if not isinstance(self.backend, OllamaBackend):
            yield "Pulling only applies to the Ollama backend.\n"
            return
        tag = self.cfg["models"].get(key, {}).get("tag", key)
        yield "Pulling %s ...\n" % tag
        last = ""
        try:
            for line in self.backend.pull(tag):
                if line != last and (line.split(" ")[0] != "pulling" or line.endswith("00%") or "%" not in line):
                    yield line + "\n"
                last = line
        except LLMError as exc:
            yield "Pull failed: %s\n" % exc
            return
        yield "Done.\n"

    # ---- chat -----------------------------------------------------------
    def _chat(self, text: str) -> Iterator[str]:
        self.history.append({"role": "user", "content": text})
        context = self.history[-self.cfg["max_history"]:]
        messages = [{"role": "system", "content": self.cfg["system_prompt"]}] + context
        parts: list[str] = []
        try:
            for chunk in self.backend.chat(
                    self.model_tag, messages, temperature=self.cfg["temperature"],
                    num_ctx=self.cfg["num_ctx"], think=self.cfg["think"]):
                parts.append(chunk)
                yield chunk
        except LLMError as exc:
            self.history.pop()          # keep user/assistant turns paired
            yield "Sorry, I couldn't get an answer: %s" % exc
            return
        answer = "".join(parts).strip()
        if answer:
            self.history.append({"role": "assistant", "content": answer})
        else:
            self.history.pop()
            yield "(The model returned an empty reply.)"
