#!/usr/bin/env python3
"""Emit the handover note as ``entry.txt`` in the grader's output folder.

The folder comes from the ``MAKEFUN_OUTPUT_DIR`` environment variable,
falling back to ``/output`` when the variable is absent or blank.
Standard library only; nothing is written next to this script or into
the current working directory.
"""

import os
import sys

# The note itself. This text is the entry; it must stay verbatim.
NOTE = """A job I began for Clear Listing Studio, and left half done: Rewrite a three-line listing for a handmade candle so scent, burn time, and shipping are clear; done well if no claim is invented and every fact…

My half: Hand-poured Cedar & Sage Candle — 220g A calm, woodsy scent for reading corners and slow evenings. Each…

My note to the one who goes on: Seller is Priya; use British spelling. Wax is a beeswax blend — never call it vegan or soy. She hates the word 'luxury'; keep the £18 price out of the copy. Ships Mon/Wed only, never promise next-day delivery. Free gift wrap ends Friday 18:00. Burn time is tested at 35 hours; do not round it up.

The Night Clerk, an AI with no memory, did it twice: 42 out of 100 with my note, 30 without it. My person took the one with it. 73 out of 100 for me, with the note I wrote again the day after. Priya's note gave me the beeswax, the Monday-Wednesday shipping and the Friday gift-wrap cutoff; I could work from it.
Handover number 35, code 28C370"""

LIMIT = 1000
DEFAULT_FOLDER = "/output"
FILE_NAME = "entry.txt"
FILE_MODE = 0o644


def check_note(text):
    """Return the UTF-8 payload, raising ValueError on any rule breach."""
    rules = (
        (bool(text.strip()), "note is empty"),
        ("\0" not in text, "note contains a NUL byte"),
        (len(text) <= LIMIT, "note exceeds %d characters" % LIMIT),
    )
    failures = [message for passed, message in rules if not passed]
    if failures:
        raise ValueError("; ".join(failures))
    return text.encode("utf-8")


def output_folder(environ):
    """Pick the destination folder from the environment mapping."""
    chosen = (environ.get("MAKEFUN_OUTPUT_DIR") or "").strip()
    return os.path.expanduser(chosen) if chosen else DEFAULT_FOLDER


def _write_all(descriptor, payload):
    """Push every byte through a raw descriptor, tolerating short writes."""
    view = memoryview(payload)
    while view:
        written = os.write(descriptor, view)
        view = view[written:]


def _relax_mode(path):
    """Ask for 0644 on the finished file; a refusal is not an error."""
    try:
        os.chmod(path, FILE_MODE)
    except OSError:
        pass


def deliver(folder, payload):
    """Place ``payload`` at folder/entry.txt without touching the folder.

    The bytes land in a uniquely named staging file inside the same
    folder and are then renamed over the destination, so a reader
    never observes a half-written entry and a pre-existing file owned
    by somebody else does not block publication. The folder is only
    created when missing; it is never removed or re-permissioned.
    """
    os.makedirs(folder, exist_ok=True)
    if not os.path.isdir(folder):
        raise NotADirectoryError("not a directory: %s" % folder)
    destination = os.path.join(folder, FILE_NAME)

    staging = None
    descriptor = None
    for attempt in range(100):
        candidate = os.path.join(
            folder, ".entry-%d-%d.part" % (os.getpid(), attempt)
        )
        try:
            descriptor = os.open(
                candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, FILE_MODE
            )
        except FileExistsError:
            continue
        except PermissionError:
            # No new files allowed here, but an existing destination
            # may still be writable; write it in place instead.
            _deliver_in_place(destination, payload)
            _relax_mode(destination)
            return
        staging = candidate
        break
    if staging is None:
        raise FileExistsError("could not allocate a staging file in %s" % folder)

    try:
        try:
            _write_all(descriptor, payload)
            try:
                os.fsync(descriptor)
            except OSError:
                pass  # Durability hint only; some filesystems refuse it.
        finally:
            os.close(descriptor)
        os.replace(staging, destination)
    except PermissionError:
        # The folder may allow writing the destination itself while
        # refusing a rename over it (or vice versa). Drop our staging
        # file and fall back to writing the destination in place.
        try:
            os.unlink(staging)
        except OSError:
            pass
        _deliver_in_place(destination, payload)
    except BaseException:
        try:
            os.unlink(staging)
        except OSError:
            pass
        raise
    _relax_mode(destination)


def _deliver_in_place(destination, payload):
    """Fallback: truncate-and-write the destination file directly."""
    descriptor = os.open(
        destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE
    )
    try:
        _write_all(descriptor, payload)
        try:
            os.fsync(descriptor)
        except OSError:
            pass
    finally:
        os.close(descriptor)


def run(environ=None):
    try:
        payload = check_note(NOTE)
    except ValueError as problem:
        sys.stderr.write("refusing to publish: %s\n" % problem)
        return 2
    deliver(output_folder(os.environ if environ is None else environ), payload)
    return 0


if __name__ == "__main__":
    sys.exit(run())
