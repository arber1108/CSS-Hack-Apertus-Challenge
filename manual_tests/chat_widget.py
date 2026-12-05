"""Manual test page for the chat widget <css-voicebot> (frontend/, Angular Element).

Run: uv run python -m manual_tests.chat_widget
Builds the widget if needed (npm), starts the real backend with the STT model and opens
http://127.0.0.1:<PORT>/widget/. The widget is itself the test page, so this does not use
`serve(...)` from _serve.py.

Try:
  - On open: consent banner (CSS-38). Mic, PDF icon, text and suggestions are blocked until
    "Akzeptieren"; the two links show placeholder texts. Reload: the banner stays gone ("Accept" is
    remembered in this browser, CSS-165); "Zustimmung widerrufen" on the (i) screen brings it back.
    "Ablehnen": chat stays locked, contacts + 3 fact cards with sources; "Doch zustimmen" unlocks.
  - Mic button: speak a question, press "Fertig". The bot replies with the transcription.
  - No paperclip / audio file upload any more (CSS-113): the input row has the PDF icon, the text
    field and the mic (or send). Old saved chats with an audio file message still open.
  - PDF icon: select data/synthetic_leistungsabrechnung.pdf. The attachment card appears above the
    composer with its filename, type and size. Type a question, remove the PDF, select it again and
    send. The sent card stays above the question. Try a narrow window and a long filename.
  - DE / FR / IT switch, a suggested question (text answers come with the answer stage).
  - Saved chats (CSS-66): the first screen is the "Support" page: start card, then "Letzte
    Gespräche" (empty text at first). "Neues Gespräch starten", "Akzeptieren", ask a question, back
    arrow: the chat is in the list with title and time. Start more chats (4 or more) on different
    topics. The list shows the 3 newest; "Alle anzeigen" unfolds it: greeting gone, only the start
    button stays, groups "Heute / Diese Woche / Älter", the list scrolls.
    Search: type "franch" (finds Franchise in titles and answers, match in bold), "pramie" (finds
    Prämie), two words (both must be in the chat), nonsense ("Keine Treffer"). × clears it.
    Tap a chat: it opens with its messages; accept, ask a follow-up (it continues with context);
    back: same entry, moved to the top. Bin deletes one; "Alle löschen" needs a second tap.
    A question with an AHV number (756.1234.5678.97) is saved only as "[entfernt: persönliche
    Daten]". "Ablehnen": nothing saved. DevTools > Application > Local Storage shows the one key
    `css-voicebot:chats:v1`; no cookie is set and the /api/answer request carries no saved chats.

Env: PORT (default 8000; stop any other backend on that port first), REBUILD=1 to force a build (it also rebuilds by itself when frontend/src changed).
For live reload while editing the UI instead: keep the backend running and use
`cd frontend && npm start` (http://localhost:4200, proxies /api to port 8000).
"""

import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist" / "voicebot-widget" / "main.js"


def needs_build() -> bool:
    """True if there is no build yet or a widget source changed since the last build (e.g. after git pull)."""
    if os.environ.get("REBUILD") or not DIST.exists():
        return True
    built = DIST.stat().st_mtime
    sources = [*(FRONTEND / "src").rglob("*"), FRONTEND / "package.json", FRONTEND / "angular.json"]
    return any(f.is_file() and f.stat().st_mtime > built for f in sources)


def build() -> None:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("npm not found: install Node.js 22.22+ or 24+ to build the widget.")
    if not (FRONTEND / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


if __name__ == "__main__":
    if needs_build():
        build()
    port = os.environ.get("PORT", "8000")
    url = f"http://127.0.0.1:{port}/widget/"
    print(f"Chat widget: {url}  (model loads first, Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    cmd = [sys.executable, "-m", "uvicorn", "src.api.main:app", "--host", "127.0.0.1", "--port", port]
    try:
        subprocess.run(cmd, cwd=ROOT, check=False)
    except KeyboardInterrupt:
        pass
