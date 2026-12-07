"""Tkinter GUI with an animated, interactive avatar (drawn on a Canvas, no image files).

Avatar behaviour
  - eyes follow the mouse pointer, blink at random intervals
  - state colours/animation: idle, listening, thinking, speaking, error
  - hover the face to see the hint, click it to talk (voice input)
"""

from __future__ import annotations

import math
import queue
import random
import re
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext

from . import __version__
from .assistant import Assistant
from .voice import Speaker, listen_once

BG, PANEL, FG, DIM = "#0b0d17", "#12152a", "#d8dcf5", "#7d84a8"
COLOURS = {"idle": "#00e5ff", "listening": "#50ff8c", "thinking": "#ffbe3c",
           "speaking": "#ff3cc8", "error": "#ff5050"}
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
W, H, CX, CY = 320, 340, 160, 150


def _blend(hex_a: str, hex_b: str, t: float) -> str:
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


class Avatar:
    """Draws one frame per tick() from the current state and mouse position."""

    def __init__(self, canvas: tk.Canvas):
        self.c = canvas
        self.state = "idle"
        self.hover = False
        self.look = [0.0, 0.0]                    # smoothed eye offset, -1..1
        self.blink_at = time.time() + 3
        self.blink_start = 0.0

    def _pointer(self) -> tuple[float, float]:
        try:
            dx = self.c.winfo_pointerx() - (self.c.winfo_rootx() + CX)
            dy = self.c.winfo_pointery() - (self.c.winfo_rooty() + CY)
        except tk.TclError:
            return 0.0, 0.0
        return max(-1, min(1, dx / 260)), max(-1, min(1, dy / 260))

    def _eyelid(self, now: float) -> float:
        """1.0 = fully open, 0.0 = closed."""
        if self.blink_start:
            p = (now - self.blink_start) / 0.18
            if p >= 1:
                self.blink_start = 0.0
                self.blink_at = now + random.uniform(2.5, 6.0)
                return 1.0
            return abs(1 - 2 * p) if p < 1 else 1.0
        if now >= self.blink_at:
            self.blink_start = now
        return 1.0

    def tick(self) -> None:
        c, now = self.c, time.time()
        c.delete("all")
        col, st = COLOURS[self.state], self.state
        tx, ty = self._pointer()
        if st == "thinking":
            tx, ty = -0.6, -0.7 + 0.1 * math.sin(now * 3)
        self.look[0] += (tx - self.look[0]) * 0.18
        self.look[1] += (ty - self.look[1]) * 0.18

        # glow rings (faked with fading outlines) + animated arcs
        pulse = 0.5 + 0.5 * math.sin(now * (9 if st == "speaking" else 2))
        r = 118 + (6 * pulse if st in ("speaking", "idle") else 0)
        for i, (w, k) in enumerate(((14, 0.82), (9, 0.6), (4, 0.0))):
            c.create_oval(CX - r - i, CY - r - i, CX + r + i, CY + r + i,
                          outline=_blend(col, BG, k), width=w)
        if st in ("thinking", "listening"):
            spin = (now * (240 if st == "thinking" else 90)) % 360
            for off in (0, 120, 240):
                c.create_arc(CX - r - 14, CY - r - 14, CX + r + 14, CY + r + 14,
                             start=spin + off, extent=50, style="arc",
                             outline=col, width=4)

        # head
        c.create_oval(CX - 82, CY - 96, CX + 82, CY + 96, fill=PANEL, outline=col, width=4)
        c.create_line(CX - 30, CY - 96, CX - 30, CY - 112, CX - 12, CY - 128, fill=col, width=3)
        c.create_oval(CX - 16, CY - 134, CX - 8, CY - 126, fill=col, outline="")

        # eyes
        openness = self._eyelid(now)
        scale = 1.15 if (self.hover or st == "listening") else 1.0
        if st == "thinking":
            scale *= 0.8
        for sx in (-34, 34):
            ex, ey = CX + sx, CY - 22
            rx, ry = 17 * scale, 22 * scale * max(openness, 0.08)
            c.create_oval(ex - rx - 5, ey - ry - 5, ex + rx + 5, ey + ry + 5,
                          fill=_blend(col, PANEL, 0.75), outline="")
            if st == "error":
                c.create_line(ex - 12, ey - 12, ex + 12, ey + 12, fill=col, width=5)
                c.create_line(ex - 12, ey + 12, ex + 12, ey - 12, fill=col, width=5)
                continue
            c.create_oval(ex - rx, ey - ry, ex + rx, ey + ry, fill=col, outline="")
            if openness > 0.4:
                px, py = ex + self.look[0] * 8, ey + self.look[1] * 9
                c.create_oval(px - 6, py - 6, px + 6, py + 6, fill=BG, outline="")
                c.create_oval(px - 8, py - 10, px - 3, py - 5, fill="#ffffff", outline="")

        # mouth
        my = CY + 52
        if st == "speaking":
            amp = abs(math.sin(now * 13) * 0.6 + math.sin(now * 8.3) * 0.4)
            h = 4 + 16 * amp
            c.create_oval(CX - 22, my - h / 2, CX + 22, my + h / 2, fill=col, outline="")
        elif st == "thinking":
            c.create_line(CX - 14, my + 4, CX + 14, my + 4, fill=col, width=5, capstyle="round")
        elif st == "error":
            c.create_arc(CX - 22, my + 2, CX + 22, my + 30, start=0, extent=180,
                         style="arc", outline=col, width=5)
        else:
            c.create_arc(CX - 24, my - 14, CX + 24, my + 14, start=200, extent=140,
                         style="arc", outline=col, width=5)

        # label
        hint = "click to talk" if self.hover and st == "idle" else st
        c.create_text(CX, H - 22, text=hint.upper(), fill=col, font=("Courier", 11, "bold"))


class JaneGUI:
    def __init__(self, assistant: Assistant, voice: bool = True):
        self.a = assistant
        self.q: queue.Queue = queue.Queue()
        self.busy = self.listening = self.streaming = self.audio = False
        self.flash_error_until = 0.0

        self.root = tk.Tk()
        self.root.title("%s  v%s" % (self.a.name, __version__))
        self.root.geometry("980x620")
        self.root.minsize(820, 520)
        self.root.configure(bg=BG)
        icon = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
        try:
            self._icon = tk.PhotoImage(file=str(icon))
            self.root.iconphoto(True, self._icon)
        except tk.TclError:
            pass

        self.speaker = Speaker(self.a.cfg, lambda on: self.q.put(("audio", on))) if voice else None
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._append("%s: " % self.a.name, "jane")
        self._append(self.a.greeting() + "\n\n", "text")
        if self.speaker:
            self.speaker.say(self.a.greeting())
        self._frame()
        self._pump()

    # ---- layout ---------------------------------------------------------
    def _build(self) -> None:
        left = tk.Frame(self.root, bg=BG)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(16, 8), pady=16)
        self.canvas = tk.Canvas(left, width=W, height=H, bg=BG, highlightthickness=0)
        self.canvas.pack()
        self.avatar = Avatar(self.canvas)
        self.canvas.bind("<Enter>", lambda e: setattr(self.avatar, "hover", True))
        self.canvas.bind("<Leave>", lambda e: setattr(self.avatar, "hover", False))
        self.canvas.bind("<Button-1>", lambda e: self.voice_input())

        if self.a.cfg["backend"] == "ollama":
            self.model_var = tk.StringVar(value=self.a.cfg["model"])
            menu = tk.OptionMenu(left, self.model_var, *self.a.cfg["models"], command=self._model_changed)
            menu.config(bg=PANEL, fg=FG, activebackground=PANEL, activeforeground=FG,
                        highlightthickness=0, relief=tk.FLAT, width=22)
            menu["menu"].config(bg=PANEL, fg=FG)
            menu.pack(pady=(8, 0))
        self.mute_var = tk.BooleanVar(value=bool(self.speaker and self.speaker.enabled))
        if self.speaker:
            tk.Checkbutton(left, text="speak replies", variable=self.mute_var, command=self._toggle_voice,
                           bg=BG, fg=DIM, selectcolor=PANEL, activebackground=BG,
                           activeforeground=FG, highlightthickness=0).pack(pady=6)

        right = tk.Frame(self.root, bg=BG)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 16), pady=16)
        self.chat = scrolledtext.ScrolledText(right, wrap=tk.WORD, bg=PANEL, fg=FG, relief=tk.FLAT,
                                              font=("Courier", 11), padx=12, pady=10,
                                              insertbackground=FG, state=tk.DISABLED)
        self.chat.pack(fill=tk.BOTH, expand=True)
        self.chat.tag_config("you", foreground="#50ff8c", font=("Courier", 11, "bold"))
        self.chat.tag_config("jane", foreground="#00e5ff", font=("Courier", 11, "bold"))
        self.chat.tag_config("sys", foreground="#ffbe3c", font=("Courier", 10, "italic"))
        self.chat.tag_config("text", foreground=FG)

        row = tk.Frame(right, bg=BG)
        row.pack(fill=tk.X, pady=(10, 0))
        self.entry = tk.Entry(row, bg=PANEL, fg=FG, insertbackground=FG, relief=tk.FLAT,
                              font=("Courier", 12))
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.focus_set()
        for label, cmd in (("Send", self.send), ("Mic", self.voice_input), ("Clear", self.clear)):
            tk.Button(row, text=label, command=cmd, bg="#00e5ff", fg=BG, relief=tk.FLAT,
                      font=("Courier", 10, "bold"), padx=12, pady=6, activebackground="#7df3ff",
                      highlightthickness=0).pack(side=tk.LEFT, padx=3)

    # ---- helpers --------------------------------------------------------
    def _append(self, text: str, tag: str) -> None:
        self.chat.config(state=tk.NORMAL)
        self.chat.insert(tk.END, text, tag)
        self.chat.see(tk.END)
        self.chat.config(state=tk.DISABLED)

    def _state(self) -> str:
        if time.time() < self.flash_error_until:
            return "error"
        if self.listening:
            return "listening"
        if self.busy and not self.streaming:
            return "thinking"
        if self.streaming or self.audio:
            return "speaking"
        return "idle"

    def _frame(self) -> None:
        self.avatar.state = self._state()
        self.avatar.tick()
        self.root.after(33, self._frame)

    # ---- actions --------------------------------------------------------
    def send(self, text: str | None = None) -> None:
        text = (text if text is not None else self.entry.get()).strip()
        if not text or self.busy:
            return
        self.entry.delete(0, tk.END)
        self._append("you: ", "you")
        self._append(text + "\n", "text")
        self.busy, self.streaming = True, False
        threading.Thread(target=self._work, args=(text,), daemon=True).start()

    def _work(self, text: str) -> None:
        """Worker thread: never touches Tk, only posts to the queue."""
        try:
            reply = self.a.handle(text)
            if reply is None:
                self.q.put(("end", None))
                return
            buf = ""
            for chunk in reply.chunks:
                self.q.put(("chunk", chunk))
                if reply.speak and self.speaker:
                    buf += chunk
                    *done, buf = SENTENCE_END.split(buf)
                    for sentence in done:
                        self.speaker.say(sentence)
            if reply.speak and self.speaker and buf:
                self.speaker.say(buf)
            self.q.put(("end", None))
        except Exception as exc:  # surface any bug in the chat instead of dying silently
            self.q.put(("error", "%s: %s" % (type(exc).__name__, exc)))

    def voice_input(self) -> None:
        if self.listening or self.busy:
            return
        self.listening = True
        threading.Thread(target=lambda: self.q.put(("heard", listen_once())), daemon=True).start()

    def clear(self) -> None:
        self.a.history.clear()
        self.chat.config(state=tk.NORMAL)
        self.chat.delete("1.0", tk.END)
        self.chat.config(state=tk.DISABLED)
        self._append("Conversation cleared.\n\n", "sys")

    def _model_changed(self, key: str) -> None:
        self._append(self.a.set_model(key) + "\n\n", "sys")

    def _toggle_voice(self) -> None:
        if self.speaker:
            self.speaker.enabled = self.mute_var.get()
            if not self.speaker.enabled:
                self.speaker.stop()

    # ---- main-thread event pump -----------------------------------------
    def _pump(self) -> None:
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "chunk":
                    if not self.streaming:
                        self.streaming = True
                        self._append("%s: " % self.a.name, "jane")
                    self._append(val, "text")
                elif kind == "end":
                    if self.streaming:
                        self._append("\n\n", "text")
                    self.busy = self.streaming = False
                    if self.a.wants_exit:
                        self.root.after(900, self.close)
                elif kind == "error":
                    self._append("\n[error] %s\n\n" % val, "sys")
                    self.busy = self.streaming = False
                    self.flash_error_until = time.time() + 2
                elif kind == "audio":
                    self.audio = val
                elif kind == "heard":
                    self.listening = False
                    text, status = val
                    if text:
                        self.send(text)
                    else:
                        self._append(status + "\n\n", "sys")
                        self.flash_error_until = time.time() + 1.5
        except queue.Empty:
            pass
        self.root.after(30, self._pump)

    def close(self) -> None:
        if self.speaker:
            self.speaker.close()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def run(assistant: Assistant, voice: bool = True) -> int:
    JaneGUI(assistant, voice).run()
    return 0
