"""
Core VGC analysis logic and Pokemon processing.

Exports load lazily (PEP 562), so `import core.scraper` never pulls in core.analyzer and google.genai.
"""

import importlib

_EXPORTS = {
    "GeminiVGCAnalyzer": ".analyzer",
    "ArticleScraper": ".scraper",
    "PokemonValidator": ".pokemon_validator",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name in _EXPORTS:
        return getattr(importlib.import_module(_EXPORTS[name], __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
