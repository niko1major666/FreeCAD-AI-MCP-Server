"""Assembly tools: assembly_create/add_joint/solve/inspect/list.

The MCP server validates an AssemblySpec, asks the bridge for part-local port
frames (semantic ports only, never Face/Edge indices), and sends the compiled
payload to the bridge. The bridge supports deterministic placement and native
Assembly Fixed/GroundedJoint (Phase 3.5). Native is explicit: backend='native'
requires fixed/plane_coincident with offset=0, a grounded part and resolved faces.
"""
from __future__ import annotations

import copy
from typing import Any

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import INVALID_PARAMS
from ..compiler.assembly_plan import AssemblyCompileError, compile_assembly
from .common import call


def _compile(spec: dict[str, Any], *, geometry: dict | None = None, document: str | None = None):
    try:
        return compile_assembly(spec, geometry=geometry, document=document)
    except AssemblyCompileError as exc:
        data = exc.as_dict()
        data["retryable"] = exc.retryable
        raise MCPError(INVALID_PARAMS, exc.message, data) from exc


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _port_keys(plan) -> dict[str, list[str]]:
    table: dict[str, set[str]] = {}
    for mate in plan.mates:
        for side in ("a", "b"):
            port = mate[side]
            key = f"{port.port}:{port.name}" if port.name else port.port
            table.setdefault(port.part, set()).add(key)
    return {ref: sorted(keys) for ref, keys in table.items()}


def _geometry_request(plan) -> dict[str, Any]:
    keys = _port_keys(plan)
    return {
        "document": plan.document,
        "parts": [
            {
                "ref": part["ref"],
                "source": part["source"],
                "ports": keys.get(part["ref"], []),
            }
            for part in plan.parts
        ],
    }


def _inject_placements(spec: dict[str, Any], details: dict[str, Any]) -> dict[str, Any]:
    """Use each part's document placement when the spec does not declare one."""
    prepared = copy.deepcopy(spec)
    declared = prepared.get("placements") or {}
    for part in prepared.get("parts") or []:
        ref = part.get("ref")
        if "placement" in part or ref in declared:
            continue
        detail = details.get(ref) or {}
        placement = detail.get("placement")
        if not placement:
            continue
        part["placement"] = {
            "position": list(placement.get("position") or [0.0, 0.0, 0.0]),
            "axis": list(placement.get("axis") or [0.0, 0.0, 1.0]),
            "angle_deg": float(placement.get("angle_deg") or 0.0),
        }
    return prepared


def _bridge_call(bridge, method: str, *, next_actions: list[str], **params: Any) -> dict:
    result = call(bridge, method, next_actions=next_actions, **params)
    if not result.get("ok", True):
        raise MCPError(
            INVALID_PARAMS,
            f"Bridge method {method} failed.",
            {"retryable": True, "details": result.get("data")},
        )
    return result


def _merge_warnings(result: dict, warnings: list[str]) -> dict:
    result["warnings"] = _dedupe(list(result.get("warnings") or []) + list(warnings or []))
    return result


def _prepare(spec: dict[str, Any], bridge, document: str | None, *, dry_run: bool = False):
    if not isinstance(spec, dict):
        raise MCPError(
            INVALID_PARAMS,
            "spec must be an AssemblySpec object.",
            {"retryable": False, "suggestion": "Read resource schema://assembly for the exact shape."},
        )
    # First compile validates schema/selectors/backend before the bridge is touched.
    plan = _compile(spec, document=document)
    if dry_run:
        return plan, [], []

    geometry_envelope = _bridge_call(
        bridge,
        "assembly.geometry",
        next_actions=[],
        **_geometry_request(plan),
    )
    data = geometry_envelope.get("data") or {}
    geometry = data.get("parts") or {}
    details = data.get("details") or {}
    geometry_warnings = list(geometry_envelope.get("warnings") or [])

    prepared = _inject_placements(spec, details)
    plan = _compile(prepared, geometry=geometry, document=document)
    plan.warnings = _dedupe(list(plan.warnings) + geometry_warnings)
    return plan, geometry, geometry_warnings


def _select_joint(joints: list[dict], selector: int | str | None) -> dict:
    if not joints:
        raise MCPError(
            INVALID_PARAMS,
            "AssemblySpec has no mates to add.",
            {"retryable": False, "suggestion": "Declare mates[] in the AssemblySpec first."},
        )
    names = [joint.get("name") for joint in joints]
    if selector is None:
        return joints[-1]
    if isinstance(selector, int) and not isinstance(selector, bool):
        if -len(joints) <= selector < len(joints):
            return joints[selector]
    else:
        for joint in joints:
            if joint.get("name") == str(selector):
                return joint
        text = str(selector)
        if text.lstrip("-").isdigit():
            index = int(text)
            if -len(joints) <= index < len(joints):
                return joints[index]
    raise MCPError(
        INVALID_PARAMS,
        f"Joint {selector!r} was not found in the compiled AssemblySpec.",
        {
            "retryable": False,
            "available_joints": names,
            "suggestion": "Pass a mate id from AssemblySpec.mates[] or a zero-based index.",
        },
    )


def register(mcp, bridge) -> None:
    @mcp.tool()
    def assembly_create(spec: dict[str, Any], document: str | None = None, dry_run: bool = False) -> dict:
        """Compile an AssemblySpec (placement or native backend) and build the assembly.

        Input:
          - spec: an AssemblySpec object (see resource schema://assembly). Parts reference
            existing document objects via `source` and mates use semantic ports such as
            topmost_planar_face, bottommost_planar_face, hole_axis or mount_face:<name>.
            backend='placement' (default/auto) applies deterministic placements;
            backend='native' creates GroundedJoint + Fixed joints for fixed/plane mates
            with offset=0 and at least one grounded part.
            Raw topology indices are rejected by the schema.
          - document: optional document Name; defaults to spec.document or the active document.
          - dry_run: when true the spec is compiled and returned without touching FreeCAD.
        Preconditions: every parts[].source already exists (model_create first); bridge reachable.
        Pipeline: JSON Schema validation, bridge geometry port inspection, compiler backend
        validation, then assembly container + placement or native joint execution.
        Returns: the standard MCP envelope with data {assembly, document, parts, joints,
        backend, placements, solver{status,backend,iterations}}; native results add
        `native{grounded,moved,solver_code}`; objects_created lists the assembly container,
        GroundedJoint and joint objects; objects_modified lists moved/grouped parts.
        Typical failures: ASSEMBLY_SCHEMA_INVALID, ASSEMBLY_SELECTOR_UNKNOWN_PORT,
        ASSEMBLY_NATIVE_UNSUPPORTED_MATE, ASSEMBLY_NATIVE_GROUND_REQUIRED,
        ASSEMBLY_GEOMETRY_UNAVAILABLE, NOT_FOUND (part source), CONNECTION_FAILED.
        """
        plan, _geometry, _warnings = _prepare(spec, bridge, document, dry_run=dry_run)
        if dry_run:
            return {
                "ok": True,
                "objects_created": [],
                "objects_modified": [],
                "warnings": list(plan.warnings),
                "next_actions": ["assembly_create"],
                "data": {
                    "dry_run": True,
                    "plan": plan.summary(),
                    "payload": plan.payload(document),
                },
            }
        result = _bridge_call(
            bridge,
            "assembly.create",
            next_actions=["assembly_inspect", "assembly_solve"],
            payload=plan.payload(document),
        )
        return _merge_warnings(result, plan.warnings)

    @mcp.tool()
    def assembly_add_joint(
        spec: dict[str, Any],
        assembly: str | None = None,
        joint: int | str | None = None,
        document: str | None = None,
    ) -> dict:
        """Add one compiled mate record to an existing placement or native assembly.

        Input:
          - spec: the full AssemblySpec (schema://assembly) for the assembly, including
            all parts and mates; geometry is inspected through the bridge.
          - assembly: assembly container Name; defaults to spec.name.
          - joint: mate id or zero-based index to add; defaults to the last compiled mate.
          - document: optional document Name; defaults to spec.document or the active document.
        Preconditions: assembly_create has created the container (or pass all parts[]);
        every part source still exists. Native requires a native-created assembly.
        Pipeline: recompile the spec with fresh port geometry, select one joint, then
        record it and either re-apply placements (placement) or create a Fixed joint and
        run AssemblyObject.solve (native).
        Returns: the standard MCP envelope with data {assembly, joint, parts, backend,
        placements, solver{status,backend,iterations}}; native adds native{moved,solver_code}.
        Typical failures: ASSEMBLY_SCHEMA_INVALID, NOT_FOUND (assembly/part), CONFLICT,
        ASSEMBLY_NATIVE_UNSUPPORTED_MATE, CONNECTION_FAILED.
        """
        plan, _geometry, _warnings = _prepare(spec, bridge, document)
        payload = plan.payload(document)
        selected = _select_joint(payload["joints"], joint)
        result = _bridge_call(
            bridge,
            "assembly.add_joint",
            next_actions=["assembly_solve", "assembly_inspect"],
            assembly=assembly or plan.name,
            joint=selected,
            parts=[
                {"ref": part["ref"], "source": part["source"], "grounded": part["grounded"]}
                for part in plan.parts
            ],
            placements=plan.placements,
            backend=plan.backend,
            warnings=plan.warnings,
            document=plan.document,
        )
        return _merge_warnings(result, plan.warnings)

    @mcp.tool()
    def assembly_solve(assembly: str, document: str | None = None, store_prev: bool = False) -> dict:
        """Re-apply/verify a placement solution or run the native Assembly solver.

        Input:
          - assembly: assembly container Name returned by assembly_list/assembly_create.
          - document: optional document Name; defaults to the active document.
          - store_prev: include the placements read before solving/re-applying.
        Preconditions: assembly_create/assembly_add_joint has stored parts/joints.
        Returns: the standard MCP envelope with data {assembly, backend, placements,
        solver{status,backend,iterations}}; previous placements when store_prev is true.
        Placement re-applies stored placements; native calls AssemblyObject.solve and
        reports native{solver_code}.
        Typical failures: NOT_FOUND (assembly), CONFLICT (no stored solution),
        PLACEMENT_MISMATCH warnings (placement part moved outside the bridge),
        OPERATION_FAILED (native solver nonzero), CONNECTION_FAILED.
        """
        return _bridge_call(
            bridge,
            "assembly.solve",
            next_actions=["assembly_inspect"],
            assembly=assembly,
            document=document,
            store_prev=store_prev,
        )

    @mcp.tool()
    def assembly_inspect(assembly: str, document: str | None = None) -> dict:
        """Report an assembly's parts, joint records, placements and solver state.

        Input:
          - assembly: assembly container Name returned by assembly_list.
          - document: optional document Name; defaults to the active document.
        Preconditions: the assembly exists.
        Returns: the standard MCP envelope with data {assembly, parts[{ref,source,label,
        grounded,placement}], joints[{name,type,a,b,...}], backend, solver}.
        Typical failures: NOT_FOUND, CONNECTION_FAILED.
        No raw face/edge indices are returned; joint refs stay semantic.
        """
        return _bridge_call(
            bridge,
            "assembly.inspect",
            next_actions=["assembly_list", "assembly_add_joint"],
            assembly=assembly,
            document=document,
        )

    @mcp.tool()
    def assembly_list(document: str | None = None) -> dict:
        """List assembly containers in a document.

        Input:
          - document: optional document Name; defaults to the active document.
        Preconditions: a document is open.
        Returns: the standard MCP envelope with data {document, assemblies[{name,label,
        type,parts,joints,backend}]}.
        Typical failures: NO_DOCUMENT, NOT_FOUND, CONNECTION_FAILED.
        """
        return _bridge_call(
            bridge,
            "assembly.list",
            next_actions=["assembly_inspect"],
            document=document,
        )

