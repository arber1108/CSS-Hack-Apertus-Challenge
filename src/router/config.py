"""Router configuration. Everything comes from environment variables (or `.env`).

| Variable | Default | Meaning |
|---|---|---|
| `LLM_BASE_URL` | required | OpenAI-compatible endpoint (shared with the rest of the app) |
| `LLM_API_KEY` | required to call | Team key |
| `ROUTER_MODEL` | `LLM_NAME_FAST` | Router model. Set `apertus-v1-5-70b` to switch, no code change |
| `ROUTER_MIN_CONFIDENCE` | `0.6` | Probability of the top label below which the router asks back |
| `ROUTER_MIN_MARGIN` | `0.3` | Gap between the top two labels below which the router asks back |
| `ROUTER_TIMEOUT_S` | `20` | HTTP timeout of one router call |
| `ROUTER_HISTORY_TURNS` | `6` | How many previous turns are shown to the router |
| `ROUTER_RECOMMENDATION_RULES` | `true` | Deterministic pre-check for recommendation requests (src/router/recommendation.py) |
| `ROUTER_MEDICAL_RULES` | `true` | Deterministic medical pre-check before the model (src/router/medical.py) |
| `ROUTER_EXPLAIN` | `false` | Add a one-sentence reason (second model call, extra latency). Per request: `explain=` |
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

from src.router.errors import RouterError


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


@dataclass(frozen=True)
class RouterConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    min_confidence: float = 0.6
    min_margin: float = 0.3
    timeout_s: float = 20.0
    history_turns: int = 6
    explain: bool = False
    medical_rules: bool = True
    recommendation_rules: bool = True
    input_rules: bool = True

    @classmethod
    def from_env(cls) -> RouterConfig:
        try:  # optional: pick up .env in development
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:  # pragma: no cover
            pass
        env = os.environ
        # No defaults for endpoint and model (arc42 §8.7): a default would hide a broken setup.
        base_url = env.get("LLM_BASE_URL", "").strip()
        model = env.get("ROUTER_MODEL", "").strip() or env.get("LLM_NAME_FAST", "").strip()
        if not base_url:
            raise RouterError("LLM_BASE_URL is not set (see docs/setup-inference.md)")
        if not model:
            raise RouterError("ROUTER_MODEL (or LLM_NAME_FAST) is not set")
        return cls(
            base_url=base_url,
            api_key=env.get("LLM_API_KEY", "").strip(),
            model=model,
            min_confidence=_float("ROUTER_MIN_CONFIDENCE", cls.min_confidence),
            min_margin=_float("ROUTER_MIN_MARGIN", cls.min_margin),
            timeout_s=_float("ROUTER_TIMEOUT_S", cls.timeout_s),
            history_turns=int(_float("ROUTER_HISTORY_TURNS", cls.history_turns)),
            recommendation_rules=env.get("ROUTER_RECOMMENDATION_RULES", "true").strip().lower() not in ("0", "false", "no", "off"),
            input_rules=env.get("ROUTER_INPUT_RULES", "true").strip().lower() not in ("0", "false", "no", "off"),
            medical_rules=env.get("ROUTER_MEDICAL_RULES", "true").strip().lower() not in ("0", "false", "no", "off"),
            explain=env.get("ROUTER_EXPLAIN", "").strip().lower() in ("1", "true", "yes", "on"),
        )

    def with_model(self, model: str) -> RouterConfig:
        return replace(self, model=model)
