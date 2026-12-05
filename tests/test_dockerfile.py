"""Dockerfile guards (fix: Docker answers failed with PermissionError on 0600 knowledge files)."""

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).parents[1] / "Dockerfile").read_text(encoding="utf-8")


def test_src_is_copied_world_readable():
    # The container runs as UID 10001 but files are owned by root: a 0600 file from the build
    # context would be unreadable. COPY must set the mode explicitly.
    line = next(l for l in DOCKERFILE.splitlines() if re.match(r"COPY .*\bsrc \./src", l))
    assert "--chmod=" in line and "go=rX" in line
