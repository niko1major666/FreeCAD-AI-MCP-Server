"""Phase 16 PDF vector import tests (no FreeCAD)."""
from __future__ import annotations

import asyncio
import json

import pytest
from mcp.shared.exceptions import MCPError

from freecad_ai_mcp.compiler.plan import compile_spec
from freecad_ai_mcp.dxf_import import DxfImportError, build_feature_spec
from freecad_ai_mcp.pdf_import import analyze_pdf
from freecad_ai_mcp.server import create_server

MM = 72.0 / 25.4


def make_pdf(path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=100 * MM, height=60 * MM)
    page.draw_rect(pymupdf.Rect(0, 0, 100 * MM, 60 * MM), color=(0, 0, 0), width=1)
    page.draw_circle((30 * MM, 30 * MM), 5 * MM, color=(0, 0, 0), width=1)
    doc.save(path)
    doc.close()
    return path


def test_pdf_vector_outer_and_circle(tmp_path):
    path = make_pdf(tmp_path / "plate.pdf")
    analysis = analyze_pdf(path)
    assert analysis.units == "mm"
    assert len(analysis.profiles) == 1
    assert len(analysis.holes) == 1
    xmin, xmax, ymin, ymax = analysis.bbox
    assert abs((xmax - xmin) - 100) < 0.01
    assert abs((ymax - ymin) - 60) < 0.01
    spec = build_feature_spec(analysis, height=10)
    assert spec["sketches"][1]["geometry"][0]["kind"] == "line"
    compile_spec(spec)


def test_pdf_page_and_scan_errors(tmp_path):
    path = make_pdf(tmp_path / "plate.pdf")
    with pytest.raises(DxfImportError) as exc:
        analyze_pdf(path, page=2)
    assert exc.value.code == "PDF_PAGE_NOT_FOUND"

    import pymupdf

    scanned = tmp_path / "scan.pdf"
    doc = pymupdf.open()
    doc.new_page(width=100, height=60)
    doc.save(scanned)
    doc.close()
    with pytest.raises(DxfImportError) as exc:
        analyze_pdf(scanned)
    assert exc.value.code == "PDF_NO_VECTOR_GEOMETRY"


def test_pdf_color_filter(tmp_path):
    import pymupdf

    path = tmp_path / "colored.pdf"
    mm = 72.0 / 25.4
    doc = pymupdf.open()
    page = doc.new_page(width=100 * mm, height=60 * mm)
    page.draw_rect(pymupdf.Rect(0, 0, 100 * mm, 60 * mm), color=(0, 0, 0), width=1)
    page.draw_rect(pymupdf.Rect(10 * mm, 10 * mm, 20 * mm, 20 * mm), color=(0.5, 0.5, 0.5), width=0.5)
    doc.save(path)
    doc.close()

    black = analyze_pdf(path, color="000000")
    assert len(black.profiles) == 1
    with pytest.raises(DxfImportError) as exc:
        analyze_pdf(path, color="ffffff")
    assert exc.value.code == "PDF_NO_MATCHING_GEOMETRY"


def test_pdf_clip_selects_one_part(tmp_path):
    import pymupdf

    path = tmp_path / "two_parts.pdf"
    mm = 72.0 / 25.4
    doc = pymupdf.open()
    page = doc.new_page(width=100 * mm, height=60 * mm)
    page.draw_rect(pymupdf.Rect(0, 0, 40 * mm, 30 * mm), color=(0, 0, 0), width=1)
    page.draw_rect(pymupdf.Rect(60 * mm, 10 * mm, 90 * mm, 40 * mm), color=(0, 0, 0), width=1)
    doc.save(path)
    doc.close()

    clipped = analyze_pdf(path, clip=[0, 0, 50, 60])
    assert len(clipped.profiles) == 1
    assert abs(clipped.bbox[1] - clipped.bbox[0] - 40) < 0.01
    with pytest.raises(DxfImportError) as exc:
        analyze_pdf(path, clip=[95, 50, 99, 59])
    assert exc.value.code == "PDF_NO_CLIP_GEOMETRY"


class FakeBridge:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"connected": True}

    def reload(self):
        pass

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return {"ok": True, "objects_created": ["plate"], "objects_modified": [], "warnings": [], "object": {"name": "plate"}}


def _payload(result):
    assert not result.is_error
    return json.loads(result.content[0].text)


def test_pdf_import_dry_run(tmp_path):
    path = make_pdf(tmp_path / "plate.pdf")
    bridge = FakeBridge()
    mcp = create_server(bridge)
    payload = _payload(
        asyncio.run(mcp.call_tool("drawing_import", {"path": str(path), "height": 8, "dry_run": True}))
    )
    assert bridge.calls == []
    assert payload["data"]["feature_specs"][0]["parameters"]["height"] == 8.0
