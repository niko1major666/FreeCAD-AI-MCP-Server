"""Semantic selector parsing and resolution.

Public contract: raw topology indices (Face6 / Edge12 / Vertex5) are never accepted.
Only the grammar below is valid; anything else fails with a structured error that
lists the selectors that *are* available in the current context.

Grammar
-------
``sketch:<name>``                          a declared sketch
``hole:<name>:inner_cylindrical``          the inner cylindrical face of a pocket sketch
``topmost_planar_face``                    largest +Z planar face of the solid
``bottom_planar_face``                     largest -Z planar face of the solid
``face:normal=+Z,largest``                 generic planar-face rule
``all_vertical_edges``                     every edge parallel to +Z
``all_vertical_edges_of_hole``             vertical edges adjacent to cylindrical faces

Importing this module must not require FreeCAD.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

SELECTOR_SYNTAX = "SELECTOR_SYNTAX"
SELECTOR_NOT_FOUND = "SELECTOR_NOT_FOUND"
SELECTOR_WRONG_TYPE = "SELECTOR_WRONG_TYPE"

FACE_SELECTORS = ("topmost_planar_face", "bottom_planar_face")
EDGE_SELECTORS = ("all_vertical_edges", "all_vertical_edges_of_hole")
HOLE_FACE_SUFFIX = "inner_cylindrical"
NORMALS = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
PREDICATES = ("largest", "smallest", "all")

_SKETCH_HINT = "Reference a sketch declared in FeatureSpec.sketches, e.g. 'sketch:base_profile'."


class SelectorError(ValueError):
    """Structured selector failure (parsing or resolution)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        selector: str | None = None,
        available: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.selector = selector
        self.available = list(available or [])

    def as_dict(self) -> dict:
        data: dict = {"code": self.code, "message": self.message}
        if self.selector is not None:
            data["selector"] = self.selector
        if self.hint:
            data["hint"] = self.hint
        if self.available:
            data["available_selectors"] = list(self.available)
        return data


@dataclass(frozen=True)
class Selector:
    text: str
    kind: str  # sketch | hole_face | face | face_rule | edge_set
    name: str | None = None
    normal: str | None = None
    predicate: str | None = None

    def as_dict(self) -> dict:
        data: dict = {"selector": self.text, "kind": self.kind}
        if self.name is not None:
            data["name"] = self.name
        if self.normal is not None:
            data["normal"] = self.normal
        if self.predicate is not None:
            data["predicate"] = self.predicate
        return data


@dataclass
class ModelContext:
    """Everything the resolver needs to know; no FreeCAD objects involved."""

    sketches: dict[str, str] = field(default_factory=dict)  # name -> "profile" | "hole"
    solid: bool = False

    def add_sketch(self, name: str, role: str = "profile") -> None:
        self.sketches[name] = role

    @property
    def holes(self) -> list[str]:
        return sorted(name for name, role in self.sketches.items() if role == "hole")

    def available_selectors(self) -> list[str]:
        available = [f"sketch:{name}" for name in sorted(self.sketches)]
        if self.solid:
            available.extend(FACE_SELECTORS)
            available.append("face:normal=+Z,largest")
            available.append("all_vertical_edges")
        available.extend(f"hole:{name}:{HOLE_FACE_SUFFIX}" for name in self.holes)
        if self.holes:
            available.append("all_vertical_edges_of_hole")
        return available


def _syntax(text: str, message: str, *, hint: str | None = None) -> SelectorError:
    return SelectorError(SELECTOR_SYNTAX, message, hint=hint, selector=text)


def _validate_name(text: str, name: str, kind: str) -> str:
    if not NAME_PATTERN.match(name):
        raise _syntax(
            text,
            f"Invalid {kind} name {name!r}: expected ^[A-Za-z_][A-Za-z0-9_]{{0,63}}$",
            hint="Names are ASCII identifiers starting with a letter or underscore; "
            "reference a sketch declared in FeatureSpec.sketches.",
        )
    return name


def _parse_face_rule(text: str, rest: str) -> Selector:
    normal: str | None = None
    predicate: str | None = None
    for token in [item.strip() for item in rest.split(",") if item.strip()]:
        if token.startswith("normal="):
            value = token.split("=", 1)[1].strip().upper()
            if value not in NORMALS:
                raise _syntax(text, f"Unsupported normal {value!r}; use one of {', '.join(NORMALS)}.")
            normal = value
        elif token in PREDICATES:
            predicate = token
        else:
            raise _syntax(
                text,
                f"Unsupported face rule token {token!r}.",
                hint="Expected 'normal=+Z' and/or one of largest, smallest, all, e.g. 'face:normal=+Z,largest'.",
            )
    if normal is None:
        raise _syntax(text, "Face rule requires a normal, e.g. 'face:normal=+Z,largest'.")
    return Selector(text=text, kind="face_rule", normal=normal, predicate=predicate or "largest")


def parse_selector(text: str) -> Selector:
    """Parse a semantic selector string. Raises :class:`SelectorError` on failure."""
    if not isinstance(text, str):
        raise SelectorError(SELECTOR_SYNTAX, "Selector must be a string.", selector=str(text))
    value = text.strip()
    if not value:
        raise _syntax(value, "Selector is empty.", hint="Use e.g. 'sketch:base_profile' or 'topmost_planar_face'.")
    if value in FACE_SELECTORS:
        return Selector(text=value, kind="face", name=value)
    if value in EDGE_SELECTORS:
        return Selector(text=value, kind="edge_set", name=value)

    kind, _, rest = value.partition(":")
    if kind == "sketch":
        return Selector(text=value, kind="sketch", name=_validate_name(value, rest, "sketch"))
    if kind == "hole":
        parts = value.split(":")
        if len(parts) != 3:
            raise _syntax(
                value,
                f"Malformed hole selector {value!r}.",
                hint=f"Expected 'hole:<sketch_name>:{HOLE_FACE_SUFFIX}'.",
            )
        name = _validate_name(value, parts[1], "hole sketch")
        if parts[2] != HOLE_FACE_SUFFIX:
            raise _syntax(
                value,
                f"Unsupported hole surface {parts[2]!r}.",
                hint=f"Only '{HOLE_FACE_SUFFIX}' is supported in Phase 2.",
            )
        return Selector(text=value, kind="hole_face", name=name)
    if kind == "face":
        return _parse_face_rule(value, rest)
    raise _syntax(
        value,
        f"Unknown selector {value!r}.",
        hint="Supported: sketch:<name>, hole:<name>:inner_cylindrical, topmost_planar_face, "
        "bottom_planar_face, face:normal=+Z,largest, all_vertical_edges, all_vertical_edges_of_hole.",
    )


def resolve_selector(text: str, context: ModelContext) -> dict:
    """Parse and resolve *text* against *context* (existence only, no geometry)."""
    selector = parse_selector(text)
    available = context.available_selectors()
    if selector.kind == "sketch":
        if selector.name not in context.sketches:
            raise SelectorError(
                SELECTOR_NOT_FOUND,
                f"Selector {text!r} does not match any declared sketch.",
                selector=text,
                hint=_SKETCH_HINT,
                available=available,
            )
        return {**selector.as_dict(), "sketch": selector.name, "role": context.sketches[selector.name]}
    if selector.kind == "hole_face":
        if selector.name not in context.holes:
            raise SelectorError(
                SELECTOR_NOT_FOUND,
                f"Selector {text!r} does not match any hole.",
                selector=text,
                hint="Declare the hole as a sketch and cut it with a 'pocket' operation before referencing it.",
                available=available,
            )
        return {**selector.as_dict(), "sketch": selector.name}
    if selector.kind == "edge_set":
        if not context.solid or (selector.name == "all_vertical_edges_of_hole" and not context.holes):
            raise SelectorError(
                SELECTOR_NOT_FOUND,
                f"Selector {text!r} needs a solid with at least one hole.",
                selector=text,
                hint="Create the base pad (and at least one pocket) before referencing hole edges.",
                available=available,
            )
        return selector.as_dict()
    if not context.solid:
        raise SelectorError(
            SELECTOR_NOT_FOUND,
            f"Selector {text!r} needs an existing solid.",
            selector=text,
            hint="Create the base pad before referencing faces.",
            available=available,
        )
    return selector.as_dict()


def resolve_edge_selector(text: str, context: ModelContext) -> dict:
    """Resolve an edge selector used by fillet/chamfer operations."""
    selector = parse_selector(text)
    if selector.kind != "edge_set":
        raise SelectorError(
            SELECTOR_WRONG_TYPE,
            f"Selector {text!r} is not an edge selector.",
            selector=text,
            hint=f"Fillet/chamfer accept only: {', '.join(EDGE_SELECTORS)}.",
            available=list(EDGE_SELECTORS),
        )
    return resolve_selector(text, context)
