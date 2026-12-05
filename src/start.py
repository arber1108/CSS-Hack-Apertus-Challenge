"""Official start command of the voicebot (release).

    uv run python -m src.start            # builds what is missing, then serves http://127.0.0.1:8000/widget/

Steps, each skipped when it is already done:
  1. Chat widget: `npm ci` + `npm run build` in frontend/ if there is no build or a source changed.
  2. Search index (AD11): `python -m src.retrieval build` if .search_index/ is missing (downloads bge-m3,
     ~2.3 GB, once). Without the index the bot falls back to the full knowledge context (slower, less exact).
  3. Server: uvicorn src.api.main:app (STT/TTS models load first, the first start downloads them).

Options: --port N (env PORT, default 8000) · --host H (default 127.0.0.1) · --no-browser (env NO_BROWSER)
         --rebuild (env REBUILD=1) forces the widget build.
`manual_tests.chat_widget` is the same start and stays as an alias.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist" / "voicebot-widget" / "main.js"
INDEX_DIR = Path(os.environ.get("SEARCH_INDEX_DIR", ROOT / ".search_index"))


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


def has_index() -> bool:
    return INDEX_DIR.is_dir() and any(INDEX_DIR.iterdir())


def build_index() -> None:
    print("Search index missing: building it (downloads bge-m3, ~2.3 GB, once) ...", flush=True)
    result = subprocess.run([sys.executable, "-m", "src.retrieval", "build"], cwd=ROOT, check=False)
    if result.returncode != 0:
        print("Index build failed: the bot starts anyway and uses the full context (slower).", file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m src.start", description="Build what is missing and start the voicebot.")
    p.add_argument("--port", default=os.environ.get("PORT", "8000"))
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--no-browser", action="store_true", default=bool(os.environ.get("NO_BROWSER")))
    p.add_argument("--rebuild", action="store_true", help="force the widget build")
    args = p.parse_args(argv)
    if args.rebuild:
        os.environ["REBUILD"] = "1"

    if not (ROOT / ".env").exists():
        print("Note: no .env found: answers need LLM_* (copy .env.example).", file=sys.stderr)
    if needs_build():
        build()
    if not has_index():
        build_index()

    url = f"http://{args.host}:{args.port}/widget/"
    print(f"Voicebot: {url}  (models load first, Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    cmd = [sys.executable, "-m", "uvicorn", "src.api.main:app", "--host", args.host, "--port", str(args.port)]
    try:
        subprocess.run(cmd, cwd=ROOT, check=False)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
