"""DrawingSpec compiler tests (pure Python, no FreeCAD)."""
from __future__ import annotations

import pytest

from freecad_ai_mcp.compiler.drawing_plan import (
    DRAWING_OUTPUT_EXTENSION,
    DRAWING_SCHEMA_INVALID,
    DRAWING_SCALE_OVERFLOW,
    WARN_DIMENSIONS_PARTIAL,
    WARN_GEOMETRY_UNAVAILABLE,
    WARN_VIEW_OUTSIDE_SHEET,
    DrawingCompileError,
    compile_drawing,
)

OUTPUT = {"format": "pdf", "path": "C:/tmp/drawing.pdf"}


def spec(**overrides):
    data = {
        "source": "Plate",
        "template": "A4_landscape",
        "views": [{"type": "front"}, {"type": "top"}, {"type": "right"}],
        "scale": "auto",
        "dimensions": "auto",
        "output": dict(OUTPUT),
    }
    data.update(overrides)
    return data


def geometry(size=(100, 60, 12)):
    return {"size": list(size), "bbox": {"x": [0, size[0]], "y": [0, size[1]], "z": [0, size[2]]}}


def expect_error(data, code, **kwargs):
    with pytest.raises(DrawingCompileError) as excinfo:
        compile_drawing(data, **kwargs)
    assert excinfo.value.code == code
    return excinfo.value


def test_three_views_auto_scale_fits_a4_landscape():
    plan = compile_drawing(spec(), geometry=geometry())
    assert plan.selected_scale == "1:1"
    assert plan.scale_factor == 1.0
    assert plan.scale_source == "auto"
    assert "1:1" in plan.candidates
    assert [view["label"] for view in plan.views] == ["Front", "Top", "Right"]
    assert plan.layout.columns == 2 and plan.layout.rows == 2
    positions = {(view["x"], view["y"]) for view in plan.views}
    assert len(positions) == 3


def test_single_view_can_use_enlarged_iso_scale():
    plan = compile_drawing(spec(views=[{"type": "front"}]), geometry=geometry())
    assert plan.selected_scale == "2:1"
    assert plan.scale_factor == 2.0


def test_large_part_uses_reduction_scale():
    plan = compile_drawing(spec(), geometry=geometry((1000, 600, 100)))
    assert plan.selected_scale == "1:10"
    assert plan.scale_factor == 0.1


def test_oversized_part_reports_structured_overflow():
    error = expect_error(spec(), DRAWING_SCALE_OVERFLOW, geometry=geometry((100000, 100000, 100000)))
    assert error.details["suggested"]
    assert error.retryable is False


def test_explicit_scale_is_preserved():
    plan = compile_drawing(spec(scale="1:2"), geometry=geometry())
    assert plan.selected_scale == "1:2"
    assert plan.scale_factor == 0.5
    assert plan.scale_source == "explicit"


def test_auto_scale_without_geometry_is_deferred_for_dry_run():
    plan = compile_drawing(spec())
    assert plan.selected_scale == "auto"
    assert plan.scale_source == "auto"
    assert WARN_GEOMETRY_UNAVAILABLE in plan.warnings


def test_output_extension_must_match_format():
    expect_error(spec(output={"format": "pdf", "path": "C:/tmp/drawing.svg"}), DRAWING_OUTPUT_EXTENSION)


def test_schema_rejects_missing_output():
    data = spec()
    data.pop("output")
    expect_error(data, DRAWING_SCHEMA_INVALID)


def test_dimensions_none_does_not_claim_partial_work():
    plan = compile_drawing(spec(dimensions="none"), geometry=geometry())
    assert plan.dimensions == "none"
    assert WARN_DIMENSIONS_PARTIAL not in plan.warnings


def test_dimensions_auto_reports_partial_not_complete():
    plan = compile_drawing(spec(dimensions="auto"), geometry=geometry())
    assert WARN_DIMENSIONS_PARTIAL in plan.warnings


def test_duplicate_views_get_unique_labels():
    plan = compile_drawing(
        spec(views=[{"type": "front"}, {"type": "front"}]),
        geometry=geometry(),
    )
    assert [view["label"] for view in plan.views] == ["Front", "Front_2"]


def test_explicit_position_and_outside_sheet_warning():
    plan = compile_drawing(
        spec(views=[{"type": "front", "position": "20,30"}, {"type": "top", "position": "999,999"}]),
        geometry=geometry(),
    )
    assert (plan.views[0]["x"], plan.views[0]["y"]) == (20.0, 30.0)
    assert any(warning.startswith(WARN_VIEW_OUTSIDE_SHEET) for warning in plan.warnings)


def test_explicit_dimension_requests_are_normalised():
    data = spec(
        dimensions="explicit",
        dimension_requests=[
            {"view": "Front", "kind": "length"},
            {"view": "top", "kind": "diameter", "all": False},
        ],
    )
    plan = compile_drawing(data, geometry=geometry())
    assert plan.dimension_requests == [
        {"view": "front", "kind": "length", "all": True},
        {"view": "top", "kind": "diameter", "all": False},
    ]
    assert plan.payload()["dimension_requests"] == plan.dimension_requests


def test_explicit_dimension_request_unknown_view_is_rejected():
    data = spec(
        dimensions="explicit",
        dimension_requests=[{"view": "side", "kind": "length"}],
    )
    error = expect_error(data, "DRAWING_DIMENSION_VIEW_UNKNOWN", geometry=geometry())
    assert "front" in error.details["available"]


def test_explicit_dimensions_require_requests():
    expect_error(spec(dimensions="explicit"), "DRAWING_SCHEMA_INVALID", geometry=geometry())


def test_dimension_requests_are_ignored_for_auto():
    plan = compile_drawing(
        spec(dimension_requests=[{"view": "front", "kind": "length"}]),
        geometry=geometry(),
    )
    assert plan.dimension_requests == []
    assert any("DIMENSION_REQUESTS_IGNORED" in warning for warning in plan.warnings)


def test_payload_is_bridge_ready_and_topology_free():
    payload = compile_drawing(spec(), geometry=geometry()).payload()
    assert set(payload) == {
        "document",
        "name",
        "source",
        "template",
        "scale",
        "scale_factor",
        "scale_source",
        "views",
        "dimensions",
        "dimension_requests",
        "output",
        "warnings",
    }
    assert payload["name"].endswith("_Drawing")
    assert payload["views"][0]["direction"] == [0.0, -1.0, 0.0]
    assert payload["views"][0]["x_direction"] == [1.0, 0.0, 0.0]
    assert "Face" not in str(payload)
