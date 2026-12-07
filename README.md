<p align="center"><img src="assets/logo.png" width="220" alt="Jane logo"></p>

# Jane AI

A local-first AI assistant with a terminal UI and an animated GUI avatar. Chat runs on your own
machine through [Ollama](https://ollama.com); no API key, no cloud. An OpenAI-compatible
backend is still available as an option.

## Quick start

```bash
# 1. Install Ollama (https://ollama.com), then:
python3 jane.py --pull nemotron      # NVIDIA Nemotron 3.5 Bolt E4B (default)
python3 jane.py                      # GUI with avatar (falls back to terminal)
python3 jane.py --terminal           # terminal UI with banner
```

Linux extras for the GUI and voice: `sudo apt install python3-tk espeak-ng portaudio19-dev`,
then `pip install -r requirements.txt` (all optional).

## Models

Edit `~/.config/jane/config.json` to add your own tags. Switch live with `/model <key>` or the GUI dropdown.

| key | Ollama tag | notes |
|---|---|---|
| `nemotron` (default) | `nemotron-3.5-bolt:e4b` | NVIDIA, Gemma 4 based, tools + thinking + vision |
| `nemotron-lite` | `nemotron-3-nano:4b` | NVIDIA, smallest, about 2.8 GB |
| `dolphin3` | `huihui_ai/dolphin3-abliterated:8b` | uncensored, about 5 GB |
| `dolphin-llama3` | `dolphin-llama3:8b` | uncensored fine-tune |
| `hermes3` | `hermes3:8b` | neutral, steered by the system prompt |
| `dolphin-phi` | `dolphin-phi` | lightest uncensored option |

The system prompt lives in the config (`system_prompt`). Edit it to change Jane's behaviour.

## Commands

`time`, `date`, `open <site>`, `search <topic>`, `youtube <topic>`, `exit`, plus
`/models /model /pull /think /clear /status /help /quit`. Anything else goes to the model.
In the GUI, click the avatar's face to talk. Its eyes follow your pointer.

## Develop

```bash
python3 -m unittest discover -s tests -v    # no Ollama needed (uses a fake server)
```

## Changes from v2.1

Fixed: wrong filenames in help text; an empty `AI Assistant Jane.py`; substring matching that made
"update", "birthday" or "research" trigger date/search commands; `.replace()` corrupting search terms;
unencoded search URLs; lowercasing of voice input before it reached the model; an unpaired history
entry left behind after a failed request; unbounded concurrent TTS threads; API key stored with
default permissions; vendored wheels/tarballs (including an unrelated `pycopy-webbrowser`) in the repo.
