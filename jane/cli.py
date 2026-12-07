"""Terminal interface."""

from __future__ import annotations

import re
import sys

from . import __version__
from .assistant import Assistant
from .banner import FACES, Thinking, face, paint, print_banner
from .voice import Speaker, listen_once

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _show(chunks, speaker: Speaker | None, assistant: Assistant) -> None:
    """Stream chunks to the terminal; speak finished sentences as they arrive."""
    buf, first = "", True
    prefix = paint("%s " % assistant.name, FACES["speaking"][1], True) + "› "
    spinner = Thinking()
    spinner.__enter__()
    try:
        for chunk in chunks:
            if first:
                spinner.stop()
                sys.stdout.write("  %s %s" % (face("speaking"), prefix))
                first = False
            sys.stdout.write(chunk)
            sys.stdout.flush()
            if speaker:
                buf += chunk
                *done, buf = SENTENCE_END.split(buf)
                for sentence in done:
                    speaker.say(sentence)
    finally:
        spinner.stop()
    if speaker and buf:
        speaker.say(buf)
    print("\n")


def run(assistant: Assistant, voice: bool = True) -> int:
    print_banner(assistant.name, __version__, assistant.model_tag, assistant.cfg["backend"])
    speaker = Speaker(assistant.cfg) if voice else None
    greeting = assistant.greeting()
    print("  %s %s\n" % (face("speaking"), greeting))
    if speaker:
        speaker.say(greeting)
    prompt = "  %s %s " % (face("idle"), paint("you ›", FACES["idle"][1], True))
    try:
        while not assistant.wants_exit:
            try:
                text = input(prompt).strip()
            except EOFError:
                break
            if text.lower() == "listen":
                print("  %s listening..." % face("listening"))
                text, status = listen_once()
                if not text:
                    print("  %s %s\n" % (face("error"), status))
                    continue
                print("  you said: %s" % text)
            reply = assistant.handle(text)
            if reply:
                _show(reply.chunks, speaker if reply.speak else None, assistant)
    except KeyboardInterrupt:
        print("\n  bye")
    finally:
        if speaker:
            speaker.close()
    return 0
