"""Terminal banner, colour helpers and the little CLI avatar."""

from __future__ import annotations

import itertools
import os
import sys
import threading
import time

LOGO = [
    "     ██╗ █████╗ ███╗   ██╗███████╗",
    "     ██║██╔══██╗████╗  ██║██╔════╝",
    "     ██║███████║██╔██╗ ██║█████╗  ",
    "██   ██║██╔══██║██║╚██╗██║██╔══╝  ",
    "╚█████╔╝██║  ██║██║ ╚████║███████╗",
    " ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═══╝╚══════╝",
]

# state -> (face, RGB colour)
FACES = {
    "idle":      ("(◉‿◉)", (0, 229, 255)),
    "blink":     ("(–‿–)", (0, 229, 255)),
    "listening": ("(◉o◉)", (80, 255, 140)),
    "thinking":  ("(◔_◔)", (255, 190, 60)),
    "speaking":  ("(◉▽◉)", (255, 60, 200)),
    "error":     ("(×_×)", (255, 80, 80)),
}

CYAN, MAGENTA = (0, 229, 255), (255, 60, 200)
USE_COLOUR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, rgb: tuple, bold: bool = False) -> str:
    if not USE_COLOUR:
        return text
    return "\033[%s38;2;%d;%d;%dm%s\033[0m" % ("1;" if bold else "", *rgb, text)


def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def face(state: str = "idle") -> str:
    glyph, rgb = FACES[state]
    return paint(glyph, rgb, bold=True)


def print_banner(name: str, version: str, model: str, backend: str) -> None:
    width = max(len(line) for line in LOGO)
    for line in LOGO:
        out = "".join(
            paint(ch, _lerp(CYAN, MAGENTA, i / max(width - 1, 1)), True) if ch != " " else " "
            for i, ch in enumerate(line))
        print("  " + out)
    print()
    print("  %s  %s" % (face("idle"), paint("%s v%s  ·  local AI assistant" % (name, version), CYAN)))
    print("  " + paint("backend: %s  ·  model: %s" % (backend, model), (150, 150, 170)))
    print("  " + paint("type /help for commands, 'listen' for voice, 'exit' to quit", (150, 150, 170)))
    print()


class Thinking:
    """Context manager: animated face + elapsed time while waiting for the model."""

    def __init__(self, label: str = "thinking"):
        self.label, self._stop = label, threading.Event()
        self._t = threading.Thread(target=self._spin, daemon=True)

    def _spin(self) -> None:
        start = time.time()
        frames = itertools.cycle(["(◔_◔)", "(◑_◑)", "(◕_◕)", "(◐_◐)"])
        while not self._stop.wait(0.15):
            frame = next(frames)
            sys.stdout.write("\r  %s %s %.0fs " % (paint(frame, FACES["thinking"][1], True), self.label, time.time() - start))
            sys.stdout.flush()

    def __enter__(self):
        if sys.stdout.isatty():
            self._t.start()
        return self

    def stop(self) -> None:
        if self._t.is_alive():
            self._stop.set()
            self._t.join()
            sys.stdout.write("\r" + " " * 40 + "\r")
            sys.stdout.flush()

    def __exit__(self, *exc):
        self.stop()
