"""Bridge state file (host/port/token) shared by GUI and headless modes."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

STATE_DIR_NAME = "FreeCADMCPBridge"
STATE_FILE = "bridge.json"


def state_dir() -> Path:
    explicit = os.environ.get("FREECAD_MCP_STATE_DIR")
    if explicit:
        path = Path(explicit)
    else:
        try:
            import FreeCAD  # type: ignore

            path = Path(FreeCAD.getUserAppDataDir()) / STATE_DIR_NAME
        except Exception:
            path = Path(os.environ.get("APPDATA", str(Path.home()))) / "FreeCAD" / STATE_DIR_NAME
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


def remove_state() -> None:
    try:
        state_path().unlink()
    except OSError:
        pass
