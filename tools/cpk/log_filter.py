#!/usr/bin/env python3
"""Filter between a gate command and its log: hides secrets, takes out colour codes and keeps the log small. Used by gates/run_gates.sh.

Gate logs are committed as evidence, so a password in a test's traceback would reach the history of main. The patterns
are those of tools/status/redact.py: a list, not a guarantee. Colours and other control characters make a text file look
binary, and a project's own check of its files may then refuse the evidence. A long output keeps its first and last part.
Python standard library only.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "status"))
from redact import redact  # noqa: E402

HEAD, TAIL = 200_000, 800_000
# Terminal codes: colours and cursor moves (CSI), titles and links (OSC), other two-character escapes.
CODES = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\^_]?")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def shorten(text: str, head: int, tail: int) -> str:
    """Whole lines from both ends, with a note in between."""
    if len(text) <= head + tail:
        return text
    first = text[:head].rpartition("\n")[0]
    last = text[-tail:].partition("\n")[2]
    return f"{first}\n[... {len(text) - len(first) - len(last)} characters left out of this log ...]\n{last}"


def plain(text: str) -> str:
    """Text as a person reads it: no terminal codes, and only the last state of a line that a progress bar rewrote."""
    text = CONTROL.sub("", CODES.sub("", text).replace("\r\n", "\n"))
    return "\n".join(ln.rstrip("\r").rpartition("\r")[2] for ln in text.split("\n"))


def clean(text: str) -> str:
    text = plain(text)  # first, so that a colour code inside a password does not hide it from redact
    # Redact before the final cut, so that the cut cannot split a secret; a huge output is cut roughly first.
    return shorten(redact(shorten(text, 4 * HEAD, 4 * TAIL)), HEAD, TAIL)


if __name__ == "__main__":
    sys.stdout.buffer.write(clean(sys.stdin.buffer.read().decode("utf-8", "replace")).encode("utf-8"))
