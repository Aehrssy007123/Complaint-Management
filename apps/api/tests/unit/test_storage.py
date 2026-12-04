"""Unit tests for Local and S3 storage adapters and provider factory."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from app.adapters.storage import (
    LocalStorageAdapter,
    S3StorageAdapter,
    StorageError,
    create_storage_adapter,
)
from app.core.config import Settings


def test_local_storage_roundtrip_range_and_traversal_guard(tmp_path: Path) -> None:
    """LocalStorageAdapter supports save, read, ranged read, delete, and blocks traversal."""
    adapter = LocalStorageAdapter(str(tmp_path))
    saved_key = adapter.save("complaints/test-1.enc", b"0123456789abcdef")

    assert saved_key == "complaints/test-1.enc"
    assert adapter.exists(saved_key) is True
    assert adapter.read(saved_key) == b"0123456789abcdef"
    assert adapter.read_range(saved_key, 4, 6) == b"456789"

    adapter.delete(saved_key)
    assert adapter.exists(saved_key) is False

    with pytest.raises(StorageError, match="traversal"):
        adapter.save("../../outside.enc", b"bad")


def test_s3_storage_adapter_sigv4_operations() -> None:
    """S3StorageAdapter signs requests and handles PUT, GET, Range GET, HEAD, and DELETE."""
    store: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("authorization", "").startswith("AWS4-HMAC-SHA256")
        key = request.url.path.lstrip("/")
        if request.method == "PUT":
            store[key] = request.content
            return httpx.Response(200)
        if request.method == "GET":
            data = store.get(key)
            if data is None:
                return httpx.Response(404)
            range_header = request.headers.get("range")
            if range_header and range_header.startswith("bytes="):
                start_s, end_s = range_header.removeprefix("bytes=").split("-")
                return httpx.Response(206, content=data[int(start_s) : int(end_s) + 1])
            return httpx.Response(200, content=data)
        if request.method == "HEAD":
            return httpx.Response(200 if key in store else 404)
        if request.method == "DELETE":
            store.pop(key, None)
            return httpx.Response(204)
        return httpx.Response(405)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = S3StorageAdapter(
        bucket="shoption-bucket",
        region="ap-south-1",
        access_key_id="AKIA_TEST",
        secret_access_key="SECRET_TEST",
        endpoint_url="https://s3.local",
        client=client,
    )

    key = adapter.save("complaints/c1.enc", b"abcdefghij")
    assert adapter.exists(key) is True
    assert adapter.read(key) == b"abcdefghij"
    assert adapter.read_range(key, 2, 4) == b"cdef"
    adapter.delete(key)
    assert adapter.exists(key) is False


def test_storage_factory_selects_from_settings(tmp_path: Path) -> None:
    """Factory switches between local and s3 based purely on STORAGE_BACKEND."""
    base = {
        "DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/db",
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET": "test-jwt-secret-at-least-32-chars-long",
        "ADMIN_SEED_EMAIL": "admin@shoption.in",
        "ADMIN_SEED_PASSWORD": "strongpassword123",
        "DATA_ENCRYPTION_KEYS": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "AUDIO_ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "LLM_MODEL": "claude-3-5-sonnet-latest",
        "ANTHROPIC_API_KEY": "sk-ant-test",
    }
    local_settings = Settings(
        _env_file=None,
        STORAGE_BACKEND="local",
        STORAGE_PATH=str(tmp_path),
        **base,  # type: ignore[arg-type]
    )
    assert isinstance(create_storage_adapter(local_settings), LocalStorageAdapter)

    s3_settings = Settings(
        _env_file=None,
        STORAGE_BACKEND="s3",
        S3_BUCKET="my-bucket",
        S3_REGION="ap-south-1",
        **base,  # type: ignore[arg-type]
    )
    assert isinstance(create_storage_adapter(s3_settings), S3StorageAdapter)
