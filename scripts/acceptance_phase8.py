"""Phase 8 usability acceptance: MCP Prompts and guidance Resources over stdio.

No FreeCAD bridge is required for this check.

    .\\.venv\\Scripts\\python.exe scripts\\acceptance_phase8.py

Expected final line: PHASE_8_USABILITY_OK
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]


def _text(messages) -> str:
    parts = []
    for message in messages:
        content = getattr(message, "content", None)
        if content is None and isinstance(message, dict):
            content = message.get("content")
        parts.append(str(content))
    return "\n".join(parts)


async def verify() -> None:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    env = os.environ.copy()
    env.pop("FREECAD_MCP_STATE_FILE", None)
    env.pop("FREECAD_MCP_BACKEND", None)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "freecad_ai_mcp"],
        env=env,
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {"model_create", "model_modify", "assembly_create", "drawing_create"} <= tools

            prompts = await session.list_prompts()
            names = {prompt.name for prompt in prompts.prompts}
            expected = {
                "model_plate",
                "modify_part",
                "assembly_bracket",
                "drawing_part",
                "natural_language_demo",
            }
            assert expected <= names, names

            model_prompt = await session.get_prompt(
                "model_plate",
                {"length": "120", "width": "80", "height": "15", "hole_diameter": "10"},
            )
            text = _text(model_prompt.messages)
            assert "schema://feature" in text and "model_create" in text, text
            assert "120" in text and "10" in text, text

            drawing_prompt = await session.get_prompt("drawing_part", {"format": "pdf"})
            drawing_text = _text(drawing_prompt.messages)
            assert "schema://drawing" in drawing_text and "GUI_REQUIRED" in drawing_text, drawing_text

            resources = await session.list_resources()
            uris = {str(resource.uri) for resource in resources.resources}
            assert {"docs://error-codes", "examples://readme", "examples://specs"} <= uris, uris

            errors = await session.read_resource("docs://error-codes")
            error_text = getattr(errors.contents[0], "text", "") or str(errors.contents[0])
            assert "GUI_REQUIRED" in error_text, error_text

            specs = await session.read_resource("examples://specs")
            spec_text = getattr(specs.contents[0], "text", "") or str(specs.contents[0])
            payload = json.loads(spec_text)
            assert {"plate", "assembly", "drawing", "bushing"} <= set(payload), payload.keys()

            print("PHASE_8_USABILITY_OK")


def main() -> int:
    asyncio.run(verify())
    return 0


if __name__ == "__main__":
    sys.exit(main())
