"""Protocol framing tests."""
from __future__ import annotations

import pytest

from freecad_ai_mcp.protocol import BridgeError, decode_message, encode_message


def test_encode_decode_roundtrip():
    payload = {"jsonrpc": "2.0", "id": 1, "method": "system.ping", "params": {}}
    line = encode_message(payload)
    assert line.endswith(b"\n")
    assert decode_message(line) == payload


def test_unicode_roundtrip():
    payload = {"jsonrpc": "2.0", "id": "x", "result": {"label": "操作层"}}
    assert decode_message(encode_message(payload)) == payload


def test_invalid_json_raises():
    with pytest.raises(Exception):
        decode_message(b"not-json")


def test_bridge_error_fields():
    error = BridgeError(-32000, "boom", {"detail": 1})
    assert error.code == -32000
    assert error.message == "boom"
    assert error.data == {"detail": 1}
    assert str(error) == "boom"
