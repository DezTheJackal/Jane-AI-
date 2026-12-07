"""Entry point: python -m jane  (or ./jane.py)

Usage examples:
  python -m jane                      # GUI with avatar (falls back to terminal)
  python -m jane --terminal           # terminal UI
  python -m jane --model dolphin3     # pick a model from the registry
  python -m jane --list-models        # show models and what's installed
  python -m jane --pull nemotron      # download a model through Ollama
  python -m jane --config             # interactive settings

Requirements: Python 3.9+, Ollama (https://ollama.com) for local models.
Optional: pip install pyttsx3 SpeechRecognition PyAudio
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys

from . import __version__, config
from .assistant import Assistant


def configure(cfg: dict) -> None:
    print("Jane settings (Enter keeps the current value)")
    name = input("Assistant name [%s]: " % cfg["assistant_name"]).strip()
    if name:
        cfg["assistant_name"] = name
    print("Models: " + ", ".join(cfg["models"]))
    key = input("Default model [%s]: " % cfg["model"]).strip()
    if key in cfg["models"]:
        cfg["model"] = key
    backend = input("Backend ollama/openai [%s]: " % cfg["backend"]).strip().lower()
    if backend in ("ollama", "openai"):
        cfg["backend"] = backend
    if cfg["backend"] == "openai":
        cfg["openai_base_url"] = input("Base URL [%s]: " % cfg["openai_base_url"]).strip() or cfg["openai_base_url"]
        cfg["openai_model"] = input("Model [%s]: " % cfg["openai_model"]).strip() or cfg["openai_model"]
        secret = getpass.getpass("API key (hidden, Enter to keep; env OPENAI_API_KEY also works): ").strip()
        if secret:
            cfg["openai_api_key"] = secret
    print("Saved to %s" % config.CONFIG_FILE if config.save(cfg) else "Could not save settings.")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jane", description="Jane - local AI assistant")
    ui = p.add_mutually_exclusive_group()
    ui.add_argument("-t", "--terminal", action="store_true", help="terminal UI")
    ui.add_argument("-g", "--gui", action="store_true", help="GUI with avatar (default)")
    p.add_argument("-m", "--model", help="model key from the registry (see --list-models)")
    p.add_argument("--list-models", action="store_true", help="list models and exit")
    p.add_argument("--pull", metavar="KEY", help="download a model via Ollama and exit")
    p.add_argument("-c", "--config", action="store_true", help="interactive settings")
    p.add_argument("--no-voice", action="store_true", help="disable speech output")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    p.add_argument("--version", action="version", version="jane " + __version__)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = config.load()
    if args.config:
        configure(cfg)
        return 0
    if args.model:
        if args.model not in cfg["models"]:
            print("Unknown model '%s'. Options: %s" % (args.model, ", ".join(cfg["models"])), file=sys.stderr)
            return 2
        cfg["model"] = args.model
    assistant = Assistant(cfg)

    if args.list_models or args.pull:
        reply = assistant.handle("/pull " + args.pull) if args.pull else assistant.handle("/models")
        for chunk in reply.chunks:
            print(chunk, end="", flush=True)
        print()
        return 0

    voice = not args.no_voice
    if not args.terminal and (os.environ.get("DISPLAY") or sys.platform in ("win32", "darwin")):
        try:
            from . import gui
            return gui.run(assistant, voice)
        except Exception as exc:  # no tkinter / no display
            logging.getLogger("jane").warning("GUI unavailable (%s); using terminal.", exc)
    from . import cli
    return cli.run(assistant, voice)


if __name__ == "__main__":
    sys.exit(main())
