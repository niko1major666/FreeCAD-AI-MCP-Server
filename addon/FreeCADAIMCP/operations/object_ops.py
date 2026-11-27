"""Object property and deletion operations."""
from __future__ import annotations

import FreeCAD  # type: ignore

from ..protocol import CONFLICT, GUI_REQUIRED, INVALID_PARAMS, NOT_FOUND, OPERATION_FAILED, ProtocolError
from .helpers import apply_placement, mutating, placement_to_dict, properties_summary, require_confirm, to_jsonable
from .registry import method

ALLOWED_TYPES = {
    "App::PropertyBool",
    "App::PropertyInteger",
    "App::PropertyFloat",
    "App::PropertyString",
    "App::PropertyLength",
    "App::PropertyDistance",
    "App::PropertyAngle",
    "App::PropertyPercent",
    "App::PropertyQuantity",
    "App::PropertyEnumeration",
}


@method("object.properties")
def properties(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["name"])
    return {"object": obj.Name, "type": obj.TypeId, "properties": properties_summary(obj)}


@method("object.set_property")
@mutating()
def set_property(ctx, params):
    doc = ctx.active_document(params.get("document"))
    obj = ctx.get_object(doc, params["name"])
    prop = str(params.get("property", ""))
    value = params.get("value")
    if not prop:
        raise ProtocolError(INVALID_PARAMS, "property is required")

    if prop == "Label":
        obj.Label = str(value)
        return {"object": obj.Name, "property": prop, "value": obj.Label}

    if prop == "Placement":
        if not isinstance(value, dict):
            raise ProtocolError(INVALID_PARAMS, "Placement value must be an object with position/rotation")
        apply_placement(obj, value)
        doc.recompute()
        return {"object": obj.Name, "property": prop, "value": placement_to_dict(obj.Placement)}

    if prop == "Visibility":
        if not FreeCAD.GuiUp:
            raise ProtocolError(GUI_REQUIRED, "Visibility requires the FreeCAD GUI")
        obj.ViewObject.Visibility = bool(value)
        return {"object": obj.Name, "property": prop, "value": bool(obj.ViewObject.Visibility)}

    if prop not in getattr(obj, "PropertiesList", []):
        raise ProtocolError(NOT_FOUND, f"Property not found: {prop}")
    type_id = obj.getTypeIdOfProperty(prop)
    if type_id not in ALLOWED_TYPES:
        raise ProtocolError(
            INVALID_PARAMS,
            f"Property type is not settable through the AI layer: {type_id}",
            {"property": prop, "allowed_types": sorted(ALLOWED_TYPES)},
        )
    try:
        setattr(obj, prop, value)
    except Exception as exc:
        raise ProtocolError(OPERATION_FAILED, f"Could not set {prop}: {exc}") from exc
    doc.recompute()
    return {"object": obj.Name, "property": prop, "type": type_id, "value": to_jsonable(getattr(obj, prop))}


@method("object.delete")
@mutating()
def delete(ctx, params):
    doc = ctx.active_document(params.get("document"))
    require_confirm(params, "object.delete")
    obj = ctx.get_object(doc, params["name"])
    dependents = [item.Name for item in getattr(obj, "InList", [])]
    if dependents and not bool(params.get("force", False)):
        raise ProtocolError(
            CONFLICT,
            "Object has dependents; pass force=true to delete anyway",
            {"object": obj.Name, "dependents": dependents},
        )
    name = obj.Name
    doc.removeObject(name)
    doc.recompute()
    return {"deleted": name, "dependents": dependents}
