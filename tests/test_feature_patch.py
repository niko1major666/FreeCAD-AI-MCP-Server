"""FeatureSpec patch tests (pure Python)."""
from __future__ import annotations

import copy

import pytest

from freecad_ai_mcp.compiler.feature_patch import (
    PATCH_INVALID,
    PATCH_NAME_IMMUTABLE,
    PATCH_SKETCH_NOT_FOUND,
    PATCH_UNKNOWN_FIELD,
    apply_feature_patch,
)
from freecad_ai_mcp.compiler.plan import CompileError, compile_spec

SPEC = {
    "name": "plate",
    "type": "prismatic",
    "parameters": {"length": 100, "width": 60, "height": 12},
    "base_plane": "XY",
    "sketches": [
        {
            "name": "base_profile",
            "plane": "XY",
            "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 100, "height": 60}],
        },
        {
            "name": "center_hole",
            "plane": "XY",
            "geometry": [{"kind": "circle", "center": [0, 0], "radius": 4.25}],
            "constraints": [{"kind": "diameter", "geometry": 0, "value": 8.5}],
        },
    ],
    "operations": [
        {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": True},
    ],
    "output": "plate",
}


def patched(patch):
    result, warnings = apply_feature_patch(copy.deepcopy(SPEC), patch)
    return result, warnings


def expect_error(patch, code):
    with pytest.raises(CompileError) as excinfo:
        apply_feature_patch(copy.deepcopy(SPEC), patch)
    assert excinfo.value.code == code
    return excinfo.value


def test_height_patch_updates_first_pad():
    result, warnings = patched({"parameters": {"height": 20}})
    assert result["operations"][0]["length"] == 20.0
    assert warnings == []
    plan = compile_spec(result)
    assert plan.operations[0]["length"] == 20.0


def test_length_and_width_patch_update_rectangle_profile():
    result, _ = patched({"parameters": {"length": 120, "width": 80}})
    geometry = result["sketches"][0]["geometry"][0]
    assert geometry["width"] == 120.0
    assert geometry["height"] == 80.0
    assert result["parameters"]["length"] == 120.0


def test_hole_diameter_patch_updates_circle_and_constraint():
    result, _ = patched({"parameters": {"hole_diameter": 10}})
    sketch = result["sketches"][1]
    assert sketch["geometry"][0]["radius"] == 5.0
    assert sketch["constraints"][0]["value"] == 10.0
    plan = compile_spec(result)
    assert plan.operations[1]["sketch"] == "center_hole"


def test_hole_radius_patch_is_supported():
    result, _ = patched({"parameters": {"hole_radius": 6}})
    assert result["sketches"][1]["geometry"][0]["radius"] == 6.0


def test_hole_diameter_patch_updates_all_pocket_circles():
    data = copy.deepcopy(SPEC)
    data["sketches"][1]["geometry"].append(
        {"kind": "circle", "center": [20, 0], "radius": 3}
    )
    data["sketches"][1]["constraints"].append(
        {"kind": "diameter", "geometry": 1, "value": 6}
    )
    result, _ = apply_feature_patch(data, {"parameters": {"hole_diameter": 10}})
    sketch = result["sketches"][1]
    assert [item["radius"] for item in sketch["geometry"]] == [5.0, 5.0]
    assert [item["value"] for item in sketch["constraints"]] == [10.0, 10.0]
    compile_spec(result)


def test_explicit_sketch_patch_wins_over_parameter_sync():
    result, _ = patched(
        {
            "parameters": {"length": 120},
            "sketches": {
                "base_profile": {
                    "geometry": [{"kind": "rectangle", "center": [0, 0], "width": 80, "height": 60}]
                }
            },
        }
    )
    assert result["sketches"][0]["geometry"][0]["width"] == 80


def test_operations_patch_replaces_operations():
    result, _ = patched(
        {
            "parameters": {"height": 30},
            "operations": [{"op": "pad", "sketch": "sketch:base_profile", "length": 25}],
        }
    )
    assert [op["op"] for op in result["operations"]] == ["pad"]
    assert result["operations"][0]["length"] == 25


def test_unknown_patch_field_is_rejected():
    error = expect_error({"colour": "red"}, PATCH_UNKNOWN_FIELD)
    assert "parameters" in error.details["allowed"]


def test_name_patch_is_immutable():
    expect_error({"name": "other"}, PATCH_NAME_IMMUTABLE)


def test_unknown_sketch_patch_is_rejected():
    error = expect_error({"sketches": {"ghost": {"geometry": []}}}, PATCH_SKETCH_NOT_FOUND)
    assert "base_profile" in error.details["available"]


def test_invalid_parameter_type_is_rejected():
    expect_error({"parameters": {"height": "tall"}}, PATCH_INVALID)


def test_empty_patch_is_a_deep_copy():
    result, warnings = patched({})
    assert result == SPEC
    assert result is not SPEC
    assert warnings == []
