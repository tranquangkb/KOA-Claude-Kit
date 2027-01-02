#!/usr/bin/env python3
"""Filter between a gate command and its log: hides secrets and keeps the log small. Used by gates/run_gates.sh.

Gate logs are committed as evidence, so a password in a test's traceback would reach the history of main. The patterns
are those of tools/status/redact.py: a list, not a guarantee. A long output keeps its first and last part.
Python standard library only.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "status"))
from redact import redact  # noqa: E402

HEAD, TAIL = 200_000, 800_000


def shorten(text: str, head: int, tail: int) -> str:
    """Whole lines from both ends, with a note in between."""
    if len(text) <= head + tail:
        return text
    first = text[:head].rpartition("\n")[0]
    last = text[-tail:].partition("\n")[2]
    return f"{first}\n[... {len(text) - len(first) - len(last)} characters left out of this log ...]\n{last}"


def clean(text: str) -> str:
    # Redact before the final cut, so that the cut cannot split a secret; a huge output is cut roughly first.
    return shorten(redact(shorten(text, 4 * HEAD, 4 * TAIL)), HEAD, TAIL)


if __name__ == "__main__":
    sys.stdout.buffer.write(clean(sys.stdin.buffer.read().decode("utf-8", "replace")).encode("utf-8"))
