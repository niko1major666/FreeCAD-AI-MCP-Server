"""MCP prompts and guidance resources."""
from __future__ import annotations

import asyncio
import json

from freecad_ai_mcp.server import create_server


class FakeBridge:
    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        return {"ok": True, "objects_created": [], "objects_modified": [], "warnings": [], "method": method}


def _text(messages) -> str:
    parts = []
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else getattr(message, "content", "")
        parts.append(str(content))
    return "\n".join(parts)


def test_prompts_are_registered():
    mcp = create_server(FakeBridge())
    prompts = asyncio.run(mcp.list_prompts())
    names = {prompt.name for prompt in prompts}
    assert {
        "model_plate",
        "modify_part",
        "assembly_bracket",
        "drawing_part",
        "drawing_to_3d",
        "natural_language_demo",
    } <= names


def test_model_prompt_renders_arguments_and_schema_reference():
    mcp = create_server(FakeBridge())
    result = asyncio.run(
        mcp.get_prompt(
            "model_plate",
            {"length": 120, "width": 80, "height": 15, "hole_diameter": 10},
        )
    )
    text = _text(result.messages)
    assert "schema://feature" in text
    assert "120" in text and "80" in text and "15" in text
    assert "model_create" in text
    assert "Face6" not in text


def test_drawing_prompt_documents_gui_requirement():
    mcp = create_server(FakeBridge())
    result = asyncio.run(mcp.get_prompt("drawing_part", {"source": "plate", "format": "pdf"}))
    text = _text(result.messages)
    assert "schema://drawing" in text
    assert "GUI_REQUIRED" in text
    assert "partial" in text


def test_drawing_to_3d_prompt_requires_preview_and_dry_run():
    mcp = create_server(FakeBridge())
    result = asyncio.run(mcp.get_prompt("drawing_to_3d", {"path": "C:/tmp/plate.dxf", "height": 12}))
    text = _text(result.messages)
    assert "docs://drawing-import" in text
    assert "drawing_analyze" in text
    assert "dry_run=true" in text
    assert "12" in text


def test_guidance_resources_are_readable():
    mcp = create_server(FakeBridge())
    resources = asyncio.run(mcp.list_resources())
    uris = {str(resource.uri) for resource in resources}
    assert {"docs://error-codes", "examples://readme", "examples://specs"} <= uris

    errors = asyncio.run(mcp.read_resource("docs://error-codes"))
    assert "GUI_REQUIRED" in errors[0].content
    examples = asyncio.run(mcp.read_resource("examples://readme"))
    assert "自然语言" in examples[0].content
    specs = asyncio.run(mcp.read_resource("examples://specs"))
    payload = json.loads(specs[0].content)
    assert {"plate", "assembly", "drawing", "bushing", "boolean_fuse", "loft", "plate_two_holes"} <= set(payload)
