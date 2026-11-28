"""Rigid-frame math for the placement backend (pure Python, no FreeCAD).

A :class:`Frame` is an orthonormal coordinate system in part-local or global
space. Placement composition follows ``docs/PHASE_3_PLAN.md`` §7 step 3::

    child.global = target_frame * child_port_frame.inverse()

where ``target_frame`` is the parent port frame, mirrored for contact and
translated by ``offset`` along the parent normal.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import acos, cos, degrees, pi, radians, sin
from typing import Any, Sequence

Vec3 = tuple[float, float, float]
TOL = 1e-9


def _vec(value: Sequence[float]) -> Vec3:
    if len(value) != 3:
        raise ValueError(f"expected 3 coordinates, got {len(value)}")
    return (float(value[0]), float(value[1]), float(value[2]))


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _scale(a: Sequence[float], k: float) -> Vec3:
    return (a[0] * k, a[1] * k, a[2] * k)


def _add(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Sequence[float], b: Sequence[float]) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _norm(a: Sequence[float]) -> float:
    return _dot(a, a) ** 0.5


def _normalize(a: Sequence[float], label: str = "direction") -> Vec3:
    length = _norm(a)
    if length < TOL:
        raise ValueError(f"cannot normalise zero-length {label}")
    return _scale(a, 1.0 / length)


def _clean(value: float) -> float:
    return round(float(value), 12) + 0.0


@dataclass(frozen=True)
class Frame:
    """Right-handed frame: `origin` plus orthonormal basis vectors x, y, z."""

    origin: Vec3
    x: Vec3
    y: Vec3
    z: Vec3

    @classmethod
    def from_z(cls, origin: Sequence[float], z: Sequence[float], x_hint: Sequence[float] | None = None) -> "Frame":
        axis = _normalize(z, "port normal")
        hint = _vec(x_hint) if x_hint is not None else ((1.0, 0.0, 0.0) if abs(axis[0]) < 0.9 else (0.0, 1.0, 0.0))
        projected = _sub(hint, _scale(axis, _dot(hint, axis)))
        if _norm(projected) < 1e-6:
            projected = _sub((0.0, 1.0, 0.0), _scale(axis, _dot((0.0, 1.0, 0.0), axis)))
        xx = _normalize(projected, "port x axis")
        return cls(_vec(origin), xx, _cross(axis, xx), axis)

    def transform_vector(self, v: Sequence[float]) -> Vec3:
        return _add(_add(_scale(self.x, v[0]), _scale(self.y, v[1])), _scale(self.z, v[2]))

    def transform_point(self, p: Sequence[float]) -> Vec3:
        return _add(self.origin, self.transform_vector(p))

    def compose(self, other: "Frame") -> "Frame":
        """Return ``self`` applied *after* ``other`` (matrix product self * other)."""
        return Frame(
            origin=self.transform_point(other.origin),
            x=self.transform_vector(other.x),
            y=self.transform_vector(other.y),
            z=self.transform_vector(other.z),
        )

    def inverse(self) -> "Frame":
        return Frame(
            origin=(-_dot(self.x, self.origin), -_dot(self.y, self.origin), -_dot(self.z, self.origin)),
            x=(self.x[0], self.y[0], self.z[0]),
            y=(self.x[1], self.y[1], self.z[1]),
            z=(self.x[2], self.y[2], self.z[2]),
        )

    def with_flipped_normal(self) -> "Frame":
        """Rotate 180 deg about local x (legacy name: mirror the contact normal)."""
        return Frame(origin=self.origin, x=self.x, y=_scale(self.y, -1.0), z=_scale(self.z, -1.0))

    def moved(self, delta: Sequence[float]) -> "Frame":
        return Frame(origin=_add(self.origin, _vec(delta)), x=self.x, y=self.y, z=self.z)

    def as_placement(self) -> dict[str, Any]:
        return frame_to_placement(self)


def placement_to_frame(placement: dict[str, Any] | None) -> Frame:
    """Convert ``{position, axis, angle_deg}`` into a :class:`Frame`."""
    if not placement:
        return IDENTITY
    position = _vec(placement.get("position") or (0.0, 0.0, 0.0))
    axis = _normalize(placement.get("axis") or (0.0, 0.0, 1.0), "placement axis")
    angle = radians(float(placement.get("angle_deg") or 0.0))
    ca, sa = cos(angle), sin(angle)

    def rotate(v: Sequence[float]) -> Vec3:
        return _add(_add(_scale(v, ca), _scale(_cross(axis, v), sa)), _scale(axis, _dot(axis, v) * (1.0 - ca)))

    return Frame(position, rotate((1.0, 0.0, 0.0)), rotate((0.0, 1.0, 0.0)), rotate((0.0, 0.0, 1.0)))


def frame_to_placement(frame: Frame) -> dict[str, Any]:
    """Convert a :class:`Frame` into ``{position, axis, angle_deg}`` (deterministic)."""
    trace = frame.x[0] + frame.y[1] + frame.z[2]
    cos_angle = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    angle = acos(cos_angle)
    if angle < 1e-9:
        axis: Vec3 = (0.0, 0.0, 1.0)
        angle = 0.0
    elif pi - angle < 1e-6:
        diagonals = (frame.x[0] + 1.0, frame.y[1] + 1.0, frame.z[2] + 1.0)
        pick = diagonals.index(max(diagonals))
        column = ((frame.x[0] + 1.0, frame.x[1], frame.x[2]),
                  (frame.y[0], frame.y[1] + 1.0, frame.y[2]),
                  (frame.z[0], frame.z[1], frame.z[2] + 1.0))[pick]
        axis = _normalize(column, "rotation axis")
    else:
        skew = (frame.y[2] - frame.z[1], frame.z[0] - frame.x[2], frame.x[1] - frame.y[0])
        axis = _normalize(_scale(skew, 1.0 / (2.0 * sin(angle))), "rotation axis")
    return {
        "position": [_clean(v) for v in frame.origin],
        "axis": [_clean(v) for v in axis],
        "angle_deg": _clean(degrees(angle)),
    }


def solve_rigid_mate(
    parent_frame: Frame,
    child_frame: Frame,
    *,
    offset: float = 0.0,
    mirror: bool = True,
) -> Frame:
    """Return the child's global frame for a rigid (fixed / plane_coincident) mate.

    ``parent_frame`` and ``child_frame`` are the port frames in global and
    child-local coordinates respectively. ``mirror=True`` makes the contact
    normals antiparallel (parts touch); ``mirror=False`` keeps them aligned.
    """
    target = parent_frame.moved(_scale(parent_frame.z, float(offset)))
    if mirror:
        target = target.with_flipped_normal()
    return target.compose(child_frame.inverse())


def contact_warnings(
    parent_frame: Frame,
    child_global: Frame,
    child_local: Frame,
    *,
    offset: float = 0.0,
    axial: bool = False,
    tol: float = 1e-6,
) -> list[str]:
    """Post-solve sanity check (plan §7 step 4); returns warning codes, never raises."""
    world = child_global.compose(child_local)
    expected = _add(parent_frame.origin, _scale(parent_frame.z, float(offset)))
    warnings: list[str] = []
    gap = _dot(parent_frame.z, _sub(world.origin, expected))
    if abs(gap) > tol:
        warnings.append(f"CONTACT_GAP:{gap:.6f}")
    alignment = _dot(parent_frame.z, world.z)
    if axial:
        if abs(abs(alignment) - 1.0) > tol:
            warnings.append("AXIS_NOT_COLLINEAR")
    elif abs(abs(alignment) - 1.0) > tol:
        warnings.append("PLANE_NOT_PARALLEL")
    return warnings


def frame_from_port(entry: dict[str, Any]) -> Frame:
    """Build a port frame from a bridge-provided geometry entry."""
    return Frame.from_z(entry.get("origin") or (0.0, 0.0, 0.0), entry.get("z") or (0.0, 0.0, 1.0), entry.get("x"))

IDENTITY = Frame((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
