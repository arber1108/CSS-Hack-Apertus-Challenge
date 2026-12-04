# Chat widget `<css-voicebot>`

The voicebot UI as a Web Component (Angular Elements, Angular 22, zoneless, Shadow DOM).
CSS can drop it into the myCSS Angular / Ionic app, or any other page, with one tag.
Look: Figma mockup from CSS-12. Decision: arc42 AD5.

The bot answers with Apertus via `POST /api/answer` (voice goes through `POST /api/stt` first).
Answer cards follow the Figma mockup: calculator table (screen 5), factors with priminfo / CSS buttons
(screen 6), handover summary with contact rows (screen 7, no live transfer), "not sure" card with
quick replies (screen 8), medical line + 144 on a medical referral, sources as chips.
`?stt-only` in the page URL shows only the transcription (stage-1 test).
Manual test of all cards without the gateway: `uv run python -m manual_tests.mvp_cards`.

## Run

```bash
npm ci
npm start          # http://localhost:4200, proxies /api and /health to the backend on :8000
npm test           # unit tests (Vitest)
npm run build      # dist/voicebot-widget/{main.js,styles.css,index.html}
```

The backend serves the built widget at `http://localhost:8000/widget/`
(`uv run python -m manual_tests.chat_widget` builds and starts both).

## Embed

```html
<script type="module" src="https://<backend>/widget/main.js"></script>

<css-voicebot lang="de" api-base="https://<backend>"></css-voicebot>
```

| Attribute / event | Meaning |
| --- | --- |
| `lang` | `de` (default), `fr`, `it`. The user can switch in the header too. |
| `api-base` | URL of the FastAPI backend. Empty = same origin. Other origins must be listed in the backend's `CORS_ORIGINS`. |
| `terms-url`, `privacy-url` | Links in the consent banner (CSS-38). Empty = the banner shows a placeholder text instead. Only http(s). |
| `save-chats` | `on` (default): past chats are saved in this browser only (`localStorage`, key `css-voicebot:chats:v1`) after consent, and listed under the header button (CSS-66, arc42 AD12). `off`: memory only, nothing saved. |
| `dismiss` (event) | The back arrow was pressed. The host decides what to do (close a modal, navigate back). |

The element fills its parent's height, so give the container a height (e.g. a full-screen Ionic page).
On open, a consent banner asks the user to accept the terms of use and privacy policy (CSS-38);
nothing can be sent before "Accept". "Decline" keeps the chat locked and shows contact channels
and three static facts with sources instead (`src/app/offline-info.ts`, nothing is sent). Acceptance is kept in memory only (no cookie, no localStorage),
so it is asked again every time the widget opens.

"So arbeitet der Assistent" (in the consent banner and under the input) opens the transparency screen
(Figma screen 9, CSS-59): how speech recognition, Apertus answers with sources, the calculator and the
limits work, and that nothing is stored. It needs no consent because nothing is sent. The header's back
arrow returns to the chat from there instead of firing `dismiss`.

**Demo page** (`src/index.html`, Figma screen 1, CSS-59): `/widget/` first shows a mock of the myCSS bill
view (public sample bill "Lea", franchise 2'500) with an assistant card. "Assistent starten" or the mic
button opens a fresh widget; its back arrow closes it, so each open starts a new conversation with the
consent banner. `/widget/#assistant` opens the widget directly (e.g. for the live demo).

Past chats (CSS-66): after "Accept", each finished answer saves the chat in the browser only
(`src/app/chat-store.ts`), never on the server and never in a cookie. The list button in the header
shows them (newest first, at most 20, none older than 30 days); open one to continue it (the last 5
exchanges go with the next question, as before), delete one, or delete all. A question flagged as
personal data is saved as a placeholder.

Theme colours via CSS custom properties on the element, e.g. `css-voicebot { --vb-primary: #003a70; }`
(see `src/app/voicebot.css`). No CDN, no external fonts: the bundle is self-contained (~160 kB, ~48 kB gzip).

In an Angular host, add `CUSTOM_ELEMENTS_SCHEMA` to the component that uses the tag, and load
`main.js` once (e.g. as a script in `angular.json` or with a dynamic `import()`).

Ionic / iOS: the microphone needs `NSMicrophoneUsageDescription` in the app's Info.plist; Android needs
`RECORD_AUDIO`. Safari records `audio/mp4`, Chrome `audio/webm`; the backend reads both via ffmpeg.

## Code

| File | What |
| --- | --- |
| `src/main.ts` | Registers `<css-voicebot>` and picks the backend (`CHAT_BACKEND`) |
| `src/app/voicebot.*` | The chat component: header with language switch, messages, mic, upload, text input |
| `src/app/chat-backend.ts` | `ChatBackend` interface: the one seam to the server |
| `src/app/stt-backend.ts` | Current implementation: `POST /api/stt`, transcription as reply |
| `src/app/answer-backend.ts` | Questions to `POST /api/answer` (voice: `/api/stt` first, then the transcript), answer JSON -> reply with sources (CSS-37); default backend (`?stt-only` switches it off); cards: `uv run python -m manual_tests.mvp_cards` |
| `src/app/recorder.ts` | MediaRecorder wrapper; audio stays in memory |
| `src/app/offline-info.ts` | Contacts and static facts shown after "Decline" in the consent banner (CSS-38) |
| `src/app/i18n.ts` | DE / FR / IT texts, CHF formatting |

To switch to Apertus answers: write a class implementing `ChatBackend` (e.g. STT first, then the answer
endpoint, filling `BotReply.transcript` so the user bubble shows what was understood) and provide it in `main.ts`.
