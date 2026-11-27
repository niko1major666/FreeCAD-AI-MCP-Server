"""Configuration and state-file discovery tests."""
from __future__ import annotations

import json

from freecad_ai_mcp.config import BridgeConfig


def test_default_backend_is_headless(monkeypatch, tmp_path):
    missing = tmp_path / "missing.json"
    monkeypatch.setenv("FREECAD_MCP_STATE_FILE", str(missing))
    for name in (
        "FREECAD_MCP_BACKEND",
        "FREECAD_MCP_HOST",
        "FREECAD_MCP_PORT",
        "FREECAD_MCP_TOKEN",
        "FREECAD_MCP_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)
    config = BridgeConfig.load()
    assert config.backend == "headless"
    assert config.state_file is None
    assert config.token == ""


def test_reads_state_file(monkeypatch, tmp_path):
    state = tmp_path / "bridge.json"
    state.write_text(
        json.dumps(
            {
                "protocol": 1,
                "backend": "gui",
                "host": "127.0.0.1",
                "port": 9876,
                "token": "secret",
                "pid": 42,
                "freecad_version": "1.0.0",
                "gui": True,
                "assembly_available": True,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("FREECAD_MCP_STATE_FILE", str(state))
    for name in (
        "FREECAD_MCP_BACKEND",
        "FREECAD_MCP_HOST",
        "FREECAD_MCP_PORT",
        "FREECAD_MCP_TOKEN",
        "FREECAD_MCP_TIMEOUT",
    ):
        monkeypatch.delenv(name, raising=False)
    config = BridgeConfig.load()
    assert config.backend == "gui"
    assert config.port == 9876
    assert config.token == "secret"
    assert config.gui is True
    assert config.assembly_available is True
    assert config.pid == 42


def test_env_overrides_state(monkeypatch, tmp_path):
    state = tmp_path / "bridge.json"
    state.write_text(json.dumps({"backend": "gui", "port": 9876, "token": "state-token"}), encoding="utf-8")
    monkeypatch.setenv("FREECAD_MCP_STATE_FILE", str(state))
    monkeypatch.setenv("FREECAD_MCP_BACKEND", "headless")
    monkeypatch.setenv("FREECAD_MCP_PORT", "5555")
    monkeypatch.setenv("FREECAD_MCP_TOKEN", "env-token")
    config = BridgeConfig.load()
    assert config.backend == "headless"
    assert config.port == 5555
    assert config.token == "env-token"
