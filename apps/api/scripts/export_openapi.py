"""Export the FastAPI OpenAPI schema to `docs/api/openapi.json`."""

from __future__ import annotations

import json
import os
from pathlib import Path


def _ensure_fallback_env(repo_root: Path) -> None:
    """Populate dummy values from `.env.example` only if `.env` is absent during offline export."""
    if (repo_root / ".env").is_file():
        return
    example_file = repo_root / ".env.example"
    for raw_line in example_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def export_openapi() -> Path:
    """Build the FastAPI OpenAPI spec and write formatted JSON to docs/api/openapi.json."""
    repo_root = Path(__file__).resolve().parents[3]
    _ensure_fallback_env(repo_root)

    from app.core.config import Settings
    from app.main import create_app

    env_file = repo_root / ".env"
    if not env_file.is_file():
        env_file = repo_root / ".env.example"

    settings = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    app = create_app(settings_override=settings)
    schema = app.openapi()

    output_path = repo_root / "docs" / "api" / "openapi.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return output_path


if __name__ == "__main__":
    written = export_openapi()
    print(f"Exported OpenAPI schema to {written}")
