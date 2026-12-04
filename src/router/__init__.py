"""Apertus router: sorts a customer turn into answer | clarify | decline | emergency.

Integration: `from src.router import route` (Python) or the HTTP endpoint from
`src.router.api` (`POST /api/route`, for the Java backend). See docs/router.md.
"""

from src.router.config import RouterConfig
from src.router.core import LABELS, RouterError, RouterResult, route

__all__ = ["LABELS", "RouterConfig", "RouterError", "RouterResult", "route"]
