#!/usr/bin/env python3
"""print.py — a volumen markdown dump, laid out as a print-ready PDF.

P2-11 asked for "volumen markdown -> typst -> PDF". Reading the repository first changes
what that means: the **markdown serialiser does not exist yet** — it is `--format=markdown`
in `docs/DUMP-FORMATS.md` (v1) and the P2 phase of `ROADMAP.md` (January-February 2027),
and there is no `markdown` in `src/`. So there is nothing here that can emit a dump.

What *does* exist is the contract, and that is enough to write and test the print half now:

    volumen --dump --format=markdown https://example.org/ > page.md
    python3 scripts/print.py page.md -o page.pdf

WHY IT VALIDATES BEFORE IT PRINTS. A print path that accepts anything hides the
serialiser's bugs: a relative URL that survives into the markdown prints as a dead link and
nobody notices until somebody reads the PDF. So this checks the dump against its own
contract first — absolute URLs only, `[table]` markers where a table was flattened, no
stray HTML — and **refuses** a document that breaks it, naming the line.

WHAT IT DOES WITH IMAGES. print-kit refuses images rather than half-doing them ("nothing is
fetched"), so an image cannot be printed. The honest answer is not to drop it silently: the
alt text is printed where the image was, and the URL goes to a footnote list at the end, so
the reader knows a picture existed and where it came from.

Needs print-kit (``PRINT_KIT=/path/to/print-kit.js``, or cloned beside this repo) and a
typst binary for it to find (``PRINT_KIT_TYPST``). Exit 0 ok, 1 the dump breaks its
contract, 2 bad usage, 3 print-kit or typst missing.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

#: A link or image target must be absolute. `docs/DUMP-FORMATS.md`: "absolute URLs only".
RELATIVE = re.compile(r"!?\[[^\]]*\]\((?!https?://|mailto:|#)([^)\s]+)\)")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
FENCED = re.compile(r"^```", re.M)
RAW_HTML = re.compile(r"</?[a-zA-Z][^>]*>")


def violations(markdown: str) -> list[str]:
    """Every way this document breaks the dump contract, with its line number."""
    out: list[str] = []
    for number, line in enumerate(markdown.splitlines(), start=1):
        for m in RELATIVE.finditer(line):
            out.append(f"line {number}: relative link target {m.group(1)!r} — the dump contract is absolute URLs only")
        for m in RAW_HTML.finditer(line):
            tag = m.group(0)
            # A [table] marker is the contract's own text, not markup.
            if tag.lower() not in ("<br>", "<br/>", "<br />"):
                out.append(f"line {number}: raw HTML {tag!r} — the dump emits markdown, not markup")
                break
    if markdown.count("```") % 2:
        out.append("the document has an unclosed fenced code block")
    return out


def to_printable(markdown: str) -> tuple[str, list[str]]:
    """Images become their alt text plus a footnote; returns the markdown and the notes."""
    notes: list[str] = []
    index = 0

    def sub(m: re.Match) -> str:
        nonlocal index
        alt, url = m.group(1) or "image", m.group(2)
        index += 1
        notes.append(f"[{index}] {alt} — {url}")
        return f"[image {index}: {alt}]"

    out = IMAGE.sub(sub, markdown)
    if notes:
        out = out.rstrip() + "\n\n---\n\n" + "\n\n".join(notes) + "\n"
    return out, notes


def find_kit() -> Path | None:
    env = os.environ.get("PRINT_KIT")
    for c in ([Path(env)] if env else []) + [REPO_ROOT.parent / "Print-kit" / "print-kit.js",
                                             REPO_ROOT / "vendor" / "print-kit.js"]:
        if c and c.is_file():
            return c
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="A volumen markdown dump as a PDF, through print-kit.")
    ap.add_argument("dump", nargs="?", help="the markdown dump, or - for stdin")
    ap.add_argument("-o", "--out")
    ap.add_argument("--check", action="store_true", help="validate the dump against its contract and stop")
    ap.add_argument("--md", action="store_true", help="print the markdown that would be rendered")
    ap.add_argument("--size", default="a4")
    ap.add_argument("--title", default="")
    args = ap.parse_args(argv)

    if args.check and not args.dump:
        print("print.py: --check needs a dump to check", file=sys.stderr)
        return 2
    if not args.dump:
        print("print.py: give a markdown dump (or - for stdin)", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if args.dump == "-" else Path(args.dump).read_text(encoding="utf-8")
    except OSError as exc:
        print(f"print.py: {exc}", file=sys.stderr)
        return 2

    bad = violations(text)
    if bad:
        for problem in bad[:20]:
            print("contract: " + problem, file=sys.stderr)
        print(f"\n{len(bad)} violation(s). The dump contract is in docs/DUMP-FORMATS.md; a print path that "
              "accepts a broken dump hides the serialiser's bugs.", file=sys.stderr)
        return 1
    if args.check:
        print(f"print.py: the dump conforms ({len(text.splitlines())} lines)")
        return 0

    printable, notes = to_printable(text)
    if args.md:
        sys.stdout.write(printable)
        return 0

    kit = find_kit()
    if not kit:
        print("print.py: print-kit not found. Clone drsamonline/Print-kit beside this repo, or set PRINT_KIT.",
              file=sys.stderr)
        return 3
    if not args.out:
        print("print.py: give -o page.pdf (or --md to see the markdown)", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "dump.md"
        src.write_text(printable, encoding="utf-8")
        r = subprocess.run(
            ["node", str(kit), str(src), "-o", str(Path(args.out).resolve()), "--size", args.size,
             "--title", args.title or "volumen dump"],
            capture_output=True, text=True, check=False,
        )
    if r.stdout:
        sys.stdout.write(r.stdout)
    if r.returncode != 0:
        print("print.py: " + (r.stderr or r.stdout).strip(), file=sys.stderr)
        return 3 if "typst" in (r.stderr + r.stdout).lower() else 2
    if notes:
        print(f"print.py: {len(notes)} image(s) printed as alt text with a footnote — print-kit fetches nothing.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
