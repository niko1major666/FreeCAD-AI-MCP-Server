"""Persist bridge connection details so the MCP server can find FreeCAD."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_DIR_NAME = "FreeCADAIMCP"
STATE_FILE = "bridge.json"


def state_dir() -> Path:
    try:
        import FreeCAD  # type: ignore

        base = Path(FreeCAD.getUserAppDataDir())
    except Exception:
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "FreeCAD"
    path = base / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_path() -> Path:
    return state_dir() / STATE_FILE


def write_state(info: dict[str, Any]) -> Path:
    path = state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_state() -> dict[str, Any] | None:
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def remove_state() -> None:
    try:
        state_path().unlink()
    except OSError:
        pass
