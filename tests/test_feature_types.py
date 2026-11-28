"""Revolved and boolean FeatureSpec compiler tests."""
from __future__ import annotations

import pytest

from freecad_ai_mcp.compiler.plan import CompileError, compile_spec


def revolved_spec(**overrides):
    data = {
        "name": "bushing",
        "type": "revolved",
        "parameters": {"length": 20, "outer_diameter": 24, "inner_diameter": 16},
        "base_plane": "XY",
        "sketches": [
            {
                "name": "profile",
                "plane": "XY",
                "geometry": [{"kind": "rectangle", "center": [10, 0], "width": 4, "height": 20}],
            }
        ],
        "operations": [{"op": "revolve", "sketch": "sketch:profile", "angle": 360, "axis": "V_Axis"}],
        "output": "bushing",
    }
    data.update(overrides)
    return data


def boolean_spec(**overrides):
    data = {
        "name": "combined",
        "type": "boolean",
        "parameters": {},
        "operations": [{"op": "fuse", "objects": ["body_a", "body_b"]}],
        "output": "combined",
    }
    data.update(overrides)
    return data


def expect_error(spec, code):
    with pytest.raises(CompileError) as excinfo:
        compile_spec(spec)
    assert excinfo.value.code == code
    return excinfo.value


def test_revolved_plan_and_payload():
    plan = compile_spec(revolved_spec())
    assert plan.type == "revolved"
    operation = plan.operations[0]
    assert operation["op"] == "revolve"
    assert operation["axis"] == "V_Axis"
    assert operation["angle"] == 360.0
    assert plan.selectors == ["sketch:profile"]
    payload = plan.payload()
    assert payload["type"] == "revolved"
    assert payload["operations"][0]["sketch"] == "profile"


def test_revolved_profile_crossing_axis_is_rejected():
    data = revolved_spec()
    data["sketches"][0]["geometry"][0]["center"] = [0, 0]
    error = expect_error(data, "REVOLVE_PROFILE_CROSSES_AXIS")
    assert error.details["axis"] == "V_Axis"


def test_revolved_invalid_angle_and_axis_are_schema_errors():
    data = revolved_spec()
    data["operations"][0]["angle"] = 0
    expect_error(data, "SCHEMA_INVALID")
    data = revolved_spec()
    data["operations"][0]["axis"] = "Q_Axis"
    expect_error(data, "SCHEMA_INVALID")


def test_revolved_requires_exactly_one_revolve():
    data = revolved_spec()
    data["operations"] = [{"op": "pad", "sketch": "sketch:profile", "length": 10}]
    expect_error(data, "REVOLVED_OPERATION_MISMATCH")


def test_prismatic_rejects_revolve_operation():
    data = revolved_spec()
    data["type"] = "prismatic"
    data["parameters"] = {"length": 100, "width": 60, "height": 12}
    expect_error(data, "TYPE_OPERATION_MISMATCH")


def test_boolean_fuse_plan_and_payload():
    plan = compile_spec(boolean_spec())
    assert plan.type == "boolean"
    assert plan.operations == [{"op": "fuse", "objects": ["body_a", "body_b"]}]
    payload = plan.payload()
    assert payload["type"] == "boolean"
    assert payload["sketches"] == []


def test_boolean_cut_base_and_tools():
    data = boolean_spec(operations=[{"op": "cut", "base": "plate", "tools": ["hole_a", "hole_b"]}])
    plan = compile_spec(data)
    assert plan.operations[0] == {"op": "cut", "base": "plate", "tools": ["hole_a", "hole_b"]}


def test_boolean_sources_are_validated():
    expect_error(
        boolean_spec(operations=[{"op": "fuse", "objects": ["same", "same"]}]),
        "BOOLEAN_SOURCES_INVALID",
    )
    expect_error(
        boolean_spec(operations=[{"op": "cut", "base": "a", "tools": ["a"]}]),
        "BOOLEAN_SOURCES_INVALID",
    )
    expect_error(
        boolean_spec(operations=[{"op": "common", "objects": ["only_one"]}]),
        "SCHEMA_INVALID",
    )


def test_boolean_operation_mismatch():
    expect_error(
        boolean_spec(
            operations=[
                {"op": "fuse", "objects": ["a", "b"]},
                {"op": "common", "objects": ["a", "b"]},
            ]
        ),
        "BOOLEAN_OPERATION_MISMATCH",
    )


def test_boolean_sketches_are_warned_not_silently_used():
    data = boolean_spec()
    data["sketches"] = [
        {
            "name": "ignored",
            "plane": "XY",
            "geometry": [{"kind": "circle", "radius": 1}],
        }
    ]
    plan = compile_spec(data)
    assert any("BOOLEAN_SKETCHES_IGNORED" in warning for warning in plan.warnings)
