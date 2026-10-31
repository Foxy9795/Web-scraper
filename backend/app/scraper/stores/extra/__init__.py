"""Hand-made parsers for stores that the shared pipeline (JSON-LD, embedded state, generic markup) cannot read by itself.

Every module in this package is one store (or one platform family):

    DOMAINS = ("example.com", "example.in")          # the exact domains it serves (no www.)
    class Parser(BaseStoreParser): ...                # same contract as stores/selector_table.py: fill `data` from the page, never invent a value

They are found and registered automatically (`register_all`, called from `stores/__init__.py`): add a file here, a saved page in `tests/store_fixtures/<domain>/`, and a test, and the
store is served. Create the three together with `python scripts/new_store_scaffold.py <domain>`; rules and the checklist are in docs/ANTIGRAVITY_STORE_SCRAPERS.md.
"""
import importlib
import logging
import pkgutil
from typing import Dict, Type

logger = logging.getLogger("pricehound.stores.extra")


def register_all(registry: Dict[str, Type]) -> int:
    added = 0
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"{__name__}.{info.name}")
            parser = getattr(mod, "Parser", None)
            for domain in getattr(mod, "DOMAINS", ()):
                if parser is not None:
                    registry[domain.lower().removeprefix("www.")] = parser
                    added += 1
        except Exception:      # one broken store module must never take the others down
            logger.warning("store module %s could not be loaded", info.name, exc_info=True)
    return added
