"""Product catalog router exposing canonical Shoption products."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.product import ProductItem, ProductListResponse
from app.services.product_catalog import get_product_catalog

router = APIRouter(prefix="/products", tags=["products"])


@router.get(
    "",
    response_model=ProductListResponse,
    summary="List canonical Shoption products",
    description="Returns normalized product definitions from `catalog/products.yaml`.",
)
def list_products() -> ProductListResponse:
    """Return canonical product entries for filtering and admin correction dropdowns."""
    catalog = get_product_catalog()
    return ProductListResponse(
        products=[
            ProductItem(
                id=prod.id,
                canonical_name=prod.canonical_name,
                category=prod.category,
                aliases=list(prod.aliases),
            )
            for prod in catalog.products
        ]
    )
