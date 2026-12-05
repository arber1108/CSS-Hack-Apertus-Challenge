# Test packages

Pass/fail per case of the quality test packages.

## CSS-130 UI: scroll, consent, streaming and read-aloud

Run 2026-12-05 in Chromium (headless, Playwright) by `scripts/ui_test_package.mjs` against the fake
streaming backend `manual_tests.streaming` (no model; `STEP=0.5`), desktop 1280 × 800, 390 × 700 for the
scroll cases and 375 × 667 for the mobile case. Widget built from `main` after CSS-109, CSS-110, CSS-111, CSS-112,
CSS-113 and CSS-114 were merged (#216, #221, #230, #225, #214, #235), plus the input fix #248. Same results as
the first run on the open PRs.
Fails save a screenshot in the output folder. Cases 8 and 9 need TTS and STT and are checked by hand on
the Mac with the real backend (`uv run python -m manual_tests.chat_widget`).

| # | Case | Expected | Result |
|---|---|---|---|
| 1 | First open | consent banner with Accept and links; nothing sent before Accept | pass: banner 1, links 3, suggestions disabled true, requests 0 |
| 2 | Decline | no request reaches /api/answer | pass: requests 0; locked chat shows contacts and fact cards |
| 3 | Accept | banner gone; after reload it is back (decision CSS-38: every open asks) | pass: gone true, back after reload true |
| 4 | Long answer | view at the start of the answer, not its end | pass: answer top 16 px in a 415 px chat, answer 554 px |
| 5 | Two long answers | each time the start of the new answer is visible | pass: answer tops 16, 16 px |
| 6 | Streaming | text sentence by sentence, final replaces it without flicker | pass: 2 streamed states, only growing true, final keeps the start true |
| 7 | Streaming error | friendly error, input stays usable | pass: error text shown, input enabled true |
| 8 | Read aloud | Standard German, can be stopped, no double play | pass (Mac, live backend, Qwen3-TTS on MLX): one `/api/tts` call with `lang: de`; Anhören turns into Stopp and back; a quick double press makes one request and the second press stops. Whether the voice sounds like Standard German still needs someone to listen |
| 9 | Microphone | "Was ist die Franchise?" → text, then answer | open: needs a person speaking into the microphone |
| 10 | No audio upload | no audio file button; PDF button only if kept | pass: audio inputs 0, PDF inputs 1 (kept, CSS-57) |
| 11 | Bot name and avatar | shown (if CSS-115 done) | n/a: CSS-115 is not done (Backlog); the generic avatar shows |
| 12 | Mobile 375 px | context bar does not overflow, input not hidden | pass: bar overflow 0 px, page overflow 0 px, input bottom 551/667 |
| 13 | Reload | the open transcript is cleared (lives only in the browser) | pass: user messages after reload 0 (saved chats stay in "Letzte Gespräche", CSS-66) |
| 14 | Keyboard only | Tab reaches chip, input, PDF, send/mic; Enter sends | pass: reached mic, input, pdf, chip, suggestion; Enter sent true |

Notes:

- Mac run 05:15 (branch with `main` merged locally): same results for cases 1 to 7 and 10 to 14.
- Case 8: the very first read-aloud after a server start returned 503 (`tts_unavailable`), because Qwen3-TTS
  still loads in the background at startup (`load_tts` in `src/api/main.py`); later calls took about 5 s.
  Before a demo, wait until `/health` shows `"tts_status": "ready"`, or read one answer aloud once.
- The script needs Playwright for Node. Without a global install, run it with `NODE_PATH` pointing at a
  `node_modules` that has `playwright` (for example after `npm i --no-save playwright` in `frontend/`).
- Case 3: the consent banner comes back after a reload on purpose (CSS-38: every open asks).
- Case 6: the fake streams two sentences for "franchise"; the final answer keeps the streamed start.
- Case 13: the open conversation is cleared on reload; finished chats stay in "Letzte Gespräche" in this
  browser only (CSS-66, localStorage, AD16).
