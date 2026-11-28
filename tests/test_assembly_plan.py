"""Assembly placement compiler tests (pure Python, no FreeCAD)."""
from __future__ import annotations

import json

import pytest

from freecad_ai_mcp.compiler.assembly_plan import (
    ASSEMBLY_CYCLE,
    ASSEMBLY_DUPLICATE_MATE_ID,
    ASSEMBLY_DUPLICATE_PART,
    ASSEMBLY_NATIVE_GEOMETRY_REQUIRED,
    ASSEMBLY_NATIVE_GROUND_REQUIRED,
    ASSEMBLY_NATIVE_UNSUPPORTED_MATE,
    ASSEMBLY_OVERCONSTRAINED,
    ASSEMBLY_SCHEMA_INVALID,
    ASSEMBLY_SELF_MATE,
    WARN_BACKEND_PLACEMENT,
    WARN_GEOMETRY_UNAVAILABLE,
    WARN_MATE_NOT_SOLVED,
    AssemblyCompileError,
    compile_assembly,
    compile_assembly_payload,
)
from freecad_ai_mcp.compiler.assembly_selectors import ASSEMBLY_PART_UNKNOWN, ASSEMBLY_SELECTOR_UNKNOWN_PORT

PLATE = {"ref": "plate", "source": "Plate", "grounded": True}
RISER = {"ref": "riser", "source": "Riser"}
CAP = {"ref": "cap", "source": "Cap"}
FIXED = {"id": "seat", "type": "fixed", "a": "plate:topmost_planar_face", "b": "riser:bottommost_planar_face"}

GEOMETRY = {
    "plate": {
        "topmost_planar_face": {"origin": [0, 0, 10], "z": [0, 0, 1], "x": [1, 0, 0]},
        "hole_axis": {"origin": [5, 5, 0], "z": [0, 0, 1]},
    },
    "riser": {
        "bottommost_planar_face": {"origin": [0, 0, 0], "z": [0, 0, -1], "x": [1, 0, 0]},
        "topmost_planar_face": {"origin": [0, 0, 30], "z": [0, 0, 1]},
        "hole_axis": {"origin": [0, 0, 0], "z": [0, 0, 1]},
    },
    "cap": {"bottommost_planar_face": {"origin": [0, 0, 0], "z": [0, 0, -1], "x": [1, 0, 0]}},
}


def native_geometry():
    geometry = json.loads(json.dumps(GEOMETRY))
    geometry["plate"]["topmost_planar_face"]["subelement"] = "Face6"
    geometry["riser"]["bottommost_planar_face"]["subelement"] = "Face5"
    return geometry


def spec(mates=None, parts=None, backend=None):
    data = {
        "name": "bracket_rig",
        "parts": [dict(PLATE), dict(RISER)] if parts is None else parts,
        "mates": [dict(FIXED)] if mates is None else mates,
    }
    if backend is not None:
        data["backend"] = backend
    return data


def expect_error(spec_dict, code, **kwargs):
    with pytest.raises(AssemblyCompileError) as excinfo:
        compile_assembly(spec_dict, **kwargs)
    assert excinfo.value.code == code
    return excinfo.value


def test_fixed_mate_places_riser_on_plate():
    plan = compile_assembly(spec(), geometry=GEOMETRY)
    placement = plan.placements["riser"]
    assert placement["position"] == [0.0, 0.0, 10.0]
    assert placement["axis"] == [0.0, 0.0, 1.0]
    assert placement["angle_deg"] == 0.0
    assert plan.solved == {"seat"}
    assert plan.solver == {"status": "solved", "backend": "placement", "iterations": 0}
    assert plan.warnings == []


def test_offset_moves_child_along_parent_normal():
    plan = compile_assembly(spec([{**FIXED, "offset": 4.0}]), geometry=GEOMETRY)
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 14.0]


def test_plane_coincident_is_rigid_like_fixed():
    mate = {**FIXED, "type": "plane_coincident"}
    assert compile_assembly(spec([mate]), geometry=GEOMETRY).placements["riser"]["position"] == [0.0, 0.0, 10.0]


def test_plane_coincident_reverse_keeps_normals_aligned():
    mate = {**FIXED, "type": "plane_coincident", "reverse": True}
    placement = compile_assembly(spec([mate]), geometry=GEOMETRY).placements["riser"]
    assert placement["position"] == [0.0, 0.0, 10.0]
    assert placement["angle_deg"] == pytest.approx(180.0)
    assert [abs(value) for value in placement["axis"]] == [1.0, 0.0, 0.0]


def test_grounded_placement_is_composed_into_child_global():
    parts = [
        {
            "ref": "plate",
            "source": "Plate",
            "grounded": True,
            "placement": {"position": [1, 2, 3], "axis": [0, 0, 1], "angle_deg": 0},
        },
        dict(RISER),
    ]
    plan = compile_assembly(spec(parts=parts), geometry=GEOMETRY)
    assert plan.placements["plate"]["position"] == [1.0, 2.0, 3.0]
    assert plan.placements["riser"]["position"] == [1.0, 2.0, 13.0]


def test_parent_child_composition_chains_and_is_order_independent():
    chain = [
        {"id": "seat", "type": "fixed", "a": "plate:topmost_planar_face", "b": "riser:bottommost_planar_face"},
        {"id": "stack", "type": "fixed", "a": "riser:topmost_planar_face", "b": "cap:bottommost_planar_face"},
    ]
    parts = [dict(PLATE), dict(RISER), dict(CAP)]
    plan = compile_assembly(spec(chain, parts=parts), geometry=GEOMETRY)
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 10.0]
    assert plan.placements["cap"]["position"] == [0.0, 0.0, 40.0]
    reversed_plan = compile_assembly(spec(list(reversed(chain)), parts=parts), geometry=GEOMETRY)
    assert reversed_plan.placements["cap"]["position"] == [0.0, 0.0, 40.0]


def test_fixed_mate_between_axes_aligns_collinear():
    mate = {"type": "fixed", "a": "plate:hole_axis", "b": "riser:hole_axis"}
    plan = compile_assembly(spec([mate]), geometry=GEOMETRY)
    assert plan.placements["riser"]["position"] == [5.0, 5.0, 0.0]


def test_deferred_mates_are_reported_not_silently_ignored():
    mate = {"type": "axial", "a": "plate:hole_axis", "b": "riser:hole_axis", "allow_translation": False}
    plan = compile_assembly(spec([mate]), geometry=GEOMETRY)
    assert plan.solver["status"] == "partial"
    assert any(warning.startswith(WARN_MATE_NOT_SOLVED) for warning in plan.warnings)


def test_missing_geometry_warns_and_keeps_declared_placement():
    plan = compile_assembly(spec())
    assert plan.solver["status"] == "partial"
    assert plan.warnings == [f"{WARN_GEOMETRY_UNAVAILABLE}:seat"]
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 0.0]


def test_auto_backend_resolves_to_placement():
    plan = compile_assembly(spec(backend="auto"), geometry=GEOMETRY)
    assert plan.backend == "placement"
    assert plan.requested_backend == "auto"
    assert WARN_BACKEND_PLACEMENT in plan.warnings


def test_native_backend_uses_subelements_and_pending_solver():
    plan = compile_assembly(spec(backend="native"), geometry=native_geometry())
    assert plan.backend == "native"
    assert plan.requested_backend == "native"
    assert plan.solver == {"status": "solved", "backend": "native", "iterations": 0}
    payload = plan.payload()
    assert payload["joints"][0]["a"]["subelement"] == "Face6"
    assert payload["joints"][0]["b"]["subelement"] == "Face5"
    assert plan.placements["riser"]["position"] == [0.0, 0.0, 0.0]


def test_native_without_geometry_is_pending_for_dry_run():
    plan = compile_assembly(spec(backend="native"))
    assert plan.backend == "native"
    assert plan.solver["status"] == "pending"
    assert any(warning.startswith(WARN_GEOMETRY_UNAVAILABLE) for warning in plan.warnings)


def test_native_requires_grounded_part():
    parts = [
        {"ref": "plate", "source": "Plate", "grounded": False},
        {"ref": "riser", "source": "Riser"},
    ]
    expect_error(spec(backend="native", parts=parts), ASSEMBLY_NATIVE_GROUND_REQUIRED)


def test_native_rejects_offset_and_reverse():
    expect_error(
        spec(backend="native", mates=[{**FIXED, "offset": 4.0}]),
        ASSEMBLY_NATIVE_UNSUPPORTED_MATE,
    )
    expect_error(
        spec(backend="native", mates=[{**FIXED, "type": "plane_coincident", "reverse": True}]),
        ASSEMBLY_NATIVE_UNSUPPORTED_MATE,
    )


def test_native_rejects_deferred_mate():
    mate = {"type": "axial", "a": "plate:hole_axis", "b": "riser:hole_axis"}
    expect_error(spec(backend="native", mates=[mate]), ASSEMBLY_NATIVE_UNSUPPORTED_MATE)


def test_native_requires_resolved_subelements():
    expect_error(spec(backend="native"), ASSEMBLY_NATIVE_GEOMETRY_REQUIRED, geometry=GEOMETRY)


def test_payload_is_bridge_ready_and_topology_free():
    payload, plan = compile_assembly_payload(spec(), geometry=GEOMETRY)
    assert set(payload) == {"document", "name", "backend", "parts", "joints", "placements", "warnings"}
    assert payload["backend"] == "placement"
    side = payload["joints"][0]["a"]
    assert (side["part"], side["port"], side["kind"], side["normal"]) == ("plate", "topmost_planar_face", "planar", "+Z")
    assert "subelement" not in side
    assert "Face" not in json.dumps(payload)
    assert plan.summary()["solver"]["backend"] == "placement"


def test_bridge_subelement_only_appears_when_geometry_supplies_it():
    geometry = json.loads(json.dumps(GEOMETRY))
    geometry["plate"]["topmost_planar_face"]["subelement"] = "Face6"
    payload, _ = compile_assembly_payload(spec(), geometry=geometry)
    assert payload["joints"][0]["a"]["subelement"] == "Face6"
    assert "Face6" not in json.dumps(compile_assembly_payload(spec(), geometry=GEOMETRY)[0])


def test_duplicate_part_ref_is_rejected():
    expect_error(spec(parts=[dict(PLATE), dict(PLATE), dict(RISER)]), ASSEMBLY_DUPLICATE_PART)


def test_duplicate_mate_id_is_rejected():
    mates = [dict(FIXED), {**FIXED, "b": "riser:topmost_planar_face"}]
    expect_error(spec(mates), ASSEMBLY_DUPLICATE_MATE_ID)


def test_self_mate_is_rejected():
    expect_error(spec([{"type": "fixed", "a": "plate:top_face", "b": "plate:bottom_face"}]), ASSEMBLY_SELF_MATE)


def test_unknown_part_reference_is_rejected():
    error = expect_error(spec([{**FIXED, "a": "ghost:top_face"}]), ASSEMBLY_PART_UNKNOWN)
    assert "plate:topmost_planar_face" in error.available


def test_unknown_port_is_rejected_with_alternatives():
    error = expect_error(spec([{**FIXED, "a": "plate:sidewall_face"}]), ASSEMBLY_SELECTOR_UNKNOWN_PORT)
    assert "plate:hole_axis" in error.available


def test_raw_topology_input_fails_at_the_schema_boundary():
    expect_error(spec([{**FIXED, "a": "plate:Face6"}]), ASSEMBLY_SCHEMA_INVALID)


def test_cycle_in_mate_graph_is_rejected():
    parts = [{"ref": "a", "source": "A"}, {"ref": "b", "source": "B"}, {"ref": "c", "source": "C"}]
    mates = [
        {"id": "ab", "type": "fixed", "a": "a:top_face", "b": "b:top_face"},
        {"id": "bc", "type": "fixed", "a": "b:top_face", "b": "c:top_face"},
        {"id": "ca", "type": "fixed", "a": "c:top_face", "b": "a:top_face"},
    ]
    error = expect_error(spec(mates, parts=parts), ASSEMBLY_CYCLE)
    assert "cycle" in error.message.lower()


def test_grounded_child_is_overconstrained():
    expect_error(spec([{**FIXED, "a": "riser:top_face", "b": "plate:bottom_face"}]), ASSEMBLY_OVERCONSTRAINED)


def test_two_parents_for_one_child_is_overconstrained():
    parts = [dict(PLATE), dict(RISER), dict(CAP)]
    mates = [dict(FIXED), {"id": "other", "type": "fixed", "a": "cap:top_face", "b": "riser:top_face"}]
    expect_error(spec(mates, parts=parts), ASSEMBLY_OVERCONSTRAINED)


def test_unknown_placement_ref_is_rejected():
    data = spec()
    data["placements"] = {"ghost": {"position": [0, 0, 0]}}
    error = expect_error(data, "ASSEMBLY_UNKNOWN_PLACEMENT_REF")
    assert "ghost" in error.message
