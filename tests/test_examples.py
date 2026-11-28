"""Validate the committed natural-language example specs."""
from __future__ import annotations

import json
from pathlib import Path

from freecad_ai_mcp.compiler.assembly_plan import compile_assembly
from freecad_ai_mcp.compiler.drawing_plan import compile_drawing
from freecad_ai_mcp.compiler.plan import compile_spec

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "examples" / "specs"


def load(name: str) -> dict:
    return json.loads((SPECS / name).read_text(encoding="utf-8"))


def test_example_feature_specs_compile():
    for name in ("plate.json", "riser.json"):
        plan = compile_spec(load(name))
        assert plan.name in {"plate", "riser"}
        assert plan.payload()["operations"]


def test_example_assembly_spec_compiles():
    geometry = {
        "plate": {
            "topmost_planar_face": {"origin": [0, 0, 12], "z": [0, 0, 1], "x": [1, 0, 0]},
        },
        "riser": {
            "bottommost_planar_face": {"origin": [0, 0, 0], "z": [0, 0, -1], "x": [1, 0, 0]},
        },
    }
    plan = compile_assembly(load("assembly.json"), geometry=geometry)
    assert plan.solver["status"] == "solved"
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 12.0]
    assert plan.backend == "placement"


def test_example_revolved_spec_compiles():
    plan = compile_spec(load("bushing.json"))
    assert plan.type == "revolved"
    assert plan.operations[0]["op"] == "revolve"
    assert plan.operations[0]["axis"] == "V_Axis"
    assert plan.payload()["type"] == "revolved"


def test_example_boolean_spec_compiles():
    plan = compile_spec(load("boolean_fuse.json"))
    assert plan.type == "boolean"
    assert plan.operations == [{"op": "fuse", "objects": ["block_a", "block_b"]}]
    assert plan.payload()["type"] == "boolean"


def test_example_loft_spec_compiles():
    plan = compile_spec(load("loft.json"))
    assert plan.type == "lofted"
    assert plan.operations[0]["profile"] == "bottom"
    assert plan.operations[0]["sections"] == ["top"]
    assert plan.sketches[1]["offset"] == 20.0


def test_example_two_holes_spec_compiles():
    plan = compile_spec(load("plate_two_holes.json"))
    assert plan.type == "prismatic"
    assert len(plan.sketches[1]["geometry"]) == 2
    assert plan.operations[1]["sketch"] == "two_holes"


def test_example_explicit_drawing_spec_compiles():
    plan = compile_drawing(load("drawing_explicit.json"), geometry={"size": [100, 60, 12]})
    assert plan.dimensions == "explicit"
    assert plan.dimension_requests == [
        {"view": "front", "kind": "length", "all": True},
        {"view": "front", "kind": "width", "all": True},
        {"view": "top", "kind": "diameter", "all": True},
    ]
    assert plan.payload()["dimension_requests"] == plan.dimension_requests


def test_example_drawing_spec_compiles_with_iso_scale():
    plan = compile_drawing(load("drawing.json"), geometry={"size": [100, 60, 12]})
    assert plan.selected_scale == "1:1"
    assert plan.scale_source == "auto"
    assert len(plan.views) == 4
    assert plan.output["format"] == "pdf"
    assert plan.payload()["views"][0]["direction"] == [0.0, -1.0, 0.0]
