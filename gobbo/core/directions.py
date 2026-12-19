# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""Directions by whole numbers (``spec/DIRECTIONS.md``).

The G-Line, the H-Plane and the N-Line of a place, the North, East, Down a
drone uses there, and the turns between them and Gobbo Azimuth and Gobbo
Tilt. Every value is a whole number and every step is whole-number maths, so
every build gives the same answer.

A place is a point in whole picometres from the Earth's centre (ECEF): the
centre of a Gobbo Voxel (:func:`point_of_voxel`) or a stated position
(:func:`point_of_position`).

Two frames stand at a place, each as North, East and Down:

``"gobbo"``
    Down is the G-Line, the straight line to the Earth's centre. North is
    the N-Line, the Earth's axis laid onto the H-Plane. East completes it.
``"drone"``
    Down is straight down through the WGS 84 ellipsoid, which is what a
    drone, a phone and a survey call down. North is true north.

East is the same in both. North and Down differ by a small turn: none at the
equator and the poles, 0.19 degrees at most.

Units: lengths are whole picometres; a unit direction is three whole numbers
in parts of 10^30 (:data:`ONE`, the scale the datum's sine and cosine use);
an angle is whole picodegrees (:data:`DEGREE`, 10^12 to the degree).
"""

from __future__ import annotations

from typing import NamedTuple, Optional, Tuple

from gobbo.core.gobbo_exact import (
    FX,
    HALF_PI_FX,
    PI_FX,
    WGS84_E2_FX,
    cos_fx,
    isqrt,
    round_div,
    sin_fx,
)

#: The length of a unit direction: its three numbers are parts of this.
ONE = FX
#: One degree in picodegrees.
DEGREE = 10 ** 12
#: Largest size of a point's coordinate: half the root Gobbo Voxel, in picometres.
MAX_POINT_PM = 5 * 10 ** 20
#: Longest displacement and largest distance, in picometres (the datum's own diagonal is shorter).
MAX_LENGTH_PM = 2 * 10 ** 21

GOBBO = "gobbo"
DRONE = "drone"

_HALF_TURN = 180 * DEGREE
_FULL_TURN = 360 * DEGREE
_QUARTER_TURN = 90 * DEGREE
#: The WGS 84 semi-major axis in picometres, squared.
_A2 = (6378137 * 10 ** 12) ** 2
#: 1 - e^2 at the scale of 10^30.
_G = FX - WGS84_E2_FX

Vector = Tuple[int, int, int]


class DirectionError(ValueError):
    """The input is refused. Nothing is put in its place."""


class Frame(NamedTuple):
    """North, East and Down at a place, each a unit direction in parts of 10^30."""

    north: Vector
    east: Vector
    down: Vector


def _whole(name: str, value, limit: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DirectionError(f"{name} must be a whole number")
    if value < -limit or value > limit:
        raise DirectionError(f"{name} is out of range")
    return value


def _point(x, y, z) -> Vector:
    return (_whole("x", x, MAX_POINT_PM), _whole("y", y, MAX_POINT_PM), _whole("z", z, MAX_POINT_PM))


def _lengths(names: str, a, b, c) -> Vector:
    """Three parts of a displacement; refused when it is longer than :data:`MAX_LENGTH_PM`."""
    n = names.split()
    v = (_whole(n[0], a, MAX_LENGTH_PM), _whole(n[1], b, MAX_LENGTH_PM), _whole(n[2], c, MAX_LENGTH_PM))
    if v[0] * v[0] + v[1] * v[1] + v[2] * v[2] > MAX_LENGTH_PM * MAX_LENGTH_PM:
        raise DirectionError("the displacement is too long")
    return v


def _kind(kind) -> str:
    if kind != GOBBO and kind != DRONE:
        raise DirectionError('the frame is "gobbo" or "drone"')
    return kind


def _sign(v: int) -> int:
    return (v > 0) - (v < 0)


def _unit(v: Vector) -> Vector:
    """The direction of ``v`` at length :data:`ONE`, each part cut toward zero (section 4)."""
    m = v[0] * v[0] + v[1] * v[1] + v[2] * v[2]
    scale = ONE * ONE
    return tuple(_sign(c) * isqrt(c * c * scale // m) for c in v)  # type: ignore[return-value]


def ellipsoid_k(x: int, y: int, z: int) -> int:
    """The whole number K of section 3, which fixes straight down through the ellipsoid at the point.

    With ``F = 10^30`` and ``G = (1 - e^2) * 10^30``, K is the largest whole
    number above ``-G`` for which ``T(K) >= 0``, where::

        T(K) = (x^2 + y^2) * F^2 * (G + K)^2 + G * z^2 * F * (F + K)^2 - a^2 * (F + K)^2 * (G + K)^2

    Straight up at the point is then ``(x * (G + K), y * (G + K), z * (F + K))``.
    Refused where no such K exists: on the plane of the equator within about
    42.7 km of the Earth's centre, where straight down has no one answer.
    """
    x, y, z = _point(x, y, z)
    p2 = x * x + y * y
    z2 = z * z

    def test(k: int) -> int:
        u = FX + k
        v = _G + k
        return p2 * FX * FX * v * v + _G * z2 * FX * u * u - _A2 * u * u * v * v

    k = max(
        isqrt((p2 * FX + _G * z2) * FX // _A2) - FX,
        isqrt(_G * z2 * FX // _A2) - _G,
        1 - _G,
    )
    t = test(k)
    if t < 0:
        raise DirectionError("straight down has no one answer this close to the Earth's centre")
    while True:
        u = FX + k
        v = _G + k
        step = t * u * v // (2 * (p2 * FX * FX * v * v * v + _G * z2 * FX * u * u * u))
        if step <= 0:
            break
        k += step
        t = test(k)
    d = 1
    while test(k + d) >= 0:
        k += d
        d *= 2
    while d > 1:
        d //= 2
        if test(k + d) >= 0:
            k += d
    return k


def _frame(x: int, y: int, z: int, kind: str) -> Frame:
    if x == 0 and y == 0:
        if z == 0:
            if kind == DRONE:
                raise DirectionError("straight down has no one answer this close to the Earth's centre")
            return Frame((0, 0, ONE), (0, ONE, 0), (0, 0, -ONE))
        s = _sign(z)
        return Frame((0, s * ONE, 0), (ONE, 0, 0), (0, 0, -s * ONE))
    if kind == GOBBO:
        wh = wv = 1
    else:
        k = ellipsoid_k(x, y, z)
        wh = _G + k
        wv = FX + k
    p2 = x * x + y * y
    north = _unit((-x * z * wv, -y * z * wv, p2 * wh))
    east = _unit((-y, x, 0))
    down = _unit((-x * wh, -y * wh, -z * wv))
    return Frame(north, east, down)


def frame(x: int, y: int, z: int, kind: str) -> Frame:
    """North, East and Down at the point, as unit directions in parts of 10^30 (sections 2 to 4).

    ``kind`` is ``"gobbo"`` (Down is the G-Line, North is the N-Line; North
    and East span the H-Plane) or ``"drone"`` (Down is straight down through
    the ellipsoid, North is true north).
    """
    x, y, z = _point(x, y, z)
    return _frame(x, y, z, _kind(kind))


def _to_ned(f: Frame, dx: int, dy: int, dz: int) -> Vector:
    return tuple(round_div(a[0] * dx + a[1] * dy + a[2] * dz, ONE) for a in f)  # type: ignore[return-value]


def _from_ned(f: Frame, n: int, e: int, d: int) -> Vector:
    return tuple(round_div(n * f.north[i] + e * f.east[i] + d * f.down[i], ONE) for i in range(3))  # type: ignore[return-value]


def to_ned(x: int, y: int, z: int, dx: int, dy: int, dz: int, kind: str) -> Vector:
    """A displacement from the point, given along the Earth's axes, as North, East and Down (section 5)."""
    dx, dy, dz = _lengths("dx dy dz", dx, dy, dz)
    return _to_ned(frame(x, y, z, kind), dx, dy, dz)


def from_ned(x: int, y: int, z: int, north: int, east: int, down: int, kind: str) -> Vector:
    """A displacement given as North, East and Down at the point, along the Earth's axes (section 5)."""
    n, e, d = _lengths("north east down", north, east, down)
    return _from_ned(frame(x, y, z, kind), n, e, d)


# --- angles ---------------------------------------------------------------------------------------


def _atan_fx(t: int) -> int:
    """The angle whose tangent is ``t / 10^30``, for 0 <= t <= 10^30, in radians at 10^30 (section 6.1)."""
    for _ in range(3):
        t = round_div(t * FX, FX + isqrt(FX * FX + t * t))
    t2 = round_div(t * t, FX)
    power = t
    total = t
    k = 1
    while True:
        power = round_div(power * t2, FX)
        if power == 0:
            break
        term = round_div(power, 2 * k + 1)
        total = total - term if k % 2 else total + term
        k += 1
    return 8 * total


def _angle_fx(y: int, x: int) -> int:
    """The angle of the direction (x, y) from the x axis toward the y axis, -pi to pi (section 6.2)."""
    a = abs(y)
    b = abs(x)
    if a <= b:
        angle = _atan_fx(round_div(a * FX, b))
    else:
        angle = HALF_PI_FX - _atan_fx(round_div(b * FX, a))
    if x < 0:
        angle = PI_FX - angle
    return -angle if y < 0 else angle


def _angle_root_fx(y2: int, x: int) -> int:
    """The angle of the direction (x, sqrt(y2)) from the x axis, 0 to pi (section 6.2)."""
    x2 = x * x
    if y2 <= x2:
        angle = _atan_fx(isqrt(y2 * FX * FX // x2))
    else:
        angle = HALF_PI_FX - _atan_fx(isqrt(x2 * FX * FX // y2))
    return PI_FX - angle if x < 0 else angle


def _picodegrees(angle_fx: int) -> int:
    return round_div(angle_fx * _HALF_TURN, PI_FX)


def _sin_cos(picodegrees: int) -> Tuple[int, int]:
    rad = round_div(picodegrees * PI_FX, _HALF_TURN)
    return sin_fx(rad), cos_fx(rad)


def _angle(name: str, value, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DirectionError(f"{name} must be a whole number of picodegrees")
    if value < low or value > high:
        raise DirectionError(f"{name} is out of range")
    return value


def _distance(name: str, value) -> int:
    d = _whole(name, value, MAX_LENGTH_PM)
    if d < 0:
        raise DirectionError(f"{name} must not be below zero")
    return d


def _azimuth_tilt(dx: int, dy: int, dz: int) -> Vector:
    h2 = dx * dx + dy * dy
    d2 = h2 + dz * dz
    if d2 == 0:
        return (0, 0, 0)
    azimuth = 0
    if h2 != 0:
        azimuth = _picodegrees(_angle_fx(dy, -dx)) % _FULL_TURN
    tilt = _picodegrees(_angle_root_fx(h2, -dz))
    return (azimuth, tilt, isqrt(d2))


def _from_azimuth_tilt(azimuth: int, tilt: int, distance: int) -> Vector:
    sa, ca = _sin_cos(azimuth % _FULL_TURN)
    st, ct = _sin_cos(tilt)
    return (
        round_div(-distance * st * ca, FX * FX),
        round_div(distance * st * sa, FX * FX),
        round_div(-distance * ct, FX),
    )


def _heading_pitch(n: int, e: int, d: int) -> Vector:
    h2 = n * n + e * e
    d2 = h2 + d * d
    if d2 == 0:
        return (0, 0, 0)
    heading = 0
    if h2 != 0:
        heading = _picodegrees(_angle_fx(e, n)) % _FULL_TURN
    pitch = _QUARTER_TURN - _picodegrees(_angle_root_fx(h2, -d))
    return (heading, pitch, isqrt(d2))


def _from_heading_pitch(heading: int, pitch: int, distance: int) -> Vector:
    sh, ch = _sin_cos(heading % _FULL_TURN)
    sp, cp = _sin_cos(pitch)
    return (
        round_div(distance * cp * ch, FX * FX),
        round_div(distance * cp * sh, FX * FX),
        round_div(-distance * sp, FX),
    )


def azimuth_tilt(dx: int, dy: int, dz: int) -> Vector:
    """Gobbo Azimuth, Gobbo Tilt and distance of a displacement along the Earth's axes (section 7).

    Azimuth is 0 up to 360 degrees and Tilt 0 to 180 degrees, both in
    picodegrees; the distance is whole picometres, cut down. A displacement
    of no length gives (0, 0, 0); one along the axis has Azimuth 0.
    """
    return _azimuth_tilt(*_lengths("dx dy dz", dx, dy, dz))


def from_azimuth_tilt(azimuth: int, tilt: int, distance: int) -> Vector:
    """The displacement along the Earth's axes that has this Gobbo Azimuth, Gobbo Tilt and distance (section 7)."""
    azimuth = _angle("azimuth", azimuth, 0, _FULL_TURN)
    tilt = _angle("tilt", tilt, 0, _HALF_TURN)
    return _from_azimuth_tilt(azimuth, tilt, _distance("distance", distance))


def heading_pitch(north: int, east: int, down: int) -> Vector:
    """Heading, pitch and distance of a displacement given as North, East and Down (section 8).

    Heading is 0 up to 360 degrees from North toward East; pitch is -90 to 90
    degrees, up from level; both in picodegrees. A displacement of no length
    gives (0, 0, 0); one straight up or down has heading 0. In the drone
    frame these are the true heading and the pitch; in the Gobbo frame they
    are the local azimuth from the N-Line and the local tilt from the H-Plane.
    """
    return _heading_pitch(*_lengths("north east down", north, east, down))


def from_heading_pitch(heading: int, pitch: int, distance: int) -> Vector:
    """The North, East and Down of a displacement with this heading, pitch and distance (section 8)."""
    heading = _angle("heading", heading, 0, _FULL_TURN)
    pitch = _angle("pitch", pitch, -_QUARTER_TURN, _QUARTER_TURN)
    return _from_heading_pitch(heading, pitch, _distance("distance", distance))


def heading_to_gobbo(x: int, y: int, z: int, heading: int, pitch: int, kind: str) -> Tuple[int, int]:
    """A heading and pitch at the point, as Gobbo Azimuth and Gobbo Tilt (section 9).

    With ``kind`` ``"drone"`` the heading is from true north; with
    ``"gobbo"`` it is from the N-Line.
    """
    f = frame(x, y, z, kind)
    heading = _angle("heading", heading, 0, _FULL_TURN)
    pitch = _angle("pitch", pitch, -_QUARTER_TURN, _QUARTER_TURN)
    azimuth, tilt, _ = _azimuth_tilt(*_from_ned(f, *_from_heading_pitch(heading, pitch, ONE)))
    return azimuth, tilt


def gobbo_to_heading(x: int, y: int, z: int, azimuth: int, tilt: int, kind: str) -> Tuple[int, int]:
    """A Gobbo Azimuth and Gobbo Tilt, as the heading and pitch at the point (section 9).

    With ``kind`` ``"drone"`` the heading is from true north; with
    ``"gobbo"`` it is from the N-Line.
    """
    f = frame(x, y, z, kind)
    azimuth = _angle("azimuth", azimuth, 0, _FULL_TURN)
    tilt = _angle("tilt", tilt, 0, _HALF_TURN)
    heading, pitch, _ = _heading_pitch(*_to_ned(f, *_from_azimuth_tilt(azimuth, tilt, ONE)))
    return heading, pitch


# --- places ---------------------------------------------------------------------------------------


def point_of_voxel(path_int: int, depth: int) -> Vector:
    """The centre of a Gobbo Voxel in whole picometres from the Earth's centre."""
    from gobbo.core.gobbo import gobbo_center_ecef_pm

    if isinstance(depth, bool) or not isinstance(depth, int) or depth < 0 or depth > 60:
        raise DirectionError("depth must be a whole number from 0 to 60")
    if isinstance(path_int, bool) or not isinstance(path_int, int) or path_int < 0 or path_int >> (3 * depth):
        raise DirectionError("pathInt does not fit the depth")
    return tuple(int(v) for v in gobbo_center_ecef_pm(path_int, depth))  # type: ignore[return-value]


def point_of_position(lat: float, lon: float, alt: Optional[float] = None) -> Vector:
    """A stated latitude, longitude and height in whole picometres from the Earth's centre.

    The height is metres above the WGS 84 ellipsoid; left out, the point is
    on the ellipsoid. Out of range values are refused, as the size line
    refuses them.
    """
    from gobbo.core import line4
    from gobbo.core.gobbo_exact import GOBBO_OFFSET_PM

    try:
        g = line4.grid_pm(lat, lon, alt)
    except ValueError as exc:
        raise DirectionError(str(exc)) from exc
    return tuple(int(v) - GOBBO_OFFSET_PM for v in g)  # type: ignore[return-value]
