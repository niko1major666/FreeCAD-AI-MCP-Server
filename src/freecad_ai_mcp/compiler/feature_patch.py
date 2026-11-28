"""Apply incremental patches to a stored FeatureSpec (pure Python, no FreeCAD).

Supported patch shape::

    {
      "parameters": {"height": 20, "hole_diameter": 12},
      "sketches": {"center_hole": {"geometry": [...]}},   # or a full list
      "operations": [...],
      "output": "plate_v2",
      "base_plane": "XY"
    }

Convenience sync keeps the declarative spec coherent: length/width update the
first rectangle profile, height updates the first pad, and hole_diameter/radius
update the first pocket circle (and any diameter/radius constraint).
"""
from __future__ import annotations

import copy
from typing import Any

from .plan import CompileError

PATCH_UNKNOWN_FIELD = "PATCH_UNKNOWN_FIELD"
PATCH_NAME_IMMUTABLE = "PATCH_NAME_IMMUTABLE"
PATCH_INVALID = "PATCH_INVALID"
PATCH_SKETCH_NOT_FOUND = "PATCH_SKETCH_NOT_FOUND"

_ALLOWED_FIELDS = {"parameters", "sketches", "operations", "output", "base_plane"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _first_with_kind(sketches: list[dict], kind: str) -> tuple[dict | None, int | None]:
    for sketch in sketches:
        for index, item in enumerate(sketch.get("geometry") or []):
            if item.get("kind") == kind:
                return sketch, index
    return None, None


def _merge_sketches(spec: dict, patch: Any) -> tuple[set[str], list[str]]:
    warnings: list[str] = []
    sketches = list(spec.get("sketches") or [])
    by_name = {sketch.get("name"): sketch for sketch in sketches}
    explicit: set[str] = set()
    if isinstance(patch, list):
        for raw in patch:
            if not isinstance(raw, dict) or not raw.get("name"):
                raise CompileError(PATCH_INVALID, "sketches[] patches must be objects with a name.")
            name = str(raw["name"])
            explicit.add(name)
            if name in by_name:
                by_name[name].clear()
                by_name[name].update(copy.deepcopy(raw))
            else:
                if not raw.get("geometry"):
                    raise CompileError(
                        PATCH_INVALID,
                        f"New sketch {name!r} requires geometry.",
                        hint="Provide a full sketch object when adding a new sketch.",
                    )
                sketches.append(copy.deepcopy(raw))
                by_name[name] = sketches[-1]
    elif isinstance(patch, dict):
        for name, raw in patch.items():
            if not isinstance(raw, dict):
                raise CompileError(PATCH_INVALID, f"sketches[{name!r}] must be an object.")
            sketch = by_name.get(name)
            if sketch is None:
                raise CompileError(
                    PATCH_SKETCH_NOT_FOUND,
                    f"Sketch {name!r} is not declared in the stored FeatureSpec.",
                    hint="Use a full sketches[] list to add new sketches.",
                    details={"available": sorted(by_name)},
                )
            explicit.add(name)
            for key, value in raw.items():
                if key == "name":
                    continue
                sketch[key] = copy.deepcopy(value)
    elif patch is not None:
        raise CompileError(PATCH_INVALID, "sketches patch must be an object or array.")
    spec["sketches"] = sketches
    return explicit, warnings
def _sync_parameters(spec: dict, changed: set[str], explicit_sketches: set[str], explicit_operations: bool) -> list[str]:
    warnings: list[str] = []
    sketches = list(spec.get("sketches") or [])
    operations = list(spec.get("operations") or [])

    profile, rectangle_index = _first_with_kind(sketches, "rectangle")
    if profile is not None and profile.get("name") not in explicit_sketches:
        rectangle = profile["geometry"][rectangle_index]
        if "length" in changed:
            rectangle["width"] = float(spec["parameters"]["length"])
        if "width" in changed:
            rectangle["height"] = float(spec["parameters"]["width"])
        if "length" in changed or "width" in changed:
            for constraint in profile.get("constraints") or []:
                if constraint.get("kind") == "width" and "length" in changed:
                    constraint["value"] = rectangle["width"]
                elif constraint.get("kind") == "height" and "width" in changed:
                    constraint["value"] = rectangle["height"]
    elif ("length" in changed or "width" in changed) and profile is None:
        warnings.append("PATCH_NO_RECTANGLE_PROFILE")

    pad = next((item for item in operations if item.get("op") == "pad"), None)
    if pad is not None and "height" in changed and not explicit_operations:
        pad["length"] = float(spec["parameters"]["height"])
    elif "height" in changed and pad is None and not explicit_operations:
        warnings.append("PATCH_NO_PAD_FOR_HEIGHT")

    hole_key = "hole_diameter" if "hole_diameter" in changed else "hole_radius" if "hole_radius" in changed else None
    if hole_key:
        value = float(spec["parameters"][hole_key])
        radius = value / 2.0 if hole_key == "hole_diameter" else value
        if radius <= 0:
            raise CompileError(PATCH_INVALID, f"{hole_key} must be positive.", details={hole_key: value})
        pocket_names = {
            operation.get("sketch", "").split(":")[-1]
            for operation in operations
            if operation.get("op") == "pocket" and operation.get("sketch")
        }
        targets = [sketch for sketch in sketches if sketch.get("name") in pocket_names]
        if not targets:
            fallback, _ = _first_with_kind(sketches, "circle")
            if fallback is not None:
                targets = [fallback]
            else:
                warnings.append("PATCH_NO_CIRCLE_SKETCH")
        updated = 0
        for target in targets:
            if target.get("name") in explicit_sketches:
                continue
            indices = [
                index
                for index, item in enumerate(target.get("geometry") or [])
                if item.get("kind") == "circle"
            ]
            if not indices:
                warnings.append(f"PATCH_HOLE_SKETCH_HAS_NO_CIRCLE:{target.get('name')}")
                continue
            for circle_index in indices:
                target["geometry"][circle_index]["radius"] = radius
                constraints = target.setdefault("constraints", [])
                for constraint in constraints:
                    if constraint.get("kind") == "diameter" and constraint.get("geometry") == circle_index:
                        constraint["value"] = radius * 2.0
                    elif constraint.get("kind") == "radius" and constraint.get("geometry") == circle_index:
                        constraint["value"] = radius
                if not any(
                    constraint.get("kind") in ("diameter", "radius")
                    and constraint.get("geometry") == circle_index
                    for constraint in constraints
                ):
                    constraints.append({"kind": "diameter", "geometry": circle_index, "value": radius * 2.0})
                updated += 1
        if updated == 0 and targets:
            warnings.append("PATCH_HOLE_NOT_UPDATED")
    spec["sketches"] = sketches
    spec["operations"] = operations
    return warnings

def apply_feature_patch(spec: dict, patch: dict) -> tuple[dict, list[str]]:
    """Return ``(patched_spec, warnings)``. Raises :class:`CompileError`."""
    if not isinstance(patch, dict):
        raise CompileError(PATCH_INVALID, "patch must be an object.")
    unknown = set(patch) - _ALLOWED_FIELDS
    if "name" in unknown:
        raise CompileError(
            PATCH_NAME_IMMUTABLE,
            "FeatureSpec.name is immutable; use the object identifier instead.",
            hint="Rename output with patch.output; the PartDesign Body Name stays stable.",
        )
    if unknown:
        raise CompileError(
            PATCH_UNKNOWN_FIELD,
            f"Unsupported patch fields: {', '.join(sorted(unknown))}.",
            hint="Use parameters, sketches, operations, output or base_plane.",
            details={"allowed": sorted(_ALLOWED_FIELDS)},
        )

    result = copy.deepcopy(spec)
    changed_parameters: set[str] = set()
    if "parameters" in patch:
        raw_parameters = patch["parameters"]
        if not isinstance(raw_parameters, dict):
            raise CompileError(PATCH_INVALID, "parameters patch must be an object.")
        parameters = result.setdefault("parameters", {})
        for key, value in raw_parameters.items():
            if not _is_number(value):
                raise CompileError(PATCH_INVALID, f"parameters[{key!r}] must be a number.")
            parameters[key] = float(value)
            changed_parameters.add(key)

    explicit_sketches: set[str] = set()
    if "sketches" in patch:
        explicit_sketches, _ = _merge_sketches(result, patch["sketches"])

    explicit_operations = "operations" in patch
    if explicit_operations:
        operations = patch["operations"]
        if not isinstance(operations, list) or not operations:
            raise CompileError(PATCH_INVALID, "operations patch must be a non-empty array.")
        result["operations"] = copy.deepcopy(operations)

    if "output" in patch:
        output = patch["output"]
        if not isinstance(output, str) or not output.strip():
            raise CompileError(PATCH_INVALID, "output patch must be a non-empty string.")
        result["output"] = output.strip()
    if "base_plane" in patch:
        result["base_plane"] = patch["base_plane"]

    warnings = _sync_parameters(result, changed_parameters, explicit_sketches, explicit_operations)
    return result, warnings

