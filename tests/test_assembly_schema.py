"""AssemblySpec JSON Schema tests (pure Python, no FreeCAD)."""
from __future__ import annotations

import json
from copy import deepcopy
from importlib import resources
from pathlib import Path

import pytest

from freecad_ai_mcp.compiler.assembly_schema import SCHEMA_ID, load_schema, validate_assembly_spec

ROOT = Path(__file__).resolve().parents[1]


def two_part_spec() -> dict:
    return {
        "name": "bracket_rig",
        "parts": [
            {"ref": "plate", "source": "Plate", "grounded": True},
            {"ref": "riser", "source": "Riser"},
        ],
        "mates": [
            {
                "id": "seat",
                "type": "fixed",
                "a": "plate:topmost_planar_face",
                "b": "riser:bottommost_planar_face",
            }
        ],
    }


def test_schema_identity_and_draft_version():
    schema = load_schema()
    assert SCHEMA_ID == "schema://assembly"
    assert schema["$id"] == SCHEMA_ID
    assert schema["$schema"].endswith("2020-12/schema")


def test_docs_schema_matches_packaged_copy():
    docs = json.loads((ROOT / "docs" / "schemas" / "assembly_spec.json").read_text(encoding="utf-8"))
    packaged = json.loads(
        resources.files("freecad_ai_mcp").joinpath("resources_data", "assembly_spec.json").read_text(encoding="utf-8")
    )
    assert docs == packaged


def test_docs_markdown_matches_packaged_copy():
    docs = (ROOT / "docs" / "schemas" / "assembly_spec.md").read_text(encoding="utf-8")
    packaged = resources.files("freecad_ai_mcp").joinpath("resources_data", "assembly_spec.md").read_text(
        encoding="utf-8"
    )
    assert docs.replace("\r\n", "\n") == packaged.replace("\r\n", "\n")


def test_two_part_fixed_mate_example_is_valid():
    assert validate_assembly_spec(two_part_spec()) == []


@pytest.mark.parametrize(
    "mate",
    [
        {"type": "plane_coincident", "a": "plate:top_face", "b": "riser:bottom_face", "reverse": True, "offset": 2.5},
        {"type": "axial", "a": "riser:hole_axis", "b": "plate:hole_axis", "allow_translation": False},
        {"type": "distance", "a": "plate:top_face", "b": "riser:bottom_face", "value": 30.0},
        {"type": "fixed", "a": "plate:mount_face:boss", "b": "riser:pin_axis"},
    ],
)
def test_phase1_mates_stay_valid(mate):
    spec = two_part_spec()
    spec["mates"] = [mate]
    assert validate_assembly_spec(spec) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda spec: spec.pop("parts"),
        lambda spec: spec.__setitem__("parts", []),
        lambda spec: spec.__setitem__("backend", "gui_solver"),
        lambda spec: spec["parts"][0].__setitem__("face", "Face6"),
        lambda spec: spec["parts"][1].__setitem__("ref", "9riser"),
        lambda spec: spec["mates"][0].pop("b"),
        lambda spec: spec["mates"][0].__setitem__("a", "plate:face6"),
        lambda spec: spec["mates"][0].__setitem__("a", "plate:Face6"),
        lambda spec: spec["mates"][0].__setitem__("b", "riser:edge12"),
        lambda spec: spec["mates"].append({"type": "distance", "a": "plate:top_face", "b": "riser:bottom_face"}),
    ],
)
def test_invalid_specs_are_rejected(mutate):
    spec = two_part_spec()
    mutate(spec)
    assert validate_assembly_spec(spec)


def test_raw_topology_is_not_a_public_input():
    spec = two_part_spec()
    spec["mates"][0]["b"] = "riser:bottommost_planar_face:Face9"
    assert validate_assembly_spec(spec)
    spec["mates"][0]["b"] = "riser:bottommost_planar_face"
    assert validate_assembly_spec(spec) == []


def test_documented_example_compiles_with_bridge_geometry():
    from freecad_ai_mcp.compiler.assembly_plan import compile_assembly

    markdown = resources.files("freecad_ai_mcp").joinpath("resources_data", "assembly_spec.md").read_text(
        encoding="utf-8"
    )
    blocks = [block.split("```", 1)[0] for block in markdown.split("```json")[1:]]
    spec = json.loads(blocks[0])
    assert validate_assembly_spec(spec) == []
    plan = compile_assembly(spec, geometry=PLATE_GEOMETRY)
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 10.0]


PLATE_GEOMETRY = {
    "plate": {"topmost_planar_face": {"origin": [0, 0, 10], "z": [0, 0, 1], "x": [1, 0, 0]}},
    "riser": {"bottommost_planar_face": {"origin": [0, 0, 0], "z": [0, 0, -1], "x": [1, 0, 0]}},
}
