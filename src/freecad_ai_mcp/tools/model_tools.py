"""Prismatic model tools: model_create, model_modify, model_inspect, model_list."""
from __future__ import annotations

from typing import Any

from mcp.shared.exceptions import MCPError

from ..bridge.protocol import INVALID_PARAMS
from ..compiler.feature_patch import apply_feature_patch
from ..compiler.plan import CompileError, compile_spec
from .common import call


def _compile(spec: dict[str, Any], document: str | None):
    try:
        return compile_spec(spec, document=document)
    except CompileError as exc:
        data = exc.as_dict()
        data["retryable"] = False
        raise MCPError(INVALID_PARAMS, exc.message, data) from exc


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def register(mcp, bridge) -> None:
    @mcp.tool()
    def model_create(
        spec: dict[str, Any],
        document: str | None = None,
        dry_run: bool = False,
        reuse: bool = False,
    ) -> dict:
        """Compile a FeatureSpec and build the PartDesign feature tree.

        Input:
          - spec: a FeatureSpec object (see resource schema://feature). Phase 2 accepts
            type="prismatic" with a `sketches` array (name, plane, geometry, constraints)
            and operations pad / pocket / fillet / chamfer. Operations reference sketches
            by name with semantic selectors, for example "sketch:base_profile".
            Fillet and chamfer take an edge selector such as "all_vertical_edges" or
            "all_vertical_edges_of_hole".
          - document: optional document Name; defaults to the active document, and a new
            document is created when none is open.
          - dry_run: when true the spec is compiled and returned without touching FreeCAD.
          - reuse: rebuild features on an existing PartDesign Body with the same spec.name
            instead of creating a suffixed Body. Preserves the Body identity used by
            assemblies/drawings.
        Preconditions: the bridge is reachable for non dry-run calls.
        Pipeline: JSON Schema validation, selector resolution, geometry feasibility,
        PartDesign build (Body + Sketch + Pad/Pocket/Fillet/Chamfer), recompute, shape check.
        Returns: the standard MCP envelope with data {document, object, shape, valid,
        sketches, features, selectors, warnings, dry_run}; objects_created lists every new
        FreeCAD object Name.
        Typical failures: SCHEMA_INVALID, SELECTOR_NOT_FOUND / SELECTOR_SYNTAX,
        GEOMETRY_INFEASIBLE, UNSUPPORTED_TYPE (non-prismatic), CONNECTION_FAILED.
        Raw topology indices are never accepted as selectors.
        """
        plan = _compile(spec, document)
        payload = plan.payload(document)
        if reuse:
            payload["reuse"] = True
        if dry_run:
            return {
                "ok": True,
                "objects_created": [],
                "objects_modified": [],
                "warnings": plan.warnings,
                "next_actions": ["model_create"],
                "data": {"dry_run": True, "plan": plan.summary(), "payload": payload},
            }
        return call(
            bridge,
            "model.create",
            payload=payload,
            next_actions=["model_inspect"],
        )

    @mcp.tool()
    def model_modify(
        object: str,
        patch: dict[str, Any],
        document: str | None = None,
        dry_run: bool = False,
    ) -> dict:
        """Apply an incremental FeatureSpec patch to an existing PartDesign Body.

        Input:
          - object: existing PartDesign Body Name (model_inspect/model_list).
          - patch: object with optional parameters/sketches/operations/output/base_plane.
            parameters are merged (e.g. {"height": 20, "hole_diameter": 12}); length/width
            update the first rectangle profile, height updates the first pad, and hole
            diameter/radius updates the first pocket circle. sketches may be a name->partial
            object or a full list. operations replaces the operation array.
          - document: optional document Name; defaults to the active document.
          - dry_run: compile the patched spec without rebuilding FreeCAD objects.
        Preconditions: the Body was created by model_create and carries a stored
        feature_spec; model_inspect exposes it.
        Pipeline: fetch stored spec -> merge patch -> Schema/feasibility compile ->
        remove old Body child features -> rebuild sketches/features on the same Body.
        Returns: the standard MCP envelope with data {object, shape, valid, sketches,
        features, selectors, feature_spec, patch_warnings}; the Body Name is preserved.
        Typical failures: NOT_FOUND, SPEC_NOT_FOUND, PATCH_INVALID, PATCH_UNKNOWN_FIELD,
        GEOMETRY_INFEASIBLE, CONNECTION_FAILED.
        """
        current = call(bridge, "model.spec", object=object, document=document, next_actions=[])
        spec = (current.get("data") or {}).get("spec")
        if not spec:
            raise MCPError(
                INVALID_PARAMS,
                f"No stored FeatureSpec was found for {object!r}.",
                {
                    "code": "SPEC_NOT_FOUND",
                    "retryable": False,
                    "suggestion": "Recreate the Body with model_create so it stores its FeatureSpec, then retry.",
                },
            )
        try:
            patched, patch_warnings = apply_feature_patch(spec, patch)
        except CompileError as exc:
            data = exc.as_dict()
            data["retryable"] = False
            raise MCPError(INVALID_PARAMS, exc.message, data) from exc
        plan = _compile(patched, document)
        payload = plan.payload(document)
        if dry_run:
            return {
                "ok": True,
                "objects_created": [],
                "objects_modified": [],
                "warnings": _dedupe(list(plan.warnings) + patch_warnings),
                "next_actions": ["model_modify"],
                "data": {
                    "dry_run": True,
                    "plan": plan.summary(),
                    "payload": payload,
                    "patch_warnings": patch_warnings,
                },
            }
        result = call(
            bridge,
            "model.modify",
            object=object,
            payload=payload,
            next_actions=["model_inspect", "assembly_solve", "drawing_create"],
        )
        result["warnings"] = _dedupe(
            list(result.get("warnings") or []) + list(plan.warnings) + patch_warnings
        )
        return result


    @mcp.tool()
    def model_inspect(
        object: str | None = None,
        document: str | None = None,
        include_shape: bool = True,
    ) -> dict:
        """Summarise one part: feature tree, parameters, topology counts and B-Rep validity.

        Input:
          - object: optional object Name of the Body or Part feature; defaults to the first
            solid model in the active document.
          - document: optional document Name; defaults to the active document.
          - include_shape: include B-Rep validity and topology counts (default true).
        Preconditions: the document and object exist (call model_list first).
        Returns: the standard MCP envelope with data {document, model}; model holds name,
        label, type, shape summary (valid, solids, faces, edges, volume, bbox), features
        and the semantic `selectors` that can be used in the next FeatureSpec. When the
        Body carries stored metadata, `feature_spec` is returned for model_modify patches.
        Typical failures: NO_DOCUMENT, NOT_FOUND (unknown document or object),
        CONNECTION_FAILED.
        The response never exposes raw face or edge indices; use the advertised selectors.
        """
        return call(
            bridge,
            "model.inspect",
            object=object,
            document=document,
            include_shape=include_shape,
            next_actions=["model_list", "model_create"],
        )

    @mcp.tool()
    def model_list(document: str | None = None, include_shape: bool = False) -> dict:
        """List model objects (Bodies, sketches, Part features) of a document.

        Input:
          - document: optional document Name; defaults to the active document.
          - include_shape: include B-Rep validity for every object (default false).
        Preconditions: a document is open.
        Returns: the standard MCP envelope with data {document, objects, tree, active};
        each object has name, label, type, parent, role and an optional shape summary.
        Typical failures: NO_DOCUMENT, NOT_FOUND, CONNECTION_FAILED.
        """
        return call(
            bridge,
            "model.list",
            document=document,
            include_shape=include_shape,
            next_actions=["model_inspect"],
        )
