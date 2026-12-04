"""Common API response schemas: health, pagination, and error envelopes."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Structured error payload returned by all error responses."""

    code: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Safe human-readable error description.")


class ErrorResponse(BaseModel):
    """Standard API error envelope."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": {
                    "code": "validation_error",
                    "message": "Invalid request parameters.",
                }
            }
        }
    )

    error: ErrorDetail


class PaginationMeta(BaseModel):
    """Standard pagination metadata for list endpoints."""

    page: int = Field(..., ge=1, description="Current 1-based page number.")
    page_size: int = Field(..., ge=1, le=100, description="Number of items per page.")
    total: int = Field(..., ge=0, description="Total matching items.")
    total_pages: int = Field(..., ge=0, description="Total available pages.")


class HealthResponse(BaseModel):
    """Service liveness and configuration summary response."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "ok",
                "service": "shoption-complaint-api",
                "version": "0.1.0",
                "environment": "local",
                "timestamp": "2026-12-04T17:30:00Z",
            }
        }
    )

    status: Literal["ok"] = Field(..., description="Service health state.")
    service: str = Field(..., description="Service identifier.")
    version: str = Field(..., description="API semantic version.")
    environment: str = Field(..., description="Active APP_ENV value.")
    timestamp: datetime = Field(..., description="UTC timestamp of the health check.")
