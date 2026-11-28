"""JSON Schema validation for AssemblySpec documents.

The schema lives in ``docs/schemas/assembly_spec.json`` (repository) and is shipped
as ``resources_data/assembly_spec.json`` for installed packages. Validation never
imports FreeCAD. This module deliberately does not touch :mod:`schema` (FeatureSpec).
"""
from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources as importlib_resources
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

SCHEMA_ID = "schema://assembly"
SCHEMA_FILE = "assembly_spec.json"


def _repo_root() -> Path:
    # src/freecad_ai_mcp/compiler/assembly_schema.py -> repository root
    return Path(__file__).resolve().parents[3]


def _candidates() -> list[Path]:
    root = _repo_root()
    return [root / "docs" / "schemas" / SCHEMA_FILE, Path.cwd() / "docs" / "schemas" / SCHEMA_FILE]


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    """Load the AssemblySpec JSON Schema from the repository or the package."""
    for path in _candidates():
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    try:
        text = importlib_resources.files("freecad_ai_mcp").joinpath("resources_data", SCHEMA_FILE).read_text(
            encoding="utf-8"
        )
    except Exception as exc:  # pragma: no cover - packaging error
        raise RuntimeError(f"AssemblySpec schema not found (docs/schemas/{SCHEMA_FILE})") from exc
    return json.loads(text)


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    return Draft202012Validator(load_schema())


def _format_path(error) -> str:
    parts = [str(item) for item in error.absolute_path]
    return "/".join(parts) if parts else "<root>"


def validate_assembly_spec(spec: Any) -> list[str]:
    """Return a list of human readable schema errors; an empty list means valid."""
    checker = validator()
    errors: list[str] = []
    for error in sorted(checker.iter_errors(spec), key=lambda item: list(item.absolute_path)):
        errors.append(f"{_format_path(error)}: {error.message}")
    return errors
