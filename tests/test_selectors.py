"""Semantic selector parser / resolver tests (pure Python, no FreeCAD)."""
from __future__ import annotations

import pytest

from freecad_ai_mcp.compiler.selectors import (
    SELECTOR_NOT_FOUND,
    SELECTOR_SYNTAX,
    SELECTOR_WRONG_TYPE,
    ModelContext,
    SelectorError,
    parse_selector,
    resolve_edge_selector,
    resolve_selector,
)


def context_with_solid() -> ModelContext:
    context = ModelContext(solid=True)
    context.add_sketch("base_profile", "profile")
    context.add_sketch("center_hole", "hole")
    return context


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("sketch:base_profile", "sketch"),
        ("topmost_planar_face", "face"),
        ("bottom_planar_face", "face"),
        ("hole:center_hole:inner_cylindrical", "hole_face"),
        ("all_vertical_edges", "edge_set"),
        ("all_vertical_edges_of_hole", "edge_set"),
        ("face:normal=+Z,largest", "face_rule"),
    ],
)
def test_parse_documented_selectors(text, kind):
    assert parse_selector(text).kind == kind


def test_parse_face_rule_details():
    selector = parse_selector("face:normal=-Z,smallest")
    assert selector.normal == "-Z"
    assert selector.predicate == "smallest"


def test_parse_trims_whitespace():
    assert parse_selector("  sketch:base_profile  ").text == "sketch:base_profile"


@pytest.mark.parametrize("text", ["Face6", "Edge12", "face6", "vertex:5", "sketch:", "hole:center_hole", ""])
def test_raw_or_malformed_selectors_are_rejected(text):
    with pytest.raises(SelectorError) as exc:
        parse_selector(text)
    assert exc.value.code == SELECTOR_SYNTAX
    assert exc.value.hint


def test_unknown_hole_surface_is_rejected():
    with pytest.raises(SelectorError) as exc:
        parse_selector("hole:center_hole:outer_cylindrical")
    assert exc.value.code == SELECTOR_SYNTAX
    assert "inner_cylindrical" in (exc.value.hint or "")


def test_face_rule_requires_supported_normal():
    with pytest.raises(SelectorError) as exc:
        parse_selector("face:normal=+Q,largest")
    assert exc.value.code == SELECTOR_SYNTAX


def test_face_rule_requires_normal():
    with pytest.raises(SelectorError):
        parse_selector("face:largest")


def test_resolve_sketch_reports_role():
    resolved = resolve_selector("sketch:center_hole", context_with_solid())
    assert resolved["sketch"] == "center_hole"
    assert resolved["role"] == "hole"


def test_resolve_missing_sketch_lists_alternatives():
    with pytest.raises(SelectorError) as exc:
        resolve_selector("sketch:ghost", context_with_solid())
    assert exc.value.code == SELECTOR_NOT_FOUND
    assert "sketch:base_profile" in exc.value.available


def test_resolve_hole_face_requires_a_pocket():
    context = ModelContext(solid=True)
    context.add_sketch("base_profile", "profile")
    with pytest.raises(SelectorError) as exc:
        resolve_selector("hole:base_profile:inner_cylindrical", context)
    assert exc.value.code == SELECTOR_NOT_FOUND
    assert "pocket" in (exc.value.hint or "")


def test_resolve_face_selector_requires_a_solid():
    context = ModelContext()
    context.add_sketch("base_profile", "profile")
    with pytest.raises(SelectorError) as exc:
        resolve_selector("topmost_planar_face", context)
    assert exc.value.code == SELECTOR_NOT_FOUND


def test_edge_selector_for_fillet_must_be_an_edge_selector():
    with pytest.raises(SelectorError) as exc:
        resolve_edge_selector("sketch:base_profile", context_with_solid())
    assert exc.value.code == SELECTOR_WRONG_TYPE
    assert "all_vertical_edges" in exc.value.available


def test_edge_selector_resolves_for_solid_with_holes():
    resolved = resolve_edge_selector("all_vertical_edges_of_hole", context_with_solid())
    assert resolved["kind"] == "edge_set"


def test_available_selectors_are_advertised():
    available = context_with_solid().available_selectors()
    assert "sketch:base_profile" in available
    assert "hole:center_hole:inner_cylindrical" in available
    assert "all_vertical_edges_of_hole" in available
    assert "topmost_planar_face" in available


def test_selector_error_serialises_for_mcp():
    error = SelectorError(SELECTOR_NOT_FOUND, "nope", hint="h", selector="sketch:ghost", available=["sketch:a"])
    data = error.as_dict()
    assert data["code"] == SELECTOR_NOT_FOUND
    assert data["available_selectors"] == ["sketch:a"]
