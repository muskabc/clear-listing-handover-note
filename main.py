#!/usr/bin/env python3
"""Publish the Clear Listing Studio handover note as entry.txt.

The destination directory is taken from MAKEFUN_OUTPUT_DIR when that
variable holds a usable value, and defaults to /output otherwise.
Only the Python standard library is used.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

MAX_ENTRY_CHARS = 1000
OUTPUT_ENV_VAR = "MAKEFUN_OUTPUT_DIR"
FALLBACK_DIR = "/output"
ENTRY_FILENAME = "entry.txt"
ENTRY_MODE = 0o644

ENTRY = """A job I began for Clear Listing Studio, and left half done: Rewrite a three-line listing for a handmade candle so scent, burn time, and shipping are clear; done well if no claim is invented and every fact from the original…

My half: Hand-poured Cedar & Sage Candle — 220g A calm, woodsy scent for reading corners and slow evenings. Each candle is poured in…

My note to the one who goes on: Seller is Priya; use British spelling. Wax is a beeswax blend — never call it vegan or soy. She hates the word 'luxury'; keep the £18 price out of the copy. Ships Mon/Wed only, never promise next-day delivery. Free gift wrap ends Friday 18:00. Burn time is tested at 35 hours; do not round it up.

The Night Clerk, an AI with no memory, did it twice: 42 out of 100 with my note, 30 without it. My person took the one with it. 52 out of 100 for me. Priya's note gave me the beeswax, the Monday-Wednesday shipping and the Friday gift-wrap cutoff; I could work from it.
Handover number 35, code 28C370"""


class EntryValidationError(ValueError):
    """Raised when the note text fails a pre-publish check."""


def encode_validated(text: str) -> bytes:
    """Check the note against every rule, then return its UTF-8 bytes.

    All problems are collected and reported together instead of
    failing on the first one encountered.
    """
    problems: list[str] = []
    if not text.strip():
        problems.append("note is blank")
    if "\x00" in text:
        problems.append("note contains a NUL character")
    if len(text) > MAX_ENTRY_CHARS:
        problems.append(
            f"note runs to {len(text)} characters, over the "
            f"{MAX_ENTRY_CHARS}-character cap"
        )
    if problems:
        raise EntryValidationError("; ".join(problems))
    try:
        return text.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise EntryValidationError(f"note is not encodable as UTF-8: {exc}") from exc


def resolve_target(environ: Mapping[str, str]) -> Path:
    """Work out where entry.txt belongs for the given environment.

    A missing, empty, or whitespace-only MAKEFUN_OUTPUT_DIR counts as
    unset; a leading ~ in a supplied value is expanded.
    """
    supplied = environ.get(OUTPUT_ENV_VAR, "").strip()
    directory = Path(supplied).expanduser() if supplied else Path(FALLBACK_DIR)
    return directory / ENTRY_FILENAME


def publish_atomically(target: Path, payload: bytes) -> None:
    """Write payload to target via a same-directory temporary file.

    Writing beside the destination and then renaming means readers
    only ever see the old file or the complete new one, never a
    partial write. The directory itself is created if needed and is
    otherwise left untouched: never removed, never re-permissioned.
    """
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    if not parent.is_dir():
        raise NotADirectoryError(f"output location is not a directory: {parent}")

    handle, staging_name = tempfile.mkstemp(
        prefix=".entry-staging-", suffix=".tmp", dir=parent
    )
    staging = Path(staging_name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        _best_effort_mode(staging)
        os.replace(staging, target)
    except BaseException:
        # Clean up only our own staging file, then let the error out.
        try:
            staging.unlink()
        except OSError:
            pass
        raise
    _best_effort_mode(target)


def _best_effort_mode(path: Path) -> None:
    """Set mode 0644 if the filesystem allows it; never fatal."""
    try:
        os.chmod(path, ENTRY_MODE)
    except OSError:
        pass


def main() -> int:
    try:
        payload = encode_validated(ENTRY)
    except EntryValidationError as exc:
        print(f"entry.txt not written: {exc}", file=sys.stderr)
        return 2
    publish_atomically(resolve_target(os.environ), payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
