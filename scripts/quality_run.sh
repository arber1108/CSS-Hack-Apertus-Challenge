#!/usr/bin/env bash
# End-to-end quality run (CSS-123): every eval once against the real bot, retrieval on.
#
#   scripts/quality_run.sh [out-dir]
#
# Needs `.env` with the Apertus gateway (LLM_BASE_URL, LLM_API_KEY; never commit the key) and a built
# search index (`uv run --group search python -m src.retrieval build`). Starts its own backend on
# port 8000 for the smoke script and stops it at the end. Each step writes its console output and,
# where the tool has --out, its JSON to the output folder; a failing step does not stop the others.
# The summary at the end lists the exit code of each step. Results go into docs/eval.md by hand.
set -u
OUT="${1:-quality-run-$(date +%Y%m%d-%H%M)}"
mkdir -p "$OUT"
export RETRIEVAL=on
declare -a SUMMARY=()

step() {  # step <name> <command...>
  local name="$1"; shift
  echo "=== $name: $*"
  "$@" 2>&1 | tee "$OUT/$name.txt"
  local code=${PIPESTATUS[0]}
  SUMMARY+=("$name exit=$code")
}

echo "commit $(git rev-parse --short HEAD)" | tee "$OUT/commit.txt"
step pytest uv run pytest -q
step css_gate uv run python -m src.testset_router
step retrieval_check uv run --group search python -m src.retrieval check
step guardrail_eval uv run --group search python -m src.guardrail_eval \
  --pipeline src.answer:respond_for_eval --out "$OUT/guardrail_eval.json"
step answer_eval uv run --group search python -m src.answer_eval --out "$OUT/answer_eval.json"
step audio_eval uv run --group search python -m src.audio_eval --out "$OUT/audio_eval.json"

echo "=== starting the backend for the smoke script"
uv run --group search uvicorn src.api.main:app --port 8000 >"$OUT/backend.log" 2>&1 &
BACKEND=$!
trap 'kill $BACKEND 2>/dev/null' EXIT
for _ in $(seq 1 120); do
  curl -sf http://localhost:8000/health >/dev/null 2>&1 && break
  sleep 1
done
step smoke uv run python scripts/smoke_test.py --url http://localhost:8000 --markdown --out "$OUT/smoke.json"
step links uv run python scripts/smoke_test.py --links

echo
echo "=== summary ($OUT)"
printf '%s\n' "${SUMMARY[@]}" | tee "$OUT/summary.txt"
