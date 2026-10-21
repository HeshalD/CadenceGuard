"""A2 Water Quality component (owner: Heshal)."""
# RULES (do not remove):
#  1. Components must not import from each other. Shared code goes in app/shared/.
#  2. B reads A1/A2 data from InfluxDB, and C reads B's output. They never call
#     each other directly.
#  3. Each component exposes only `router` as its public entry point.

from .router import router

__all__ = ["router"]
