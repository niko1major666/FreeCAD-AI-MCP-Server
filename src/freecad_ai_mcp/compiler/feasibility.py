"""Geometry feasibility checks for prismatic FeatureSpec plans.

Pure Python: every check works on numbers from the spec, never on FreeCAD shapes.
Each check returns a :class:`Check`; ``severity == "error"`` blocks compilation,
``severity == "warning"`` is passed to the MCP envelope.
"""
from __future__ import annotations

from dataclasses import dataclass

EPS = 1e-9
MIN_MARGIN = 0.5  # mm; below this a hole is flagged as too close to the profile edge


@dataclass(frozen=True)
class Check:
    code: str
    severity: str  # "error" | "warning"
    message: str
    hint: str | None = None

    @property
    def ok(self) -> bool:
        return self.severity == "warning"

    def as_dict(self) -> dict:
        data = {"code": self.code, "severity": self.severity, "message": self.message}
        if self.hint:
            data["hint"] = self.hint
        return data


def error(code: str, message: str, hint: str | None = None) -> Check:
    return Check(code, "error", message, hint)


def warning(code: str, message: str, hint: str | None = None) -> Check:
    return Check(code, "warning", message, hint)


def geometry_bounds(item: dict) -> tuple[float, float, float, float] | None:
    """Return (xmin, xmax, ymin, ymax) for one sketch primitive."""
    center = item.get("center") or [0.0, 0.0]
    cx, cy = float(center[0]), float(center[1])
    if item.get("kind") == "circle":
        radius = float(item["radius"])
        return (cx - radius, cx + radius, cy - radius, cy + radius)
    if item.get("kind") == "rectangle":
        half_w = float(item["width"]) / 2.0
        half_h = float(item["height"]) / 2.0
        return (cx - half_w, cx + half_w, cy - half_h, cy + half_h)
    return None


def sketch_bounds(sketch: dict) -> tuple[float, float, float, float] | None:
    boxes = [box for box in (geometry_bounds(item) for item in sketch.get("geometry", [])) if box]
    if not boxes:
        return None
    return (
        min(box[0] for box in boxes),
        max(box[1] for box in boxes),
        min(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def _inside(inner, outer, margin: float = 0.0) -> bool:
    """True when *inner* box lies inside *outer* after shrinking by *margin*."""
    return (
        inner[0] >= outer[0] + margin - EPS
        and inner[1] <= outer[1] - margin + EPS
        and inner[2] >= outer[2] + margin - EPS
        and inner[3] <= outer[3] - margin + EPS
    )


def _constraint_checks(sketch: dict) -> list[Check]:
    checks: list[Check] = []
    geometry = sketch.get("geometry", [])
    for index, constraint in enumerate(sketch.get("constraints", [])):
        kind = constraint.get("kind")
        target = constraint.get("geometry")
        if target is not None and (target >= len(geometry) or target < 0):
            checks.append(
                error(
                    "CONSTRAINT_OUT_OF_RANGE",
                    f"Constraint {index} ({kind}) references geometry {target}, "
                    f"but sketch {sketch['name']!r} has {len(geometry)} primitive(s).",
                    hint="Constraint.geometry is a 0-based index into the sketch geometry array.",
                )
            )
            continue
        if kind in {"diameter", "radius"} and target is not None:
            item = geometry[target]
            if item.get("kind") != "circle":
                checks.append(
                    error(
                        "CONSTRAINT_WRONG_GEOMETRY",
                        f"Constraint {index} ({kind}) targets a {item.get('kind')} primitive.",
                        hint="diameter/radius apply to 'circle' geometry only.",
                    )
                )
                continue
            expected = float(constraint["value"]) / 2.0 if kind == "diameter" else float(constraint["value"])
            if abs(expected - float(item["radius"])) > 1e-6:
                checks.append(
                    error(
                        "CONSTRAINT_MISMATCH",
                        f"Constraint {index} ({kind}={constraint['value']}) disagrees with the "
                        f"circle radius {item['radius']} of sketch {sketch['name']!r}.",
                        hint="Phase 2 treats sketch geometry as authoritative; update the radius or the constraint.",
                    )
                )
        elif kind in {"width", "height"} and target is not None:
            item = geometry[target]
            if item.get("kind") != "rectangle":
                checks.append(
                    error(
                        "CONSTRAINT_WRONG_GEOMETRY",
                        f"Constraint {index} ({kind}) targets a {item.get('kind')} primitive.",
                        hint="width/height apply to 'rectangle' geometry only.",
                    )
                )
    return checks


def check_plan(
    *,
    parameters: dict,
    sketches: list[dict],
    operations: list[dict],
    roles: dict[str, str],
) -> list[Check]:
    """Run all prismatic feasibility checks. Errors block compilation."""
    checks: list[Check] = []

    dims: dict[str, float] = {}
    for key in ("length", "width", "height"):
        value = parameters.get(key)
        if value is None:
            checks.append(error("MISSING_PARAMETER", f"parameters.{key} is required for a prismatic part."))
            continue
        dims[key] = float(value)
        if not (0 < float(value) <= 1e5):
            checks.append(
                error("PARAMETER_RANGE", f"parameters.{key}={value} is outside the supported range (0, 100000] mm.")
            )
    if len(dims) == 3 and min(dims.values()) > 0:
        ratio = max(dims.values()) / min(dims.values())
        if ratio > 200:
            checks.append(
                warning(
                    "EXTREME_ASPECT_RATIO",
                    f"Bounding box aspect ratio {ratio:.1f} is very high; pads and pockets may be fragile.",
                )
            )

    if not operations:
        checks.append(error("NO_OPERATIONS", "At least one operation is required."))
        return checks
    if operations[0]["op"] != "pad":
        checks.append(
            error(
                "BASE_OPERATION",
                f"First operation is {operations[0]['op']!r}; a prismatic part must start with a pad.",
                hint='Add {"op": "pad", "sketch": "sketch:<name>", "length": <mm>} first.',
            )
        )

    by_name = {sketch["name"]: sketch for sketch in sketches}
    profile_names = [name for name, role in roles.items() if role == "profile"]
    profile_boxes = [box for box in (sketch_bounds(by_name[name]) for name in profile_names if name in by_name) if box]
    profile_box = (
        (
            min(box[0] for box in profile_boxes),
            max(box[1] for box in profile_boxes),
            min(box[2] for box in profile_boxes),
            max(box[3] for box in profile_boxes),
        )
        if profile_boxes
        else None
    )
    if profile_box is None:
        checks.append(
            error(
                "PROFILE_MISSING",
                "No profile sketch with usable geometry was found for the base pad.",
                hint="Declare a rectangle/circle sketch and reference it from the first pad operation.",
            )
        )

    for sketch in sketches:
        if len(sketch.get("geometry", [])) > 16:
            checks.append(
                warning(
                    "SKETCH_COMPLEXITY",
                    f"Sketch {sketch['name']!r} has {len(sketch['geometry'])} primitives; "
                    "Phase 2 builds simple closed contours only.",
                )
            )
        checks.extend(_constraint_checks(sketch))

    checks.extend(_operation_checks(operations, by_name, profile_box, dims))
    return checks


def _operation_checks(operations, by_name, profile_box, dims) -> list[Check]:
    checks: list[Check] = []
    for index, operation in enumerate(operations):
        op = operation["op"]
        if op == "pad":
            length = float(operation["length"])
            if "height" in dims and abs(length - dims["height"]) > 1e-6:
                checks.append(
                    warning(
                        "PAD_LENGTH_DIFFERS_FROM_HEIGHT",
                        f"pad length {length} differs from parameters.height {dims['height']}.",
                        hint="Keep them equal unless the pad is intentionally taller than the nominal height.",
                    )
                )
        elif op == "pocket":
            depth = float(operation["depth"])
            through_all = bool(operation.get("through_all", False))
            if "height" in dims and not through_all and depth > dims["height"] + EPS:
                checks.append(
                    error(
                        "POCKET_TOO_DEEP",
                        f"Operation {index}: pocket depth {depth} exceeds the part height {dims['height']}.",
                        hint="Use through_all=true for a through hole, or reduce the depth.",
                    )
                )
            if through_all and "height" in dims and depth < dims["height"] - EPS:
                checks.append(
                    warning(
                        "THROUGH_ALL_DEPTH_IGNORED",
                        f"Operation {index}: through_all=true makes depth {depth} advisory; "
                        f"the cut goes through the whole {dims['height']} mm part.",
                    )
                )
            name = operation["sketch"]
            box = sketch_bounds(by_name.get(name) or {})
            if box is None:
                checks.append(
                    error(
                        "HOLE_GEOMETRY_MISSING",
                        f"Operation {index}: pocket sketch {name!r} has no usable geometry.",
                    )
                )
            elif profile_box is not None:
                if not _inside(box, profile_box):
                    checks.append(
                        error(
                            "HOLE_OUTSIDE_PROFILE",
                            f"Operation {index}: pocket sketch {name!r} is not fully inside the base profile.",
                            hint="Move the hole center/radius so the whole cut lies within the profile.",
                        )
                    )
                elif not _inside(box, profile_box, MIN_MARGIN):
                    checks.append(
                        warning(
                            "HOLE_NEAR_PROFILE_EDGE",
                            f"Operation {index}: pocket sketch {name!r} is within {MIN_MARGIN} mm of the profile edge.",
                        )
                    )
                profile_width = profile_box[1] - profile_box[0]
                if through_all and (box[1] - box[0]) >= profile_width - EPS:
                    checks.append(
                        error(
                            "HOLE_SPANS_PROFILE",
                            f"Operation {index}: a through-all cut spans the full profile width and would remove the part.",
                        )
                    )
        elif op in {"fillet", "chamfer"}:
            value = float(operation["radius"] if op == "fillet" else operation["size"])
            label = "radius" if op == "fillet" else "size"
            limit = min(dims.values()) / 2.0 if len(dims) == 3 else None
            if limit is not None and value >= limit:
                checks.append(
                    error(
                        "FILLET_TOO_LARGE" if op == "fillet" else "CHAMFER_TOO_LARGE",
                        f"Operation {index}: {op} {label} {value} must stay below half the smallest "
                        f"part dimension ({limit:.3f} mm).",
                    )
                )
            elif "height" in dims and value >= dims["height"] / 2.0:
                checks.append(
                    warning(
                        "FILLET_EXCEEDS_THICKNESS",
                        f"Operation {index}: {op} {label} {value} is at least half the part thickness "
                        f"{dims['height']} mm.",
                    )
                )
    return checks


def errors_of(checks: list[Check]) -> list[Check]:
    return [check for check in checks if check.severity == "error"]


def warnings_of(checks: list[Check]) -> list[str]:
    return [f"{check.code}: {check.message}" for check in checks if check.severity == "warning"]
