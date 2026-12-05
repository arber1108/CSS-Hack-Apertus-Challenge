# CSS-57: synthetic bill PDF demo

The PDF button is for the two synthetic PDFs in `data/`. The UI asks users to
select only these. The API requires the synthetic-document header and the known
ambulatory statement layout, then checks the printed totals with the calculator.
An ordinary real bill lacks that header and is rejected. A harmless new export of
a sample does not need an identical file hash. Scans, photos and other statement
layouts are outside this first version.

## What the two answers mean

- **Explain the statement:** say what its Franchise, Selbstbehalt and Vergütung
  lines mean, with the sample source and the public rule.
- **Recalculate:** derive the balances *before* this bill from the statement's
  annual balances *after* it, then run `src/calculator.py` and compare its result
  with the printed totals. Apertus explains the checked result; it never does
  arithmetic.

The default question asks for both. The caller can type a more specific question
before sending the selected PDF.

## HTTP contract

`POST /api/bill/answer`, `Content-Type: application/json`, at most 140,000 body bytes:

```json
{"pdf_base64": "<base64 of a synthetic sample PDF>", "text": "How is this split?", "lang": "de"}
```

`text` is optional (up to 2,000 characters); `lang` is `de`, `fr` or `it` and defaults
to `de`. The response uses the same answer JSON as `POST /api/answer`, including
`route`, `answer_text`, `calculation`, `sources`, `uncertainty` and `checks`.

Errors: `415 json_required` for another content type; `413 too_large` for the
request or PDF limit; `422 invalid_pdf` for unknown or malformed input;
`422 unreadable_pdf` for a known PDF whose fields cannot be read or reconciled;
`502 llm_unavailable` if Apertus cannot answer. The server logs only the same
whitelisted route, checks, source IDs and latency as an ordinary answer.

The API reads JSON bytes directly into memory. It does not use multipart
`UploadFile`, which can spool large files to disk. `pypdf` extracts text only
in memory. The parser keeps just labelled numeric totals. The model
gets those numbers and a question through the existing Apertus router and answer
pipeline. For this route its prompt uses `challenge-upload-amounts` instead of
the detailed sample source, so names and treatment rows are absent.

The next stage, if the team decides to accept real bills, needs a privacy decision,
an explicit source rule for facts from a user's document, safe handling of many
statement layouts, and possibly a self-hosted open-weights OCR model for images.

## Security (CSS-120, 5 Dec)

**Allowlist.** Only the two synthetic challenge statements are read. A PDF must: be JSON
`{pdf_base64, text?, lang?}` with `Content-Type: application/json` (else 415); fit in a 140,000-byte
body, checked while streaming and before JSON parsing (else 413); decode as strict base64 to at most
100,000 bytes (else 413/422); start with `%PDF-`, open in pypdf strict mode, have exactly one page and
carry the synthetic header and the ambulatory layout (else 422 `invalid_pdf`); and its labelled
totals must reconcile with `src/calculator.py` (else 422 `unreadable_pdf`). Question at most 2,000
characters, `lang` only de/fr/it. Real bills, scans, photos and other layouts are not accepted.

**What reaches the model.** Only four labelled numbers (`safe_context()`) and the question; never the
PDF text, names, metadata, notes, form fields, attachments or hidden text. The question is caller text
like any other (L0 and every post-check run on it).

**Tested** in `tests/test_bill_security.py` (pypdf builds every hostile PDF at runtime, no exploit file
is committed), measured on the dev container:

| Input | Result | Time | Peak memory |
|---|---|---|---|
| Not a PDF (random bytes, PNG, HTML, empty, truncated), garbage or `data:` base64 | 422 | < 10 ms | < 1 MB |
| JSON list, string, `null`, deeply nested (`[[[[…`) | 422 (nested gave **500** before; fixed) | < 50 ms | |
| 99,999-byte PDF / 100,001-byte PDF / 140,001-byte body | 200 / 413 / 413 before parsing | | |
| Sample + 500 pages / + 50 pages | 413 / 422 (one page only) | 0 ms / < 50 ms | 0 MB |
| Encrypted with a password | 422 | 13 ms | 0.1 MB |
| Encrypted with an empty user password, embedded file, JavaScript open action, form field + XFA, metadata and note, invisible text | 200, only the numbers reach the model | ≈ 250 ms | ≈ 1.2 MB |
| Stream bomb (88 KB file, ~90 MB inflated) | 422 `unreadable_pdf` | 1 ms | 0.1 MB |
| Broken xref | 422 | 0 ms | 0 MB |
| Changed, negative, non-numeric amounts | 422 `unreadable_pdf` | | |
| Amount with 40 digits | 422 (gave **500** before, `decimal.InvalidOperation`; fixed) | | |

**Nothing stored.** A test watches `open`, `Path.write_*` and `tempfile` during an upload: nothing is
written. The log line is `turn_log()` only (route, checks, latency); no base64, name, question or PDF
text reaches a log record. The widget keeps the file in memory only, checks `.pdf` and 100 KB before
reading, and a saved chat (CSS-66) holds the question text only, not the file or its name
(`frontend/src/app/chat-store.spec.ts`).

**Residual risks.** A forged PDF that copies the synthetic header and layout with other, consistent
numbers is accepted: the bot then explains those numbers (same as a caller typing them; the calculator
checks they add up). pypdf is a parser of untrusted input: keep it updated (7.2.0 on 5 Dec, with its
own decompression limits).
