"""Semantic assembly port selectors (``<part_ref>:<port>``).

Public contract: mates reference *semantic ports* of parts declared in
``AssemblySpec.parts[].ref``; raw topology indices (``Face6`` / ``Edge12`` /
``Vertex3``) are rejected with :data:`ASSEMBLY_RAW_TOPOLOGY`.

Grammar
-------
``plate:topmost_planar_face``       largest +Z planar face (alias ``top_face``)
``plate:bottommost_planar_face``    largest -Z planar face (alias ``bottom_face``)
``plate:mount_face:boss``           named planar mount face from a FeatureSpec
``shaft:hole_axis``                 narrowest/longest cylindrical face axis
``shaft:cylindrical_face``          widest cylindrical face
``pin:pin_axis``                    axis of the named pin feature

Importing this module must not require FreeCAD.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_LOWER_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_RAW_TOPOLOGY = re.compile(r"(?i)(?:^|:)(?:face|edge|vertex|wire|shell|solid)\d*$")
_TOPOLOGY_TOKEN = re.compile(r"(?i)\b(?:face|edge|vertex|wire|shell|solid)\s*\d+\b")

ASSEMBLY_SELECTOR_SYNTAX = "ASSEMBLY_SELECTOR_SYNTAX"
ASSEMBLY_SELECTOR_UNKNOWN_PORT = "ASSEMBLY_SELECTOR_UNKNOWN_PORT"
ASSEMBLY_PART_UNKNOWN = "ASSEMBLY_PART_UNKNOWN"
ASSEMBLY_RAW_TOPOLOGY = "ASSEMBLY_RAW_TOPOLOGY"

# port name -> (kind, canonical port, normal hint)
PORT_SPECS: dict[str, tuple[str, str, str | None]] = {
    "top_face": ("planar", "topmost_planar_face", "+Z"),
    "topmost_planar_face": ("planar", "topmost_planar_face", "+Z"),
    "bottom_face": ("planar", "bottommost_planar_face", "-Z"),
    "bottommost_planar_face": ("planar", "bottommost_planar_face", "-Z"),
    "hole_axis": ("axial", "hole_axis", None),
    "cylindrical_face": ("axial", "cylindrical_face", None),
    "pin_axis": ("axial", "pin_axis", None),
}
NAMED_PORT = "mount_face"
NAMED_KIND = "named_planar"

PORT_HINT = (
    "Use '<part_ref>:<port>' with port in "
    "topmost_planar_face, bottommost_planar_face, mount_face:<name>, hole_axis, "
    "cylindrical_face, pin_axis (aliases top_face / bottom_face)."
)


class AssemblySelectorError(ValueError):
    """Structured assembly selector failure (parsing or resolution)."""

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
class PartPort:
    """A parsed ``part:port`` reference; still unresolved against geometry."""

    text: str
    part: str
    port: str
    kind: str  # planar | axial | named_planar
    normal: str | None = None
    name: str | None = None

    def as_dict(self) -> dict:
        data: dict = {"part": self.part, "port": self.port, "kind": self.kind}
        if self.normal is not None:
            data["normal"] = self.normal
        if self.name is not None:
            data["name"] = self.name
        return data


@dataclass
class AssemblyContext:
    """Parts known to the resolver; no FreeCAD objects involved."""

    parts: dict[str, dict] = field(default_factory=dict)  # ref -> {"source", "grounded"}

    def add_part(self, ref: str, source: str | None = None, grounded: bool = False) -> None:
        self.parts[ref] = {"source": source or ref, "grounded": bool(grounded)}

    def available_selectors(self) -> list[str]:
        return [
            f"{ref}:{line.split(':', 1)[1]}" for ref in sorted(self.parts) for line in available_ports(ref)
        ]

    def available_parts(self) -> list[str]:
        return sorted(self.parts)


def available_ports(part: str) -> list[str]:
    return [
        f"{part}:topmost_planar_face",
        f"{part}:bottommost_planar_face",
        f"{part}:mount_face:<name>",
        f"{part}:hole_axis",
        f"{part}:cylindrical_face",
        f"{part}:pin_axis",
    ]
def _syntax(text: str, message: str, *, hint: str | None = None) -> AssemblySelectorError:
    return AssemblySelectorError(ASSEMBLY_SELECTOR_SYNTAX, message, hint=hint, selector=text)


def parse_port_ref(text: str) -> PartPort:
    """Parse ``<part_ref>:<port>``. Raises :class:`AssemblySelectorError`."""
    if not isinstance(text, str):
        raise AssemblySelectorError(
            ASSEMBLY_SELECTOR_SYNTAX, "Assembly port reference must be a string.", selector=str(text)
        )
    value = text.strip()
    if not value:
        raise _syntax(value, "Assembly port reference is empty.", hint=PORT_HINT)
    if _TOPOLOGY_TOKEN.search(value) or _RAW_TOPOLOGY.search(value):
        raise AssemblySelectorError(
            ASSEMBLY_RAW_TOPOLOGY,
            f"{value!r} names raw topology; assemblies only accept semantic ports.",
            selector=value,
            hint="Replace FaceN/EdgeN with a semantic port such as 'topmost_planar_face' or 'hole_axis'.",
        )
    segments = value.split(":")
    if len(segments) < 2:
        raise _syntax(value, f"{value!r} is missing the ':port' suffix.", hint=PORT_HINT)
    part = segments[0]
    if not NAME_PATTERN.match(part):
        raise _syntax(
            value,
            f"Invalid part ref {part!r}: expected ^[A-Za-z_][A-Za-z0-9_]{{0,63}}$.",
            hint="part_ref must equal one of AssemblySpec.parts[].ref.",
        )
    port = segments[1]
    if not _LOWER_NAME.match(port):
        raise _syntax(value, f"Invalid port token {port!r}: ports are lowercase snake_case.", hint=PORT_HINT)
    if port == NAMED_PORT:
        if len(segments) != 3:
            raise _syntax(
                value,
                f"{value!r} must name a mount face, e.g. 'plate:mount_face:boss'.",
                hint="mount_face requires exactly one <name> segment.",
            )
        name = segments[2]
        if not NAME_PATTERN.match(name):
            raise _syntax(value, f"Invalid mount face name {name!r}.", hint="Mount face names are ASCII identifiers.")
        return PartPort(text=value, part=part, port=NAMED_PORT, kind=NAMED_KIND, name=name)
    if len(segments) != 2:
        raise _syntax(value, f"{value!r} has too many segments for port {port!r}.", hint=PORT_HINT)
    if port not in PORT_SPECS:
        raise AssemblySelectorError(
            ASSEMBLY_SELECTOR_UNKNOWN_PORT,
            f"Unknown assembly port {port!r}.",
            selector=value,
            hint=PORT_HINT,
            available=available_ports(part),
        )
    kind, canonical, normal = PORT_SPECS[port]
    return PartPort(text=value, part=part, port=canonical, kind=kind, normal=normal)


def resolve_port_ref(text: str, context: AssemblyContext) -> PartPort:
    """Parse and resolve *text* against *context* (part existence only, no geometry)."""
    port = parse_port_ref(text)
    if port.part not in context.parts:
        raise AssemblySelectorError(
            ASSEMBLY_PART_UNKNOWN,
            f"Part ref {port.part!r} is not declared in AssemblySpec.parts.",
            selector=text,
            hint=(
                f"Declare {{'ref': {port.part!r}, 'source': <doc object>}} in parts[]; "
                f"known parts: {', '.join(context.available_parts()) or '<none>'}."
            ),
            available=context.available_selectors(),
        )
    return port

