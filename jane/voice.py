"""Speech output (one worker thread owns the TTS engine) and speech input."""

from __future__ import annotations

import logging
import queue
import shutil
import subprocess
import threading
from typing import Callable, Optional

log = logging.getLogger("jane.voice")


class Speaker:
    """Serialises speech. pyttsx3 is not thread-safe, so the engine lives in one thread."""

    def __init__(self, cfg: dict, on_state: Optional[Callable[[bool], None]] = None):
        self.cfg = cfg
        self.on_state = on_state or (lambda speaking: None)
        self.enabled = bool(cfg.get("speak", True))
        self._q: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True, name="jane-tts")
        self._thread.start()

    def say(self, text: str) -> None:
        text = text.strip()
        if self.enabled and text:
            self._q.put(text)

    def stop(self) -> None:
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def close(self) -> None:
        self.stop()
        self._q.put(None)

    def _run(self) -> None:
        engine = self._init_engine()
        espeak = shutil.which("espeak-ng") or shutil.which("espeak")
        while True:
            text = self._q.get()
            if text is None:
                return
            self.on_state(True)
            try:
                if engine:
                    engine.say(text)
                    engine.runAndWait()
                elif espeak:
                    subprocess.run([espeak, text], check=False, timeout=120)
            except Exception as exc:  # TTS must never kill the app
                log.error("Speech error: %s", exc)
            if self._q.empty():
                self.on_state(False)

    def _init_engine(self):
        try:
            import pyttsx3
            engine = pyttsx3.init()
            voices = engine.getProperty("voices") or []
            if voices:
                idx = min(max(int(self.cfg.get("voice_index", 0)), 0), len(voices) - 1)
                engine.setProperty("voice", voices[idx].id)
            engine.setProperty("rate", self.cfg.get("voice_rate", 175))
            engine.setProperty("volume", self.cfg.get("voice_volume", 0.9))
            return engine
        except Exception as exc:
            log.warning("pyttsx3 unavailable (%s); trying espeak-ng, else silent.", exc)
            return None


def listen_once(timeout: int = 5, phrase_limit: int = 10) -> tuple[Optional[str], str]:
    """Record one phrase. Returns (text, status). Text keeps its original casing.

    NOTE: recognize_google uploads audio to Google. Jane's chat stays local,
    but speech-to-text here does not.
    """
    try:
        import speech_recognition as sr
    except ImportError:
        return None, "Voice input needs: pip install SpeechRecognition PyAudio"
    rec = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            rec.adjust_for_ambient_noise(source, duration=0.5)
            audio = rec.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
        return rec.recognize_google(audio), "ok"
    except sr.WaitTimeoutError:
        return None, "I didn't hear anything."
    except sr.UnknownValueError:
        return None, "I couldn't understand that."
    except sr.RequestError as exc:
        return None, "Speech service unavailable: %s" % exc
    except (OSError, AttributeError) as exc:  # no microphone / PyAudio missing
        return None, "No usable microphone: %s" % exc
