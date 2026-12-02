"""FeatureSpec schema validation and compiler tests (no FreeCAD required)."""
from __future__ import annotations

import copy

import pytest

from freecad_ai_mcp.compiler.plan import CompileError, compile_spec
from freecad_ai_mcp.compiler.schema import load_schema, validate_feature_spec

SPEC = {
    "name": "mounting_plate",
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
    "output": "mounting_plate",
}


def mutated(**changes):
    spec = copy.deepcopy(SPEC)
    spec.update(changes)
    return spec


def test_schema_is_shipped_and_addressable():
    schema = load_schema()
    assert schema["$id"] == "schema://feature"
    assert "sketches" in schema["properties"]
    assert schema["properties"]["operations"]["items"]["$ref"] == "#/$defs/operation"


def test_docs_schema_matches_packaged_copy():
    import json
    from importlib import resources

    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    docs = json.loads((root / "docs" / "schemas" / "feature_spec.json").read_text(encoding="utf-8"))
    packaged = json.loads(
        resources.files("freecad_ai_mcp").joinpath("resources_data", "feature_spec.json").read_text(
            encoding="utf-8"
        )
    )
    assert docs == packaged


def test_reference_spec_is_valid():
    assert validate_feature_spec(SPEC) == []


def test_unknown_root_property_rejected():
    errors = validate_feature_spec(mutated(face_selector="Face6"))
    assert any("Additional properties" in item for item in errors)


def test_non_positive_pad_length_rejected():
    spec = mutated(operations=[{"op": "pad", "sketch": "sketch:base_profile", "length": 0}])
    assert validate_feature_spec(spec)


def test_unknown_operation_rejected():
    spec = mutated(operations=[{"op": "loft", "sketch": "sketch:base_profile", "length": 12}])
    assert validate_feature_spec(spec)


def test_prismatic_requires_three_dimensions():
    spec = mutated(parameters={"length": 100, "width": 60})
    assert any("height" in item for item in validate_feature_spec(spec))


def test_sketch_geometry_requires_known_kind():
    spec = mutated(
        sketches=[{"name": "base_profile", "geometry": [{"kind": "hexagon", "width": 1, "height": 1}]}]
    )
    assert validate_feature_spec(spec)


def test_constraint_without_value_rejected():
    spec = mutated(
        sketches=[
            {
                "name": "center_hole",
                "geometry": [{"kind": "circle", "radius": 4.25}],
                "constraints": [{"kind": "diameter", "geometry": 0}],
            }
        ],
        operations=[{"op": "pad", "sketch": "sketch:center_hole", "length": 12}],
    )
    assert validate_feature_spec(spec)



def test_compile_produces_bridge_payload():
    plan = compile_spec(SPEC, document="Model")
    payload = plan.payload("Model")
    assert payload["document"] == "Model"
    assert payload["name"] == "mounting_plate"
    assert [sketch["name"] for sketch in payload["sketches"]] == ["base_profile", "center_hole"]
    assert payload["operations"][1] == {
        "op": "pocket",
        "sketch": "center_hole",
        "depth": 12.0,
        "symmetric": False,
        "reverse": False,
        "through_all": True,
    }
    assert plan.warnings == []
    assert plan.roles["center_hole"] == "hole"
    assert "sketch:base_profile" in plan.selectors


def test_compile_rejects_undeclared_sketch():
    spec = mutated(operations=[{"op": "pad", "sketch": "base_profile_missing", "length": 12}])
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.code == "SELECTOR_NOT_FOUND"
    assert exc.value.details["available_selectors"] == ["sketch:base_profile", "sketch:center_hole"]


def test_compile_rejects_unimplemented_type():
    with pytest.raises(CompileError) as exc:
        compile_spec(mutated(type="fillet"))
    assert exc.value.code == "UNSUPPORTED_TYPE"


def test_compile_rejects_custom_base_plane():
    with pytest.raises(CompileError) as exc:
        compile_spec(mutated(base_plane={"origin": [0, 0, 0], "normal": [0, 0, 1]}))
    assert exc.value.code == "UNSUPPORTED_PLANE"


def test_compile_rejects_duplicate_sketch_names():
    spec = mutated(
        sketches=[
            {"name": "base_profile", "geometry": [{"kind": "rectangle", "width": 100, "height": 60}]},
            {"name": "base_profile", "geometry": [{"kind": "circle", "radius": 2}]},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.code == "DUPLICATE_SKETCH_NAME"


def test_compile_rejects_hole_outside_profile():
    spec = mutated(
        sketches=[
            {"name": "base_profile", "geometry": [{"kind": "rectangle", "width": 100, "height": 60}]},
            {"name": "center_hole", "geometry": [{"kind": "circle", "center": [45, 0], "radius": 8}]},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.code == "GEOMETRY_INFEASIBLE"
    assert exc.value.details[0]["code"] == "HOLE_OUTSIDE_PROFILE"


def test_compile_rejects_constraint_mismatch():
    spec = mutated(
        sketches=[
            {"name": "base_profile", "geometry": [{"kind": "rectangle", "width": 100, "height": 60}]},
            {
                "name": "center_hole",
                "geometry": [{"kind": "circle", "radius": 4.0}],
                "constraints": [{"kind": "diameter", "geometry": 0, "value": 8.5}],
            },
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.details[0]["code"] == "CONSTRAINT_MISMATCH"


def test_compile_rejects_pocket_deeper_than_part():
    spec = mutated(
        operations=[
            {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
            {"op": "pocket", "sketch": "sketch:center_hole", "depth": 40},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.details[0]["code"] == "POCKET_TOO_DEEP"


def test_compile_requires_pad_first():
    spec = mutated(
        operations=[
            {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12},
            {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert any(item["code"] == "BASE_OPERATION" for item in exc.value.details)


def test_compile_accepts_fillet_edge_selector():
    spec = mutated(
        operations=[
            {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
            {"op": "pocket", "sketch": "sketch:center_hole", "depth": 12, "through_all": True},
            {"op": "fillet", "edges": "all_vertical_edges", "radius": 2},
        ]
    )
    plan = compile_spec(spec)
    assert plan.operations[-1] == {"op": "fillet", "edges": "all_vertical_edges", "radius": 2.0}
    assert "all_vertical_edges" in plan.selectors


def test_compile_rejects_face_selector_for_fillet():
    spec = mutated(
        operations=[
            {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
            {"op": "fillet", "edges": "topmost_planar_face", "radius": 2},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert exc.value.code == "SELECTOR_WRONG_TYPE"


def test_compile_rejects_oversized_fillet():
    spec = mutated(
        operations=[
            {"op": "pad", "sketch": "sketch:base_profile", "length": 12},
            {"op": "fillet", "edges": "all_vertical_edges", "radius": 10},
        ]
    )
    with pytest.raises(CompileError) as exc:
        compile_spec(spec)
    assert any(item["code"] == "FILLET_TOO_LARGE" for item in exc.value.details)


def test_unused_sketch_is_a_warning_not_an_error():
    spec = mutated(
        sketches=[
            {"name": "base_profile", "geometry": [{"kind": "rectangle", "width": 100, "height": 60}]},
            {"name": "spare", "geometry": [{"kind": "circle", "radius": 3}]},
        ],
        operations=[{"op": "pad", "sketch": "sketch:base_profile", "length": 12}],
    )
    plan = compile_spec(spec)
    assert any("UNUSED_SKETCH" in warning for warning in plan.warnings)
