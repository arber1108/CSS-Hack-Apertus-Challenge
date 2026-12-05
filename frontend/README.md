# Chat widget `<css-voicebot>`

The voicebot UI as a Web Component (Angular Elements, Angular 22, zoneless, Shadow DOM).
CSS can drop it into the myCSS Angular / Ionic app, or any other page, with one tag.
Look: design standards in `docs/design-standards.md` (CSS-72, arc42 AD15); screens from the Figma board (CSS-12). Decision: arc42 AD5.

The bot answers with Apertus via `POST /api/answer` (voice goes through `POST /api/stt` first).
The separate PDF button is for the two synthetic challenge samples and calls
`POST /api/bill/answer`; see [CSS-57](../docs/file-upload.md). The question field can be left
empty to ask for an explanation and a recalculation together. Do not select a real bill.
Answer cards follow the Figma mockup: a calculation as the stacked cost bar (CSS-83; the table was dropped in CSS-109), factors with priminfo / CSS buttons
(screen 6), handover summary with contact rows (screen 7, no live transfer), "not sure" card with
quick replies (screen 8), medical line + 144 on a medical referral, sources behind a "Quellen (n)" button next to "Anhören" that opens a pop-up with the numbered list (CSS-78).
`?stt-only` in the page URL shows only the transcription (stage-1 test).
The switch "Mundart (experimentell)" on the info page turns on Swiss German answers (CSS-133, arc42 AD21; always shown there, off by default, not stored).
`?no-stream` turns off the streamed answer (CSS-96): the widget then waits for the whole answer from `POST /api/answer`.
Manual test of all cards without the gateway: `uv run python -m manual_tests.mvp_cards`.

## Run

```bash
npm ci
npm start          # http://localhost:4200, proxies /api and /health to the backend on :8000
npm test           # unit tests (Vitest)
npm run build      # dist/voicebot-widget/{main.js,styles.css,index.html}
```

The backend serves the built widget at `http://localhost:8000/widget/`
(`uv run python -m src.start` builds and starts both; `manual_tests.chat_widget` is an alias).

## Embed

```html
<script type="module" src="https://<backend>/widget/main.js"></script>

<css-voicebot lang="de" api-base="https://<backend>"></css-voicebot>

<!-- optional, on the page that opens the assistant: the list of past chats (CSS-66) -->
<css-voicebot-history lang="de"></css-voicebot-history>
```

| Attribute / event | Meaning |
| --- | --- |
| `lang` | `de` (default), `fr`, `it`, `en`. The user can switch in the header too. |
| `api-base` | URL of the FastAPI backend. Empty = same origin. Other origins must be listed in the backend's `CORS_ORIGINS`. |
| `terms-url`, `privacy-url` | Links in the consent banner (CSS-38). Empty = the banner shows a placeholder text instead. Only http(s). |
| `save-chats` | `on` (default): past chats are saved in this browser only (`localStorage`, key `css-voicebot:chats:v1`) after consent (CSS-66, arc42 AD16). `off`: memory only, nothing saved. |
| `chat-id` | Id of a saved chat to open and continue (from the `open-chat` event below). Empty or unknown = a new chat. |
| `dismiss` (event) | The back arrow was pressed. The host decides what to do (close a modal, navigate back). |

The element fills its parent's height, so give the container a height (e.g. a full-screen Ionic page).
On open, a consent banner asks the user to accept the terms of use and privacy policy (CSS-38);
nothing can be sent before "Accept". "Decline" keeps the chat locked and shows contact channels
and three static facts with sources instead (`src/app/offline-info.ts`, nothing is sent). "Accept" is
remembered in this browser only (CSS-165, `src/app/consent-store.ts`): one `localStorage` record
`css-voicebot:consent:v1` = `{version, acceptedAt}`, plus since CSS-188 the same two values in the first-party
cookie `css_voicebot_consent` (path `/`, SameSite=Lax, 12 months), so the consent also holds on another port of
the same host (`localStorage` is per port); the server ignores the cookie. It counts while
`version` equals `CONSENT_VERSION` in `src/app/i18n.ts` (bump it whenever the consent texts change) and for
at most 12 months; then the banner asks again. "Decline" is not stored, so the next open asks again.
Blocked storage: no consent is stored and every open asks. "Zustimmung widerrufen" on the transparency
screen deletes the record, the cookie and all saved chats and shows the banner again.

"So arbeitet der Assistent" (in the consent banner and under the input) opens the transparency screen
(Figma screen 9, CSS-59): how speech recognition, Apertus answers with sources, the calculator and the
limits work, and that nothing is stored. It needs no consent because nothing is sent. The header's back
arrow returns to the chat from there instead of firing `dismiss`.

**Past chats** (CSS-66): after "Accept", each finished answer saves the chat in the browser only
(`src/app/chat-store.ts`), never on the server and never in a cookie (at most 20 chats, none older than
30 days; a question flagged as personal data is saved as a placeholder). The assistant has no list of its
own. The second element, `<css-voicebot-history>`, shows them on the host page: the 3 newest, and after
"Alle anzeigen" all of them in groups with a search field (words in the title or in any message, case and
accents ignored, `src/app/chat-search.ts`), delete one and delete all. It renders nothing when the browser
blocks storage.

| `<css-voicebot-history>` | Meaning |
| --- | --- |
| `lang` | `de` (default), `fr`, `it`, `en`. |
| `open-chat` (event) | A chat was picked; `event.detail` is its id. Open `<css-voicebot chat-id="…">` with it. |
| `expanded-change` (event) | The list was unfolded (`event.detail === true`) or folded. Unfolded it fills its container's height and scrolls inside, so give it the room (the demo page hides its greeting). |

**Demo page** (`src/index.html`, Figma screens 1 to 1d, CSS-59 / CSS-66): `/widget/` first shows a mock of a
myCSS "Support" page with the start card and the past chats. "Neues Gespräch starten" opens a fresh widget,
a chat from the list opens the widget with that chat; its back arrow closes it. The consent banner shows
until "Accept" (remembered for 12 months, CSS-165). `/widget/#assistant` opens the widget directly (e.g. for the live demo).

Theme via CSS custom properties on the element, e.g. `css-voicebot { --vb-primary: #003a70; }`; all tokens
(colours, spacing, radii, shadows, `--vb-font`) are listed in `docs/design-standards.md` and at the top of
`src/app/tokens.css`. No CDN, no external fonts: Nunito Sans (OFL 1.1) is inlined in `main.js`, so the bundle
is self-contained (~302 kB, ~104 kB gzip).

In an Angular host, add `CUSTOM_ELEMENTS_SCHEMA` to the component that uses the tag, and load
`main.js` once (e.g. as a script in `angular.json` or with a dynamic `import()`).

Ionic / iOS: the microphone needs `NSMicrophoneUsageDescription` in the app's Info.plist; Android needs
`RECORD_AUDIO`. Safari records `audio/mp4`, Chrome `audio/webm`; the backend reads both via ffmpeg.

## Code

| File | What |
| --- | --- |
| `src/main.ts` | Registers `<css-voicebot>` and `<css-voicebot-history>`, picks the backend (`CHAT_BACKEND`) |
| `src/app/tokens.css` | Design tokens (`--vb-*`) and base rules, shared by both elements |
| `src/app/chat-store.ts` | `ChatStore`: past chats in `localStorage` (CSS-66) |
| `src/app/consent-store.ts` | `ConsentStore`: remembered "Accept" of the consent banner in `localStorage`, versioned, 12 months, withdraw (CSS-165) |
| `src/app/chat-history.*` | The chat history element: recent chats, unfolded list, search, delete |
| `src/app/chat-search.ts` | Search in the saved chats, in the browser only |
| `src/app/voicebot.*` | The chat component: header with language switch, messages, mic, sample PDF, text input |
| `src/app/chat-backend.ts` | `ChatBackend` interface: the one seam to the server |
| `src/app/stt-backend.ts` | Current implementation: `POST /api/stt`, transcription as reply |
| `src/app/answer-backend.ts` | Questions to `POST /api/answer` (voice: `/api/stt` first, then the transcript; with `needs_confirmation` it stops after STT and the widget shows the «Stimmt das?» card first, CSS-162: `uv run python -m manual_tests.confirm_transcript`), answer JSON -> reply with sources (CSS-37); default backend (`?stt-only` switches it off); streams the answer from `POST /api/answer/stream` (CSS-96, falls back to `/api/answer` on 404, `?no-stream` turns it off: `uv run python -m manual_tests.streaming`); cards: `uv run python -m manual_tests.mvp_cards` |
| `src/app/recorder.ts` | MediaRecorder wrapper; audio stays in memory |
| `src/app/offline-info.ts` | Contacts and static facts shown after "Decline" in the consent banner (CSS-38) |
| `src/app/i18n.ts` | DE / FR / IT / EN texts, CHF formatting |
| `src/app/context-bar.ts` | Context bar: adult or child, Franchise, amount paid, sent as `profile` (CSS-71) |
| `src/app/quick-replies.ts` | Answer chips under a clarifying question (CSS-58) |
| `src/app/handover-card.ts` | Summary card under a handover: copy, print, contact line (CSS-163) |
| `src/app/chart-split.ts`, `chart-curve.ts`, `chart-year.ts`, `chart-age.ts`, `chart-maternity.ts` | The charts under an answer: cost split, explainer curve, year bar, age curves, maternity timeline (CSS-83, CSS-84, CSS-87; data from `src/chart.py`) |
| `src/app/tts-player.ts` | Plays the streamed WAV from `POST /api/tts` (CSS-70) |
| `src/app/live-transcript.ts`, `src/app/end-of-speech.ts` | Provisional transcript while speaking (`POST /api/stt/partial`) and local stop after a pause (CSS-171) |
| `src/app/scroll-rules.ts` | Where the chat scrolls after a new message (CSS-114) |
| `src/app/font.ts` | Registers the bundled Nunito Sans (no CDN) |

Another backend: write a class implementing `ChatBackend` and provide it in `main.ts` (`answer-backend.ts` is the
default and the example to copy).
