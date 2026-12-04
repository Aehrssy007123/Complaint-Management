"""Shoption product catalog loader and canonical product name normalizer."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\u0900-\u097f]+")


def _resolve_catalog_path() -> Path:
    """Locate `catalog/products.yaml` locally or inside Docker (`/app/catalog/products.yaml`)."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "catalog" / "products.yaml"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("catalog/products.yaml could not be located.")


def _normalize_token(text: str) -> str:
    return _NON_ALNUM_RE.sub(" ", text.strip().lower()).strip()


@dataclass(frozen=True)
class CatalogProduct:
    """Single canonical product entry from `catalog/products.yaml`."""

    id: str
    canonical_name: str
    category: str
    aliases: tuple[str, ...]


class ProductCatalog:
    """Loads Shoption products and normalizes LLM-extracted product strings."""

    def __init__(self, products: list[CatalogProduct]) -> None:
        self._products = products
        self._exact_lookup: dict[str, str] = {}
        self._phrase_entries: list[tuple[str, str]] = []

        for prod in products:
            candidates = [prod.id, prod.canonical_name, *prod.aliases]
            for raw in candidates:
                norm = _normalize_token(raw)
                if norm:
                    self._exact_lookup[norm] = prod.canonical_name
                    self._phrase_entries.append((norm, prod.canonical_name))

        # Sort longer phrases first so specific products win over shorter substrings.
        self._phrase_entries.sort(key=lambda pair: len(pair[0]), reverse=True)

    @property
    def products(self) -> list[CatalogProduct]:
        """Return all catalog products."""
        return list(self._products)

    def normalize(self, raw_product: str | None) -> str:
        """Map an extracted product name/alias to canonical_name or `'Unknown'`."""
        if not raw_product:
            return "Unknown"
        norm = _normalize_token(raw_product)
        if not norm or norm in {"unknown", "none", "n a", "na", "not specified", "other"}:
            return "Unknown"

        if norm in self._exact_lookup:
            return self._exact_lookup[norm]

        # Word-boundary / phrase match for outputs like "Shoption GBRU 5kW Unit"
        padded = f" {norm} "
        for alias_norm, canonical in self._phrase_entries:
            if f" {alias_norm} " in padded:
                return canonical

        return "Unknown"

    def format_for_prompt(self) -> str:
        """Render the catalog into concise lines for LLM prompt grounding."""
        lines: list[str] = []
        for prod in self._products:
            aliases = ", ".join(prod.aliases)
            lines.append(f"- `{prod.canonical_name}` ({prod.category}) — aliases: {aliases}")
        return "\n".join(lines)


@lru_cache(maxsize=1)
def get_product_catalog(catalog_path: str | None = None) -> ProductCatalog:
    """Load and parse `catalog/products.yaml` into a cached ProductCatalog."""
    path = Path(catalog_path) if catalog_path else _resolve_catalog_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw_items = data.get("products", []) or []
    products = [
        CatalogProduct(
            id=str(item["id"]),
            canonical_name=str(item["canonical_name"]),
            category=str(item.get("category", "")),
            aliases=tuple(str(a) for a in (item.get("aliases") or [])),
        )
        for item in raw_items
    ]
    return ProductCatalog(products)
