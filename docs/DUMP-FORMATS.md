# Dump formats

The contract for `--dump`. Versioned, additive, deterministic.

## `--format=text` (frozen)

Identical to `lynx -dump` at the import commit. Never changes. Golden files in
`test/corpus/expect/text/`.

## `--format=markdown` (v1)

```markdown
# Heading level from h1-h6
Paragraph text, with [link text](https://absolute.example/url) inline.

- list item
  - nested item

| col a | col b |
|-------|-------|
| 1     | 2     |

    indented code block from <pre>
```

Rules: absolute URLs only; images become `![alt](url)` unless `--no-images`; tables
only when every row has the same cell count, otherwise the cells are emitted as
paragraphs with a `[table]` marker so nothing is silently lost.

## `--format=json` (v1)

```json
{
  "schema_version": 1,
  "url": "https://example.org/",
  "final_url": "https://example.org/",
  "status": 200,
  "title": "Example",
  "lang": "en",
  "blocks": [
    {"type": "heading", "level": 1, "text": "Example"},
    {"type": "paragraph", "text": "Text with a link.",
     "links": [{"text": "a link", "href": "https://example.org/x"}]},
    {"type": "table", "header": true,
     "rows": [[{"text": "col a"}, {"text": "col b"}]]},
    {"type": "form", "action": "/search", "method": "get",
     "fields": [{"name": "q", "type": "text", "label": "Search"}]}
  ]
}
```

Rules: `schema_version` is mandatory; keys are additive only; unknown keys must be
ignored by consumers; no timestamps anywhere; arrays preserve document order.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | success |
| 64 | usage or bad URL |
| 69 | network failure after retries |
| 75 | rendered, but the page needs images or CSS - promote me |
| 76 | TLS or certificate refusal - never promote past this |

## Printing a dump

`scripts/print.py` turns a `--format=markdown` dump into a print-ready PDF, through
[print-kit](https://github.com/drsamonline/Print-kit) and typst.

```sh
volumen --dump --format=markdown https://example.org/ > page.md
python3 scripts/print.py page.md --check      # does the dump obey this contract?
python3 scripts/print.py page.md -o page.pdf
```

**It validates before it prints.** A print path that accepts anything hides the serialiser's
bugs: a relative URL that survives into the markdown prints as a dead link, and nobody notices
until somebody reads the PDF. `--check` refuses a dump with a relative target, raw HTML or an
unclosed fence, naming the line — exit 1, nothing written.

**Images are printed as alt text with a footnote.** print-kit fetches nothing and refuses images
rather than half-doing them, so `![Logo](url)` becomes `[image 1: Logo]` in place and
`[1] Logo — url` in a list at the end. A picture the reader cannot see is still a picture they
should know existed.

The serialiser itself is `ROADMAP.md` P2 and does not exist yet; this half is written against
the contract above, which does.
