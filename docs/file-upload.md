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
