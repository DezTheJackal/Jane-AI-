"""Configuration: load/save, defaults, and the local model registry."""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path

log = logging.getLogger("jane.config")

CONFIG_DIR = Path(os.environ.get("JANE_CONFIG_DIR", Path.home() / ".config" / "jane"))
CONFIG_FILE = CONFIG_DIR / "config.json"
LEGACY_FILE = Path.home() / ".ai_assistant_config.json"  # v2.x location

SYSTEM_PROMPT = (
    "You are Jane, a sharp, friendly assistant running locally on the user's own "
    "machine. Answer directly and concisely. Be honest about what you don't know. "
    "Treat the user as a capable adult and engage with the actual question."
)

# key -> Ollama tag. Edit freely in config.json. `note` is shown by /models.
DEFAULT_MODELS = {
    "nemotron": {
        "tag": "nemotron-3.5-bolt:e4b",
        "note": "NVIDIA Nemotron 3.5 Bolt E4B (Gemma 4 based, tools+thinking+vision). Default.",
    },
    "nemotron-lite": {
        "tag": "nemotron-3-nano:4b",
        "note": "NVIDIA Nemotron 3 Nano 4B. Smallest NVIDIA option (~2.8 GB).",
    },
    "dolphin3": {
        "tag": "huihui_ai/dolphin3-abliterated:8b",
        "note": "Dolphin 3 8B, uncensored + abliterated (~5 GB).",
    },
    "dolphin-llama3": {
        "tag": "dolphin-llama3:8b",
        "note": "Dolphin on Llama 3 8B, uncensored fine-tune.",
    },
    "hermes3": {
        "tag": "hermes3:8b",
        "note": "Hermes 3 8B. Neutral; behaviour is driven by the system prompt.",
    },
    "dolphin-phi": {
        "tag": "dolphin-phi",
        "note": "Dolphin Phi 2.7B. Lightest uncensored option.",
    },
}

DEFAULTS = {
    "assistant_name": "Jane",
    "backend": "ollama",                    # "ollama" | "openai" (any OpenAI-compatible server)
    "ollama_host": "http://localhost:11434",
    "model": "nemotron",                    # key into `models`
    "models": DEFAULT_MODELS,
    "openai_base_url": "https://api.openai.com/v1",
    "openai_model": "gpt-4o-mini",
    "openai_api_key": "",                   # prefer the OPENAI_API_KEY env var
    "system_prompt": SYSTEM_PROMPT,
    "temperature": 0.7,
    "num_ctx": 4096,
    "think": False,                         # reasoning mode for thinking-capable models
    "max_history": 20,                      # messages kept as context
    "request_timeout": 300,                 # seconds; CPU-only first token can be slow
    "speak": True,
    "voice_rate": 175,
    "voice_volume": 0.9,
    "voice_index": 0,
}


def load() -> dict:
    """Return defaults overlaid with the user's config (migrating the v2 file once)."""
    cfg = copy.deepcopy(DEFAULTS)
    src = CONFIG_FILE if CONFIG_FILE.exists() else LEGACY_FILE
    if src.exists():
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.error("Could not read %s: %s", src, exc)
            data = {}
        if src is LEGACY_FILE:  # v2 keys -> v3 keys
            data.pop("model", None)  # v2 'model' was an OpenAI model name
            if data.get("openai_api_key"):
                data["backend"] = "openai"
        models = data.pop("models", None)
        cfg.update(data)
        if isinstance(models, dict):
            cfg["models"].update(models)
    return cfg


def save(cfg: dict) -> bool:
    """Write config with owner-only permissions (it may hold an API key)."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(CONFIG_FILE)
        return True
    except OSError as exc:
        log.error("Could not save config: %s", exc)
        return False


def api_key(cfg: dict) -> str:
    return os.environ.get("OPENAI_API_KEY") or cfg.get("openai_api_key", "")
