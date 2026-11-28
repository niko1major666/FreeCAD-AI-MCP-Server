"""Semantic assembly port selector tests (pure Python, no FreeCAD)."""
from __future__ import annotations

import pytest

from freecad_ai_mcp.compiler.assembly_selectors import (
    ASSEMBLY_PART_UNKNOWN,
    ASSEMBLY_RAW_TOPOLOGY,
    ASSEMBLY_SELECTOR_SYNTAX,
    ASSEMBLY_SELECTOR_UNKNOWN_PORT,
    AssemblyContext,
    AssemblySelectorError,
    available_ports,
    parse_port_ref,
    resolve_port_ref,
)


def context() -> AssemblyContext:
    ctx = AssemblyContext()
    ctx.add_part("plate", "Plate", grounded=True)
    ctx.add_part("riser", "Riser")
    return ctx


@pytest.mark.parametrize(
    ("text", "part", "port", "kind"),
    [
        ("plate:topmost_planar_face", "plate", "topmost_planar_face", "planar"),
        ("plate:top_face", "plate", "topmost_planar_face", "planar"),
        ("plate:bottom_face", "plate", "bottommost_planar_face", "planar"),
        ("plate:bottommost_planar_face", "plate", "bottommost_planar_face", "planar"),
        ("riser:hole_axis", "riser", "hole_axis", "axial"),
        ("riser:cylindrical_face", "riser", "cylindrical_face", "axial"),
        ("riser:pin_axis", "riser", "pin_axis", "axial"),
        ("plate:mount_face:boss", "plate", "mount_face", "named_planar"),
    ],
)
def test_parse_documented_ports(text, part, port, kind):
    parsed = parse_port_ref(text)
    assert (parsed.part, parsed.port, parsed.kind) == (part, port, kind)


def test_port_normal_hints_follow_z():
    assert parse_port_ref("plate:top_face").normal == "+Z"
    assert parse_port_ref("plate:bottom_face").normal == "-Z"


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", ASSEMBLY_SELECTOR_SYNTAX),
        ("   ", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate", ASSEMBLY_SELECTOR_SYNTAX),
        ("9plate:top_face", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate:Top_Face", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate:top_face:extra", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate:mount_face", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate:mount_face:9boss", ASSEMBLY_SELECTOR_SYNTAX),
        ("plate:top_fase", ASSEMBLY_SELECTOR_UNKNOWN_PORT),
        ("plate:widget_face", ASSEMBLY_SELECTOR_UNKNOWN_PORT),
        ("plate:Face6", ASSEMBLY_RAW_TOPOLOGY),
        ("plate:face6", ASSEMBLY_RAW_TOPOLOGY),
        ("plate:Edge12", ASSEMBLY_RAW_TOPOLOGY),
        ("plate:top_face:Vertex3", ASSEMBLY_RAW_TOPOLOGY),
    ],
)
def test_invalid_ports_raise_structured_errors(text, code):
    with pytest.raises(AssemblySelectorError) as excinfo:
        parse_port_ref(text)
    error = excinfo.value
    assert error.code == code
    assert error.as_dict()["code"] == code
    if code == ASSEMBLY_RAW_TOPOLOGY:
        assert "semantic port" in (error.hint or "")


def test_unknown_part_lists_available_selectors():
    with pytest.raises(AssemblySelectorError) as excinfo:
        resolve_port_ref("ghost:top_face", context())
    error = excinfo.value
    assert error.code == ASSEMBLY_PART_UNKNOWN
    assert "ghost" in error.message
    assert "plate:topmost_planar_face" in error.available
    assert "riser:hole_axis" in error.available


def test_unknown_port_lists_ports_of_that_part_only():
    with pytest.raises(AssemblySelectorError) as excinfo:
        parse_port_ref("plate:side_face")
    assert excinfo.value.code == ASSEMBLY_SELECTOR_UNKNOWN_PORT
    assert all(item.startswith("plate:") for item in excinfo.value.available)
    assert "plate:hole_axis" in excinfo.value.available


def test_resolve_returns_semantic_dict_without_topology():
    resolved = resolve_port_ref("riser:top_face", context())
    data = resolved.as_dict()
    assert data["part"] == "riser"
    assert "subelement" not in data
    assert not any(ch.isdigit() for ch in data["port"])


def test_available_ports_are_documented_ones():
    ports = available_ports("plate")
    assert ports[0] == "plate:topmost_planar_face"
    assert "plate:mount_face:<name>" in ports
    assert len(ports) == 6
