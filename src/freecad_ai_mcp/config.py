"""Bridge discovery and configuration."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from .bridge.protocol import DEFAULT_HOST, DEFAULT_PORT, DEFAULT_TIMEOUT

STATE_DIR_NAME = "FreeCADMCPBridge"
STATE_FILE = "bridge.json"


def default_state_dirs() -> list[Path]:
    candidates: list[Path] = []
    env_dir = os.environ.get("FREECAD_MCP_STATE_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            candidates.append(Path(appdata) / "FreeCAD" / STATE_DIR_NAME)
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "FreeCAD" / STATE_DIR_NAME)
    elif sys.platform == "darwin":
        candidates.append(Path.home() / "Library" / "Preferences" / "FreeCAD" / STATE_DIR_NAME)
        candidates.append(Path.home() / ".FreeCAD" / STATE_DIR_NAME)
    else:
        candidates.append(Path.home() / ".config" / "FreeCAD" / STATE_DIR_NAME)
        candidates.append(Path.home() / ".FreeCAD" / STATE_DIR_NAME)
        candidates.append(Path.home() / ".local" / "share" / "FreeCAD" / STATE_DIR_NAME)
    return candidates


def find_state_file() -> Path | None:
    explicit = os.environ.get("FREECAD_MCP_STATE_FILE")
    if explicit:
        path = Path(explicit)
        return path if path.exists() else None
    for directory in default_state_dirs():
        path = directory / STATE_FILE
        if path.exists():
            return path
    return None


def _safe_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass
class BridgeConfig:
    backend: str = "headless"
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    token: str = ""
    timeout: float = DEFAULT_TIMEOUT
    state_file: str | None = None
    freecad_version: str | None = None
    gui: bool | None = None
    assembly_available: bool | None = None
    pid: int | None = None

    @classmethod
    def load(cls) -> "BridgeConfig":
        state: dict = {}
        state_file = find_state_file()
        if state_file is not None:
            try:
                state = json.loads(state_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
        backend = os.environ.get("FREECAD_MCP_BACKEND") or str(state.get("backend") or "headless")
        if backend not in ("headless", "gui"):
            backend = "headless"
        return cls(
            backend=backend,
            host=os.environ.get("FREECAD_MCP_HOST") or str(state.get("host") or DEFAULT_HOST),
            port=_safe_int(os.environ.get("FREECAD_MCP_PORT") or state.get("port"), DEFAULT_PORT),
            token=os.environ.get("FREECAD_MCP_TOKEN") or str(state.get("token") or ""),
            timeout=_safe_float(os.environ.get("FREECAD_MCP_TIMEOUT"), DEFAULT_TIMEOUT),
            state_file=str(state_file) if state_file is not None else None,
            freecad_version=state.get("freecad_version"),
            gui=state.get("gui"),
            assembly_available=state.get("assembly_available"),
            pid=_safe_int(state.get("pid"), 0) or None,
        )

    def public(self) -> dict:
        return {
            "backend": self.backend,
            "host": self.host,
            "port": self.port,
            "timeout": self.timeout,
            "state_file": self.state_file,
            "freecad_version": self.freecad_version,
            "gui": self.gui,
            "assembly_available": self.assembly_available,
            "pid": self.pid,
            "token_configured": bool(self.token),
        }
