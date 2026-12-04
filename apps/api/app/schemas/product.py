"""Pydantic schemas for the Shoption product catalog endpoint."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProductItem(BaseModel):
    """Canonical product entry exposed for UI dropdowns and filter controls."""

    id: str = Field(..., description="Stable product identifier slug.")
    canonical_name: str = Field(..., description="Canonical product display name.")
    category: str = Field(..., description="Catalog product family.")
    aliases: list[str] = Field(default_factory=list, description="Recognized multilingual aliases.")


class ProductListResponse(BaseModel):
    """Response payload for GET /api/v1/products."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "products": [
                    {
                        "id": "gbru",
                        "canonical_name": "GBRU",
                        "category": "Biogas & Renewable",
                        "aliases": ["Gobar Gas", "GBRU Unit"],
                    }
                ]
            }
        }
    )

    products: list[ProductItem]
