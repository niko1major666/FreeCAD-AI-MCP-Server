"""AssemblySpec -> placement plan -> bridge-ready payload (pure Python, no FreeCAD).

Phase 3A scope: ``backend=placement`` only. ``native`` is reserved and rejected
with :data:`ASSEMBLY_BACKEND_UNSUPPORTED`; ``auto`` resolves to placement and
reports ``ASSEMBLY_BACKEND_PLACEMENT`` (``docs/PHASE_3_PLAN.md`` §7).

Geometry is injected, never imported: callers (Phase 3B bridge inspection) pass
``geometry = {part_ref: {port: {"origin": [...], "z": [...], "x": [...],
"subelement": "Face6"}}}``. Port frames stay bridge-side data; the LLM never
supplies or sees them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .assembly_placement import Frame, contact_warnings, frame_from_port, placement_to_frame, solve_rigid_mate
from .assembly_schema import SCHEMA_ID, validate_assembly_spec
from .assembly_selectors import (
    AssemblyContext,
    AssemblySelectorError,
    PartPort,
    available_ports,
    resolve_port_ref,
)

SUPPORTED_BACKENDS = ("placement", "auto", "native")
RIGID_MATES = ("fixed", "plane_coincident")
DEFERRED_MATES = ("axial", "distance")

ASSEMBLY_SCHEMA_INVALID = "ASSEMBLY_SCHEMA_INVALID"
ASSEMBLY_BACKEND_UNSUPPORTED = "ASSEMBLY_BACKEND_UNSUPPORTED"
ASSEMBLY_BACKEND_INVALID = "ASSEMBLY_BACKEND_INVALID"
ASSEMBLY_NATIVE_UNSUPPORTED_MATE = "ASSEMBLY_NATIVE_UNSUPPORTED_MATE"
ASSEMBLY_NATIVE_GROUND_REQUIRED = "ASSEMBLY_NATIVE_GROUND_REQUIRED"
ASSEMBLY_NATIVE_GEOMETRY_REQUIRED = "ASSEMBLY_NATIVE_GEOMETRY_REQUIRED"
ASSEMBLY_DUPLICATE_PART = "ASSEMBLY_DUPLICATE_PART"
ASSEMBLY_DUPLICATE_MATE_ID = "ASSEMBLY_DUPLICATE_MATE_ID"
ASSEMBLY_SELF_MATE = "ASSEMBLY_SELF_MATE"
ASSEMBLY_OVERCONSTRAINED = "ASSEMBLY_OVERCONSTRAINED"
ASSEMBLY_CYCLE = "ASSEMBLY_CYCLE"

WARN_BACKEND_PLACEMENT = "ASSEMBLY_BACKEND_PLACEMENT"
WARN_MATE_NOT_SOLVED = "ASSEMBLY_MATE_NOT_SOLVED"
WARN_GEOMETRY_UNAVAILABLE = "ASSEMBLY_GEOMETRY_UNAVAILABLE"


class AssemblyCompileError(ValueError):
    """Structured assembly compile failure (MCP ``isError`` with code/hint)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        details: Any = None,
        retryable: bool = False,
        available: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details
        self.retryable = retryable
        self.available = list(available or [])

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.hint:
            data["hint"] = self.hint
        if self.details:
            data["details"] = self.details
        if self.available:
            data["available_selectors"] = list(self.available)
        return data


def _as_placement(raw: Mapping[str, Any] | None) -> dict:
    if not raw:
        return {"position": [0.0, 0.0, 0.0], "axis": [0.0, 0.0, 1.0], "angle_deg": 0.0}
    return {
        "position": [float(value) for value in raw.get("position") or (0.0, 0.0, 0.0)],
        "axis": [float(value) for value in raw.get("axis") or (0.0, 0.0, 1.0)],
        "angle_deg": float(raw.get("angle_deg") or 0.0),
    }


def _normalise_parts(spec: Mapping[str, Any]) -> list[dict]:
    declared = spec.get("placements") or {}
    parts: list[dict] = []
    seen: set[str] = set()
    for index, raw in enumerate(spec.get("parts") or []):
        ref = raw["ref"]
        if ref in seen:
            raise AssemblyCompileError(
                ASSEMBLY_DUPLICATE_PART,
                f"parts[{index}] reuses the ref {ref!r}.",
                hint="Each parts[].ref must be unique; mates reference these ids.",
            )
        seen.add(ref)
        parts.append(
            {
                "ref": ref,
                "source": str(raw.get("source") or ref),
                "grounded": bool(raw.get("grounded", False)),
                "placement": _as_placement(raw.get("placement") or declared.get(ref)),
            }
        )
    for ref in sorted(set(declared) - seen):
        raise AssemblyCompileError(
            "ASSEMBLY_UNKNOWN_PLACEMENT_REF",
            f"placements[{ref!r}] does not match any parts[].ref.",
            hint="Key placements by parts[].ref; known refs: " + ", ".join(sorted(seen)) + ".",
        )
    return parts


def _resolve(text: str, context: AssemblyContext, *, index: int, side: str) -> PartPort:
    try:
        return resolve_port_ref(text, context)
    except AssemblySelectorError as exc:
        details = exc.as_dict()
        details.update({"mate_index": index, "side": side})
        raise AssemblyCompileError(
            exc.code, exc.message, hint=exc.hint, details=details, available=exc.available
        ) from exc


def _normalise_mates(spec: Mapping[str, Any], context: AssemblyContext) -> list[dict]:
    mates: list[dict] = []
    ids: set[str] = set()
    for index, raw in enumerate(spec.get("mates") or []):
        kind = raw["type"]
        name = raw.get("id") or f"{kind}_{index + 1}"
        if name in ids:
            raise AssemblyCompileError(
                ASSEMBLY_DUPLICATE_MATE_ID,
                f"mates[{index}] reuses the id {name!r}.",
                hint="Mate ids (or generated <type>_<n>) must be unique inside one AssemblySpec.",
            )
        ids.add(name)
        a = _resolve(raw["a"], context, index=index, side="a")
        b = _resolve(raw["b"], context, index=index, side="b")
        if a.part == b.part:
            raise AssemblyCompileError(
                ASSEMBLY_SELF_MATE,
                f"mates[{index}] ({name}) mates {a.part!r} to itself.",
                hint="A mate joins two different parts[].ref values.",
                details={"a": a.text, "b": b.text},
            )
        mates.append(
            {
                "name": name,
                "type": kind,
                "a": a,
                "b": b,
                "offset": float(raw.get("offset", 0.0)),
                "reverse": bool(raw.get("reverse", False)),
                "allow_translation": bool(raw.get("allow_translation", False)),
                "value": float(raw["value"]) if "value" in raw else None,
            }
        )
    return mates


def _child_map(mates: list[dict], grounded: Mapping[str, bool]) -> dict[str, dict]:
    """Map child part -> its single rigid mate; rejects over-constrained parts."""
    child_of: dict[str, dict] = {}
    for mate in mates:
        child = mate["b"].part
        if child in child_of:
            raise AssemblyCompileError(
                ASSEMBLY_OVERCONSTRAINED,
                f"Part {child!r} is the child of both {child_of[child]['name']!r} and {mate['name']!r}.",
                hint="Phase 3A solves one rigid mate per moving part; chain rigid mates instead.",
            )
        if grounded.get(child):
            raise AssemblyCompileError(
                ASSEMBLY_OVERCONSTRAINED,
                f"Part {child!r} is grounded and cannot be moved by mate {mate['name']!r}.",
                hint="Drop grounded:true on the child, or ground the other side of the mate.",
            )
        child_of[child] = mate
    for start in child_of:
        path: list[str] = []
        node = start
        while node in child_of:
            if node in path:
                cycle = " -> ".join(path[path.index(node):] + [node])
                raise AssemblyCompileError(
                    ASSEMBLY_CYCLE,
                    f"Mate graph contains a cycle: {cycle}.",
                    hint="Rigid mates must form a forest rooted at grounded or pre-placed parts.",
                )
            path.append(node)
            node = child_of[node]["a"].part
    return child_of


def _solve_order(mates: list[dict], child_of: Mapping[str, dict]) -> list[dict]:
    """Parents before children, declaration order preserved (deterministic)."""
    available = {part for part in _all_parts(mates) if part not in child_of}
    pending = list(mates)
    order: list[dict] = []
    while pending:
        progress = False
        for mate in list(pending):
            if mate["a"].part in available:
                order.append(mate)
                available.add(mate["b"].part)
                pending.remove(mate)
                progress = True
        if not progress:  # pragma: no cover - _child_map already rejects cycles
            raise AssemblyCompileError(ASSEMBLY_CYCLE, "Mate graph cannot be ordered; it contains a cycle.")
    return order


def _all_parts(mates: list[dict]) -> set[str]:
    parts: set[str] = set()
    for mate in mates:
        parts.add(mate["a"].part)
        parts.add(mate["b"].part)
    return parts


def _port_frame(geometry: Mapping[str, Any] | None, port: PartPort) -> tuple[Frame | None, str | None]:
    """Look up a bridge-provided port frame; ``None`` means geometry is missing."""
    table = (geometry or {}).get(port.part) or {}
    candidates = [port.text, port.text.split(":", 1)[1], port.port]
    if port.name:
        candidates.append(f"{port.port}:{port.name}")
    for key in candidates:
        entry = table.get(key)
        if isinstance(entry, Frame):
            return entry, None
        if isinstance(entry, Mapping):
            return frame_from_port(dict(entry)), entry.get("subelement")
    return None, None


def _side(port: PartPort, subelement: str | None = None) -> dict:
    data = port.as_dict()
    if subelement:
        data["subelement"] = subelement  # bridge-resolved evidence only, never LLM input
    return data


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


@dataclass
class AssemblyPlan:
    """Normalised assembly plan plus the bridge-ready payload."""

    spec: dict
    name: str
    backend: str
    requested_backend: str
    document: str | None
    parts: list[dict]
    mates: list[dict]
    placements: dict[str, dict]
    solved: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)
    solver: dict = field(default_factory=dict)

    @property
    def selectors(self) -> list[str]:
        return [mate[side].text for mate in self.mates for side in ("a", "b")]

    def joint_dict(self, mate: dict) -> dict:
        joint = {
            "name": mate["name"],
            "type": mate["type"],
            "a": _side(mate["a"], mate.get("a_subelement")),
            "b": _side(mate["b"], mate.get("b_subelement")),
            "offset": mate["offset"],
            "reverse": mate["reverse"],
        }
        if mate["type"] == "axial":
            joint["allow_translation"] = mate["allow_translation"]
        if mate["type"] == "distance":
            joint["value"] = mate["value"]
        return joint

    def payload(self, document: str | None = None) -> dict:
        """Bridge ``assembly.create`` payload; semantic ports only, no raw topology."""
        return {
            "document": document or self.document,
            "name": self.name,
            "backend": self.backend,
            "parts": [
                {
                    "ref": part["ref"],
                    "source": part["source"],
                    "grounded": part["grounded"],
                    "placement": dict(part["placement"]),
                }
                for part in self.parts
            ],
            "joints": [self.joint_dict(mate) for mate in self.mates],
            "placements": {ref: dict(value) for ref, value in self.placements.items()},
            "warnings": list(self.warnings),
        }

    def summary(self) -> dict:
        return {
            "name": self.name,
            "backend": self.backend,
            "requested_backend": self.requested_backend,
            "document": self.document,
            "parts": [
                {
                    "ref": part["ref"],
                    "source": part["source"],
                    "grounded": part["grounded"],
                    "placement": dict(self.placements.get(part["ref"], part["placement"])),
                }
                for part in self.parts
            ],
            "joints": [self.joint_dict(mate) for mate in self.mates],
            "selectors": self.selectors,
            "solver": dict(self.solver),
            "warnings": list(self.warnings),
        }


def compile_assembly(
    spec: Mapping[str, Any],
    *,
    geometry: Mapping[str, Any] | None = None,
    document: str | None = None,
) -> AssemblyPlan:
    """Validate, resolve and place an AssemblySpec. Raises :class:`AssemblyCompileError`."""
    schema_errors = validate_assembly_spec(spec)
    if schema_errors:
        raise AssemblyCompileError(
            ASSEMBLY_SCHEMA_INVALID,
            "AssemblySpec failed JSON Schema validation.",
            hint=f"Read {SCHEMA_ID} for the exact shape.",
            details=schema_errors[:10],
        )

    requested = str(spec.get("backend") or "placement")
    if requested not in SUPPORTED_BACKENDS:
        raise AssemblyCompileError(
            ASSEMBLY_BACKEND_INVALID,
            f"backend {requested!r} is not supported.",
            hint="Use 'placement' (default), 'auto' or 'native'.",
        )
    warnings: list[str] = []
    backend = "native" if requested == "native" else "placement"
    if requested == "auto":
        warnings.append(WARN_BACKEND_PLACEMENT)

    parts = _normalise_parts(spec)
    context = AssemblyContext()
    for part in parts:
        context.add_part(part["ref"], part["source"], part["grounded"])
    mates = _normalise_mates(spec, context)
    child_of = _child_map(mates, {part["ref"]: part["grounded"] for part in parts})
    order = _solve_order(mates, child_of)

    placements = {part["ref"]: dict(part["placement"]) for part in parts}
    solved: set[str] = set()
    missing_geometry: list[str] = []
    if backend == "native":
        if not any(part["grounded"] for part in parts):
            raise AssemblyCompileError(
                ASSEMBLY_NATIVE_GROUND_REQUIRED,
                "backend='native' requires at least one grounded part.",
                hint="Set grounded:true on the fixed base part.",
                retryable=False,
            )
        for mate in mates:
            if mate["type"] not in RIGID_MATES:
                raise AssemblyCompileError(
                    ASSEMBLY_NATIVE_UNSUPPORTED_MATE,
                    f"Native backend does not support mate {mate['name']!r} ({mate['type']}).",
                    hint="Phase 3.5 native supports fixed / plane_coincident with offset=0.",
                    details={"mate": mate["name"], "type": mate["type"]},
                    retryable=False,
                )
            if mate["offset"] != 0.0 or mate["reverse"]:
                raise AssemblyCompileError(
                    ASSEMBLY_NATIVE_UNSUPPORTED_MATE,
                    f"Native mate {mate['name']!r} has offset/reverse, which is not implemented.",
                    hint="Use offset=0 and reverse=false for native; use placement for offsets.",
                    details={"mate": mate["name"], "offset": mate["offset"], "reverse": mate["reverse"]},
                    retryable=False,
                )
            if geometry is not None:
                _parent_local, a_subelement = _port_frame(geometry, mate["a"])
                _child_local, b_subelement = _port_frame(geometry, mate["b"])
                if a_subelement:
                    mate["a_subelement"] = a_subelement
                if b_subelement:
                    mate["b_subelement"] = b_subelement
                if not a_subelement or not b_subelement:
                    raise AssemblyCompileError(
                        ASSEMBLY_NATIVE_GEOMETRY_REQUIRED,
                        f"Native mate {mate['name']!r} is missing a resolved face for a/b.",
                        hint="Ensure assembly.geometry returns subelement face references for both ports.",
                        details={"mate": mate["name"]},
                        retryable=True,
                    )
                solved.add(mate["name"])
            else:
                missing_geometry.append(mate["name"])
        if missing_geometry:
            warnings.append(f"{WARN_GEOMETRY_UNAVAILABLE}:{','.join(missing_geometry)}")
        status = "pending" if geometry is None else ("solved" if len(solved) == len(mates) else "partial")
    else:
        frames = {part["ref"]: placement_to_frame(part["placement"]) for part in parts}
        for mate in order:
            if mate["type"] in DEFERRED_MATES:
                warnings.append(f"{WARN_MATE_NOT_SOLVED}:{mate['name']} ({mate['type']})")
                continue
            parent_local, a_subelement = _port_frame(geometry, mate["a"])
            child_local, b_subelement = _port_frame(geometry, mate["b"])
            if a_subelement:
                mate["a_subelement"] = a_subelement
            if b_subelement:
                mate["b_subelement"] = b_subelement
            if parent_local is None or child_local is None:
                missing_geometry.append(mate["name"])
                continue
            parent_global = frames[mate["a"].part].compose(parent_local)
            planar = mate["a"].kind == "planar" and mate["b"].kind == "planar"
            mirror = planar and not mate["reverse"]
            result = solve_rigid_mate(parent_global, child_local, offset=mate["offset"], mirror=mirror)
            frames[mate["b"].part] = result
            placements[mate["b"].part] = result.as_placement()
            solved.add(mate["name"])
            warnings.extend(
                contact_warnings(
                    parent_global,
                    result,
                    child_local,
                    offset=mate["offset"],
                    axial=mate["a"].kind == "axial",
                )
            )
        if missing_geometry:
            warnings.append(f"{WARN_GEOMETRY_UNAVAILABLE}:{','.join(missing_geometry)}")
        status = "solved" if len(solved) == len(mates) else "partial"
    return AssemblyPlan(
        spec=dict(spec),
        name=str(spec["name"]),
        backend=backend,
        requested_backend=requested,
        document=document or spec.get("document"),
        parts=parts,
        mates=mates,
        placements=placements,
        solved=solved,
        warnings=_dedupe(warnings),
        solver={"status": status, "backend": backend, "iterations": 0},
    )


def compile_assembly_payload(
    spec: Mapping[str, Any],
    *,
    geometry: Mapping[str, Any] | None = None,
    document: str | None = None,
) -> tuple[dict, AssemblyPlan]:
    """Convenience wrapper returning ``(bridge_payload, plan)``."""
    plan = compile_assembly(spec, geometry=geometry, document=document)
    return plan.payload(document), plan
