#!/usr/bin/env bash
# Start the image with the same hardening as compose.yaml, wait for GET /health to report
# status "ok" (the STT model loads in up to 120 s), check it runs as non-root, then stop it.
# No LLM_* values and no transcription: the CI runner is CPU-only.
#   .github/smoke-test.sh css-voicebot:ci
set -euo pipefail
image="$1"
name="smoke-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

docker run -d --name "$name" -p 127.0.0.1:8000:8000 \
  --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true "$image" >/dev/null

uid=$(docker exec "$name" id -u)
[ "$uid" != 0 ] || { echo "container runs as root"; exit 1; }

for _ in $(seq 1 60); do
  if body=$(curl -fsS http://127.0.0.1:8000/health 2>/dev/null) \
     && python3 -c 'import json,sys; sys.exit(json.loads(sys.argv[1])["status"] != "ok")' "$body"; then
    echo "healthy after start, uid $uid: $body"
    exit 0
  fi
  if [ "$(docker inspect -f '{{.State.Running}}' "$name")" != true ]; then
    echo "container exited"; docker logs "$name"; exit 1
  fi
  sleep 2
done
echo "not healthy after 120 s"; docker logs "$name"; exit 1
