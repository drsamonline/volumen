#!/usr/bin/env python3
"""Tests for scripts/print.py — the print half of P2-11, against the dump contract.

    python3 scripts/test_print.py

The contract is `docs/DUMP-FORMATS.md` (v1). The serialiser that will emit these dumps is
volumen's P2 and does not exist yet, so these tests are written against the **contract**,
which is the thing that does exist — and a print path that accepts a dump breaking its own
contract would hide the serialiser's bugs rather than surface them.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from print import to_printable, violations  # noqa: E402

PASSED = FAILED = 0


def ok(name: str, cond: bool, detail: str = "") -> None:
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print("ok   " + name)
    else:
        FAILED += 1
        print("FAIL " + name + ("  — " + detail if detail else ""))


CONFORMING = """# Example page

Paragraph with a [link](https://example.org/a) and an image ![Logo](https://example.org/l.png).

- one
  - nested

| col a | col b |
|-------|-------|
| 1     | 2     |

    code block

[table] a table with ragged rows, flattened
"""


def test_a_conforming_dump_has_no_violations():
    ok("a conforming dump passes", violations(CONFORMING) == [], str(violations(CONFORMING)))


def test_a_relative_link_is_a_violation_with_its_line():
    bad = "# T\n\nSee [a](relative/path) here.\n"
    found = violations(bad)
    ok("a relative link is refused", len(found) == 1, str(found))
    ok("…and the line number is right", "line 3" in found[0], found[0])


def test_raw_html_is_a_violation():
    found = violations("# T\n\n<div>raw</div>\n")
    ok("raw HTML is refused", len(found) == 1 and "<div>" in found[0], str(found))


def test_a_table_marker_is_not_mistaken_for_html():
    ok("the [table] marker is text, not markup", violations("[table] a ragged table\n") == [])


def test_an_unclosed_fence_is_a_violation():
    found = violations("# T\n\n```\ncode\n")
    ok("an unclosed fence is refused", any("unclosed" in f for f in found), str(found))


def test_a_mailto_link_is_allowed():
    ok("mailto: is absolute enough", violations("Write to [me](mailto:a@example.org)\n") == [])


def test_an_image_becomes_alt_text_and_a_footnote():
    out, notes = to_printable("Before ![A logo](https://example.org/l.png) after.\n")
    ok("the image is not left as an image", "![" not in out, out)
    ok("the alt text is printed in place", "[image 1: A logo]" in out, out)
    ok("the URL goes to a footnote", notes and "https://example.org/l.png" in notes[0], str(notes))
    ok("the footnote is in the document", "[1] A logo — https://example.org/l.png" in out, out)


def test_two_images_are_numbered():
    out, notes = to_printable("![A](https://e.org/a.png) and ![B](https://e.org/b.png)\n")
    ok("both are numbered", len(notes) == 2 and "[image 2: B]" in out, out)


def test_a_document_with_no_images_gains_no_footnotes():
    out, notes = to_printable("# T\n\njust text\n")
    ok("no footnote block is added", "---" not in out and notes == [], out)


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / "print.py"), *args],
                          capture_output=True, text=True, check=False)


def test_the_cli_refuses_a_broken_dump_with_exit_1():
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write("# T\n\nSee [a](relative/path).\n")
        path = fh.name
    try:
        r = _cli(path, "--check")
        ok("a broken dump exits 1", r.returncode == 1, str(r.returncode))
        ok("…and names the line", "line 3" in r.stderr, r.stderr)
        r = _cli(path, "-o", path + ".pdf")
        ok("…and refuses to render it", r.returncode == 1 and not os.path.exists(path + ".pdf"), r.stderr)
    finally:
        os.unlink(path)


def test_the_cli_accepts_a_conforming_dump():
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
        fh.write(CONFORMING)
        path = fh.name
    try:
        r = _cli(path, "--check")
        ok("--check passes", r.returncode == 0, r.stderr)
        r = _cli(path, "--md")
        ok("--md prints the markdown", "[image 1: Logo]" in r.stdout, r.stdout[:200])
    finally:
        os.unlink(path)


def test_a_real_pdf_renders_when_print_kit_is_present():
    kit = os.environ.get("PRINT_KIT") or str(HERE.parent.parent / "Print-kit" / "print-kit.js")
    if not Path(kit).is_file():
        print("skip a real PDF renders  — print-kit not found (set PRINT_KIT)")
        return
    tmp = Path(tempfile.mkdtemp(prefix="vol-print-"))
    try:
        src = tmp / "dump.md"
        src.write_text(CONFORMING, encoding="utf-8")
        out = tmp / "dump.pdf"
        r = subprocess.run([sys.executable, str(HERE / "print.py"), str(src), "-o", str(out)],
                           capture_output=True, text=True, check=False,
                           env={**os.environ, "PRINT_KIT": kit})
        if r.returncode == 3 and "typst" in (r.stderr + r.stdout).lower():
            print("skip a real PDF renders  — typst not found (set PRINT_KIT_TYPST)")
            return
        ok("a real PDF renders", r.returncode == 0 and out.exists(), r.stderr)
        if out.exists():
            ok("…and it is a PDF", out.read_bytes()[:4] == b"%PDF")
            ok("…and it is more than a header", out.stat().st_size > 5000, str(out.stat().st_size))
            try:
                import pymupdf  # type: ignore
                text = "\n".join(p.get_text() for p in pymupdf.open(str(out)))
                ok("the image became alt text on the page", "image 1: Logo" in text, text[:200])
                ok("the footnote is on the page", "example.org/l.png" in text)
            except ImportError:
                pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{PASSED} passed, {FAILED} failed")
    sys.exit(0 if FAILED == 0 else 1)
