"""Prismatic build plan: FeatureSpec -> normalised plan -> bridge payload."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import feasibility
from .schema import validate_feature_spec
from .selectors import (
    EDGE_SELECTORS,
    ModelContext,
    SelectorError,
    parse_selector,
    resolve_edge_selector,
    resolve_selector,
)

SUPPORTED_TYPES = ("prismatic", "revolved", "boolean")
SUPPORTED_PLANES = ("XY", "XZ", "YZ")
REVOLVE_AXES = ("V_Axis", "H_Axis", "N_Axis")
BOOLEAN_OPS = ("fuse", "common", "cut")


class CompileError(ValueError):
    """Structured compile failure surfaced as MCP ``isError`` with a code and hint."""

    def __init__(self, code: str, message: str, *, hint: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message}
        if self.hint:
            data["hint"] = self.hint
        if self.details:
            data["details"] = self.details
        return data


@dataclass
class Plan:
    spec: dict
    type: str
    name: str
    output: str
    base_plane: str
    parameters: dict[str, float]
    sketches: list[dict]
    operations: list[dict]
    roles: dict[str, str]
    selectors: list[str] = field(default_factory=list)
    checks: list[feasibility.Check] = field(default_factory=list)

    @property
    def warnings(self) -> list[str]:
        return feasibility.warnings_of(self.checks)

    def payload(self, document: str | None = None) -> dict:
        """Bridge ``model.create`` payload; contains no raw topology indices."""
        return {
            "document": document,
            "name": self.name,
            "type": self.type,
            "output": self.output,
            "base_plane": self.base_plane,
            "parameters": self.parameters,
            "sketches": [
                {
                    "name": sketch["name"],
                    "plane": sketch["plane"],
                    "geometry": sketch["geometry"],
                    "constraints": sketch.get("constraints") or [],
                }
                for sketch in self.sketches
            ],
            "operations": self.operations,
            "spec": self.spec,
        }

    def summary(self) -> dict:
        return {
            "name": self.name,
            "output": self.output,
            "type": self.type,
            "base_plane": self.base_plane,
            "parameters": self.parameters,
            "sketches": [
                {"name": sketch["name"], "plane": sketch["plane"], "role": self.roles.get(sketch["name"], "profile"),
                 "primitives": len(sketch["geometry"])}
                for sketch in self.sketches
            ],
            "operations": [dict(operation) for operation in self.operations],
            "selectors": list(self.selectors),
            "warnings": self.warnings,
        }


def _resolve(text: str, context: ModelContext) -> dict:
    try:
        return resolve_selector(text, context)
    except SelectorError as exc:
        raise CompileError(exc.code, exc.message, hint=exc.hint, details=exc.as_dict()) from exc


def _normalise_sketches(spec: dict, base_plane: str) -> list[dict]:
    sketches: list[dict] = []
    seen: set[str] = set()
    for index, raw in enumerate(spec.get("sketches") or []):
        name = raw["name"]
        if name in seen:
            raise CompileError(
                "DUPLICATE_SKETCH_NAME",
                f"sketches[{index}] reuses the name {name!r}.",
                hint="Sketch names must be unique inside one FeatureSpec.",
            )
        seen.add(name)
        geometry = []
        for item in raw.get("geometry") or []:
            entry = dict(item)
            entry["center"] = list(entry.get("center") or [0.0, 0.0])
            geometry.append(entry)
        sketches.append(
            {
                "name": name,
                "plane": raw.get("plane") or base_plane,
                "geometry": geometry,
                "constraints": list(raw.get("constraints") or []),
            }
        )
    return sketches


def _sketch_name(reference: str) -> str:
    """Accept both ``sketch:<name>`` and a bare ``<name>`` (selector form preferred)."""
    value = (reference or "").strip()
    if not value:
        raise CompileError(
            "SELECTOR_SYNTAX",
            "Operation sketch reference is empty.",
            hint="Use 'sketch:<name>' where <name> is declared in FeatureSpec.sketches.",
        )
    if value.startswith("sketch:"):
        try:
            parsed = parse_selector(value)
        except SelectorError as exc:
            raise CompileError(exc.code, exc.message, hint=exc.hint, details=exc.as_dict()) from exc
        return parsed.name or ""
    return value


def _revolve_crosses_axis(sketch: dict, axis: str) -> bool:
    """Reject profiles that straddle the sketch revolution axis."""
    if axis == "N_Axis":
        return False
    for item in sketch.get("geometry") or []:
        center = item.get("center") or [0.0, 0.0]
        cx, cy = float(center[0]), float(center[1])
        if item.get("kind") == "rectangle":
            half = float(item.get("width" if axis == "V_Axis" else "height", 0.0)) / 2.0
        elif item.get("kind") == "circle":
            half = float(item.get("radius", 0.0))
        else:
            continue
        coordinate = cx if axis == "V_Axis" else cy
        if coordinate - half < -1e-9 and coordinate + half > 1e-9:
            return True
    return False


def compile_spec(spec: dict, *, document: str | None = None) -> Plan:
    """Validate, resolve and plan a FeatureSpec. Raises :class:`CompileError`."""
    schema_errors = validate_feature_spec(spec)
    if schema_errors:
        raise CompileError(
            "SCHEMA_INVALID",
            "FeatureSpec failed JSON Schema validation.",
            hint="Read schema://feature for the exact shape.",
            details=schema_errors[:10],
        )
    if spec["type"] not in SUPPORTED_TYPES:
        raise CompileError(
            "UNSUPPORTED_TYPE",
            f"FeatureSpec type {spec['type']!r} is not implemented.",
            hint="Phase 7 compiles type='prismatic', 'revolved' and 'boolean' only.",
        )

    base_plane = spec.get("base_plane", "XY")
    if not isinstance(base_plane, str) or base_plane not in SUPPORTED_PLANES:
        raise CompileError(
            "UNSUPPORTED_PLANE",
            f"base_plane {base_plane!r} is not supported.",
            hint="Phase 2 accepts the named planes XY, XZ or YZ.",
        )

    sketches = _normalise_sketches(spec, base_plane)
    roles = {sketch["name"]: "profile" for sketch in sketches}
    declared = set(roles)

    operations: list[dict] = []
    for index, raw in enumerate(spec["operations"]):
        op = raw["op"]
        if op in {"pad", "pocket"}:
            name = _sketch_name(raw["sketch"])
            if name not in declared:
                raise CompileError(
                    "SELECTOR_NOT_FOUND",
                    f"operations[{index}] references sketch {name!r}, which is not declared.",
                    hint="Add it to FeatureSpec.sketches; each sketch carries its own 2D geometry.",
                    details={"available_selectors": [f"sketch:{item}" for item in sorted(declared)]},
                )
            if op == "pocket":
                roles[name] = "hole"
            entry = {"op": op, "sketch": name}
            entry.update({key: value for key, value in raw.items() if key not in {"op", "sketch"}})
            operations.append(entry)
        elif op == "revolve":
            name = _sketch_name(raw["sketch"])
            if name not in declared:
                raise CompileError(
                    "SELECTOR_NOT_FOUND",
                    f"operations[{index}] references sketch {name!r}, which is not declared.",
                    hint="Add it to FeatureSpec.sketches; each sketch carries its own 2D geometry.",
                    details={"available_selectors": [f"sketch:{item}" for item in sorted(declared)]},
                )
            operations.append(dict(raw))
        else:
            operations.append(dict(raw))

    context = ModelContext(sketches=dict(roles), solid=True)
    selectors: list[str] = []
    normalised: list[dict] = []
    for index, operation in enumerate(operations):
        op = operation["op"]
        if op in {"pad", "pocket"}:
            text = f"sketch:{operation['sketch']}"
            _resolve(text, context)
            selectors.append(text)
            value_key = "length" if op == "pad" else "depth"
            entry = dict(operation)
            entry[value_key] = float(entry[value_key])
            entry["symmetric"] = bool(entry.get("symmetric", False))
            entry["reverse"] = bool(entry.get("reverse", False))
            if op == "pocket":
                entry["through_all"] = bool(entry.get("through_all", False))
            normalised.append(entry)
        elif op in {"fillet", "chamfer"}:
            try:
                resolve_edge_selector(operation["edges"], context)
            except SelectorError as exc:
                raise CompileError(exc.code, exc.message, hint=exc.hint, details=exc.as_dict()) from exc
            selectors.append(operation["edges"])
            value_key = "radius" if op == "fillet" else "size"
            entry = dict(operation)
            entry[value_key] = float(entry[value_key])
            normalised.append(entry)
        elif op == "revolve":
            name = _sketch_name(operation["sketch"])
            angle = float(operation.get("angle", 360.0))
            if not 0.0 < angle <= 360.0:
                raise CompileError(
                    "REVOLVE_ANGLE_INVALID",
                    f"operations[{index}] angle must be in (0, 360], got {angle}.",
                    details={"angle": angle},
                )
            axis = str(operation.get("axis") or "V_Axis")
            if axis not in REVOLVE_AXES:
                raise CompileError(
                    "REVOLVE_AXIS_INVALID",
                    f"operations[{index}] axis {axis!r} is not supported.",
                    hint="Use V_Axis, H_Axis or N_Axis (sketch axes).",
                    details={"allowed": list(REVOLVE_AXES)},
                )
            selectors.append(f"sketch:{name}")
            normalised.append(
                {
                    "op": "revolve",
                    "sketch": name,
                    "angle": angle,
                    "axis": axis,
                    "midplane": bool(operation.get("midplane", False)),
                    "reversed": bool(operation.get("reversed", False)),
                }
            )
        elif op in BOOLEAN_OPS:
            if op in {"fuse", "common"}:
                raw_objects = operation.get("objects")
                if not isinstance(raw_objects, list) or len(raw_objects) < 2:
                    raise CompileError(
                        "BOOLEAN_SOURCES_INVALID",
                        f"operations[{index}] {op} requires at least two objects.",
                    )
                objects = [str(item).strip() for item in raw_objects]
                if any(not item for item in objects) or len(set(objects)) != len(objects):
                    raise CompileError(
                        "BOOLEAN_SOURCES_INVALID",
                        f"operations[{index}] has empty or duplicate object references.",
                        details={"objects": objects},
                    )
                normalised.append({"op": op, "objects": objects})
            else:
                base = str(operation.get("base") or "").strip()
                raw_tools = operation.get("tools")
                if not base or not isinstance(raw_tools, list) or not raw_tools:
                    raise CompileError(
                        "BOOLEAN_SOURCES_INVALID",
                        f"operations[{index}] cut requires base and at least one tool.",
                    )
                tools = [str(item).strip() for item in raw_tools]
                if any(not item for item in tools) or len(set(tools)) != len(tools):
                    raise CompileError(
                        "BOOLEAN_SOURCES_INVALID",
                        f"operations[{index}] has empty or duplicate tool references.",
                        details={"tools": tools},
                    )
                if base in tools:
                    raise CompileError(
                        "BOOLEAN_SOURCES_INVALID",
                        f"operations[{index}] base {base!r} cannot also be a tool.",
                        details={"base": base, "tools": tools},
                    )
                normalised.append({"op": "cut", "base": base, "tools": tools})
        else:  # pragma: no cover - schema guards this
            raise CompileError("UNSUPPORTED_OPERATION", f"operations[{index}] has unknown op {op!r}.")

    parameters = {key: float(value) for key, value in (spec.get("parameters") or {}).items()}
    checks: list[feasibility.Check] = []
    spec_type = str(spec["type"])

    if spec_type == "prismatic":
        unexpected = [operation["op"] for operation in normalised if operation["op"] in {"revolve", *BOOLEAN_OPS}]
        if unexpected:
            raise CompileError(
                "TYPE_OPERATION_MISMATCH",
                f"prismatic FeatureSpec cannot use operations: {', '.join(unexpected)}.",
                hint="Use type='revolved' for revolve or type='boolean' for fuse/common/cut.",
            )
        checks = feasibility.check_plan(
            parameters=parameters, sketches=sketches, operations=normalised, roles=roles
        )
    elif spec_type == "revolved":
        if len(normalised) != 1 or normalised[0]["op"] != "revolve":
            raise CompileError(
                "REVOLVED_OPERATION_MISMATCH",
                "revolved FeatureSpec must contain exactly one revolve operation.",
                hint="Provide sketches[] plus a single operations[{op:'revolve', sketch:'sketch:<name>'}].",
                details={"operations": [operation["op"] for operation in normalised]},
            )
        operation = normalised[0]
        sketch = next((item for item in sketches if item["name"] == operation["sketch"]), None)
        if sketch is None:  # pragma: no cover - first loop validates the selector
            raise CompileError("SELECTOR_NOT_FOUND", f"Sketch {operation['sketch']!r} is not declared.")
        if _revolve_crosses_axis(sketch, operation["axis"]):
            raise CompileError(
                "REVOLVE_PROFILE_CROSSES_AXIS",
                f"Sketch {sketch['name']!r} crosses the {operation['axis']} revolution axis.",
                hint="Move the profile fully to one side of the selected sketch axis.",
                details={"axis": operation["axis"], "sketch": sketch["name"]},
            )
        if operation["axis"] == "N_Axis":
            checks.append(
                feasibility.warning(
                    "REVOLVE_NORMAL_AXIS",
                    "N_Axis revolves a planar profile around its normal; verify the resulting solid.",
                )
            )
    elif spec_type == "boolean":
        if len(normalised) != 1 or normalised[0]["op"] not in BOOLEAN_OPS:
            raise CompileError(
                "BOOLEAN_OPERATION_MISMATCH",
                "boolean FeatureSpec must contain exactly one fuse/common/cut operation.",
                hint="Provide operations[{op:'fuse'|'common', objects:[...]}] or cut base/tools.",
                details={"operations": [operation["op"] for operation in normalised]},
            )
        if sketches:
            checks.append(
                feasibility.warning(
                    "BOOLEAN_SKETCHES_IGNORED",
                    f"boolean FeatureSpec ignores {len(sketches)} sketch(es); sources are existing objects.",
                )
            )

    used = {operation["sketch"] for operation in normalised if "sketch" in operation}
    if spec_type != "boolean":
        for name in sorted(declared - used):
            checks.append(
                feasibility.warning("UNUSED_SKETCH", f"Sketch {name!r} is declared but no operation uses it.")
            )
    blocking = feasibility.errors_of(checks)
    if blocking:
        raise CompileError(
            "GEOMETRY_INFEASIBLE",
            blocking[0].message,
            hint=blocking[0].hint,
            details=[check.as_dict() for check in blocking],
        )

    return Plan(
        spec=spec,
        type=spec_type,
        name=spec["name"],
        output=str(spec.get("output") or spec["name"]),
        base_plane=base_plane,
        parameters=parameters,
        sketches=sketches,
        operations=normalised,
        roles=roles,
        selectors=selectors,
        checks=checks,
    )


def compile_payload(spec: dict, *, document: str | None = None) -> tuple[dict, Plan]:
    """Convenience wrapper returning ``(bridge_payload, plan)``."""
    plan = compile_spec(spec, document=document)
    return plan.payload(document), plan
