# Directions by whole numbers

Part of the Gobbo STAMP Standard, datum `gobbo:v1`. This document defines no
identity and changes no answer of any line. It holds for every line.

It gives the G-Line, the H-Plane and the N-Line of a place, the North, East
and Down a drone uses there, and the turns between them and Gobbo Azimuth and
Gobbo Tilt. Every value is a whole number and every step is whole-number
maths, so every implementation gives the same answer, digit for digit.

The helpers `round_div`, `isqrt`, `sin_fx` and `cos_fx` and the constants
`PI_FX`, `HALF_PI_FX` and `E2` are those of the
[exact transform](GOBBO_DATUM_V2_EXACT_TRANSFORM.md) (sections 3.2, 4 and 6).
`a div b` is division rounded down. `F` is 10^30.

## 1. Units and the place

| Thing | Unit |
|---|---|
| A point, a displacement, a distance | whole picometres |
| A unit direction | three whole numbers in parts of `ONE` = 10^30 |
| An angle | whole picodegrees: `DEGREE` = 10^12 to the degree |

A point `(x, y, z)` is measured from the Earth's centre along the Earth's own
axes (ECEF). Each of its three numbers MUST be within -5 x 10^20 and
5 x 10^20, the half edge of the datum, or the point is refused.

A place is a point. Two ways to get one:

- **The centre of a Gobbo Voxel** (exact transform, section 8.3). The depth
  MUST be 0 to 60 and the path MUST fit the depth, or it is refused.
- **A stated position**: latitude, longitude and height above the WGS 84
  ellipsoid as float64 numbers, through the exact transform (section 7). A
  height that is not stated is height 0. What the size line refuses
  ([STAMP_LINE_4.md](STAMP_LINE_4.md), section 3) is refused here.

A displacement `(dx, dy, dz)` runs from one point to another. It MUST be no
longer than 2 x 10^21 picometres (`dx^2 + dy^2 + dz^2 <= (2 x 10^21)^2`), or
it is refused. No two points of the datum are that far apart. The same limit
holds for a displacement given as North, East and Down and for a distance.

Nothing is ever put in the place of an input that is refused.

## 2. The Gobbo frame

A frame is three unit directions at a place: North, East and Down.

In the Gobbo frame, Down is the **G-Line**: the straight line from the place
to the Earth's centre. The **H-Plane** is the plane through the place square
to the G-Line; North and East lie in it. North is the **N-Line**: the Earth's
axis laid onto the H-Plane. This is the frame the datum has always had; this
document gives it in whole numbers.

For a point with `x` and `y` not both 0:

    Up    = ( x,     y,     z        )
    North = ( -x z,  -y z,  x^2 + y^2 )
    East  = ( -y,    x,     0        )
    Down  = -Up

Each is then brought to length `ONE` by section 4.

On the Earth's axis (`x` = 0 and `y` = 0) North has no direction of its own,
and the datum's standing rule holds, with `s` the sign of `z`:

    North = (0, s x ONE, 0)    East = (ONE, 0, 0)    Down = (0, 0, -s x ONE)

At the Earth's centre itself the standing rule is
North = `(0, 0, ONE)`, East = `(0, ONE, 0)`, Down = `(0, 0, -ONE)`.

The axis rule holds only for points exactly on the axis. One picometre off
it, the formulas above hold.

## 3. The drone frame

In the drone frame, Down is straight down through the WGS 84 ellipsoid: the
line that meets the ellipsoid square. North is true north. This is the North,
East, Down that a drone, a phone and a survey use.

East is the same as in the Gobbo frame. North and Down are tipped from the
Gobbo frame by a small turn in the plane of the meridian: none on the
equator and at the poles, at most 0.1924 degrees near latitude 45.

Let

    G  = F - E2                      (1 - e^2 at the scale of 10^30)
    A2 = (6378137 x 10^12)^2         (the semi-major axis in picometres, squared)
    p2 = x^2 + y^2
    z2 = z^2

    T(K) = p2 F^2 (G + K)^2  +  G z2 F (F + K)^2  -  A2 (F + K)^2 (G + K)^2

**K is the largest whole number greater than -G for which T(K) >= 0.**
If T(1 - G) < 0 there is no such K and the drone frame is refused. That
happens only on the plane of the equator within 42.7 km of the Earth's
centre (`z` = 0 and `p2 x F^2 < A2 x (E2 + 1)^2`), where straight down has no
one answer.

`T` is positive below K and negative above it, so K is one fixed whole
number, and any search that finds it conforms. One that is fast:

    K = max( isqrt((p2 F + G z2) F div A2) - F,
             isqrt(G z2 F div A2) - G,
             1 - G )
    if T(K) < 0: refused
    repeat:
        u = F + K;  v = G + K
        step = T(K) u v  div  ( 2 ( p2 F^2 v^3 + G z2 F u^3 ) )
        if step <= 0: stop
        K = K + step
    d = 1
    while T(K + d) >= 0:   K = K + d;  d = 2 d
    while d > 1:           d = d div 2;  if T(K + d) >= 0: K = K + d

With `wh = G + K` and `wv = F + K`, for a point with `x` and `y` not both 0:

    Up    = ( x wh,      y wh,      z wv            )
    North = ( -x z wv,   -y z wv,   (x^2 + y^2) wh  )
    East  = ( -y,        x,         0               )
    Down  = -Up

Each is then brought to length `ONE` by section 4. On the Earth's axis the
axis rule of section 2 holds. At the Earth's centre the drone frame is
refused.

The Gobbo frame is these same formulas with `wh` = `wv` = 1.

## 4. A unit direction

A direction `(c1, c2, c3)` that is not all zero is brought to length `ONE`
one number at a time, cut toward zero:

    m  = c1^2 + c2^2 + c3^2
    ui = sign(ci) x isqrt( ci^2 x ONE^2 div m )

## 5. North, East, Down of a displacement

With the frame of the place, each a unit direction `(N1, N2, N3)`,
`(E1, E2, E3)`, `(D1, D2, D3)`:

    to North, East, Down from (dx, dy, dz):
        north = round_div( N1 dx + N2 dy + N3 dz, ONE )
        east  = round_div( E1 dx + E2 dy + E3 dz, ONE )
        down  = round_div( D1 dx + D2 dy + D3 dz, ONE )

    from (north, east, down):
        dx = round_div( north N1 + east E1 + down D1, ONE )
        dy = round_div( north N2 + east E2 + down D2, ONE )
        dz = round_div( north N3 + east E3 + down D3, ONE )

Going there and back gives each number again to within one picometre.

## 6. Angles

### 6.1 The arc tangent

For a whole number `t` from 0 to `F`, `atan_fx(t)` is the angle whose tangent
is `t / F`, in radians at the scale of 10^30:

    three times:  t = round_div( t F, F + isqrt(F^2 + t^2) )
    t2 = round_div(t t, F)
    power = t;  total = t;  k = 1
    repeat:
        power = round_div(power t2, F)
        if power = 0: stop
        term = round_div(power, 2k + 1)
        if k is odd: total = total - term, otherwise total = total + term
        k = k + 1
    atan_fx = 8 x total

### 6.2 The angle of a direction

`angle(y, x)`, for whole numbers not both 0, is the angle of the direction
`(x, y)` measured from the x axis toward the y axis:

    a = |y|;  b = |x|
    if a <= b:  r = atan_fx( round_div(a F, b) )
    otherwise:  r = HALF_PI_FX - atan_fx( round_div(b F, a) )
    if x < 0:   r = PI_FX - r
    if y < 0:   r = -r

`angle_root(y2, x)`, for `y2 >= 0` and not both 0, is the angle of the
direction `(x, sqrt(y2))`:

    x2 = x^2
    if y2 <= x2:  r = atan_fx( isqrt(y2 F^2 div x2) )
    otherwise:    r = HALF_PI_FX - atan_fx( isqrt(x2 F^2 div y2) )
    if x < 0:     r = PI_FX - r

### 6.3 Picodegrees

    picodegrees(r) = round_div( r x 180 x DEGREE, PI_FX )
    sine and cosine of an angle of g picodegrees:
        r = round_div( g x PI_FX, 180 x DEGREE );  sin_fx(r), cos_fx(r)

An angle of exactly 360 degrees is read as 0 before the sine and cosine are
taken.

## 7. Gobbo Azimuth, Gobbo Tilt and distance

These are the datum's own two angles of a displacement along the Earth's
axes. They need no place.

    h2 = dx^2 + dy^2
    distance = isqrt( h2 + dz^2 )
    azimuth  = picodegrees( angle(dy, -dx) ), plus 360 degrees when below 0
    tilt     = picodegrees( angle_root(h2, -dz) )

Azimuth is 0 up to (not reaching) 360 degrees. Tilt is 0 to 180 degrees. A
displacement of no length gives 0, 0, 0. A displacement along the Earth's
axis (`h2` = 0) has Azimuth 0.

The way back, from an Azimuth of 0 to 360 degrees, a Tilt of 0 to 180
degrees and a distance of 0 to 2 x 10^21 (anything else is refused), with
`sa`, `ca` the sine and cosine of the Azimuth and `st`, `ct` of the Tilt:

    dx = round_div( -distance st ca, F^2 )
    dy = round_div(  distance st sa, F^2 )
    dz = round_div( -distance ct,    F   )

## 8. Heading and pitch

For a displacement given as North, East and Down:

    h2 = north^2 + east^2
    distance = isqrt( h2 + down^2 )
    heading  = picodegrees( angle(east, north) ), plus 360 degrees when below 0
    pitch    = 90 degrees - picodegrees( angle_root(h2, -down) )

Heading is 0 up to (not reaching) 360 degrees, from North toward East. Pitch
is -90 to 90 degrees, up from level. A displacement of no length gives
0, 0, 0. One straight up or straight down (`h2` = 0) has heading 0.

In the drone frame these are the true heading and the pitch. In the Gobbo
frame they are the local azimuth from the N-Line and the local tilt from the
H-Plane.

The way back, from a heading of 0 to 360 degrees, a pitch of -90 to 90
degrees and a distance of 0 to 2 x 10^21 (anything else is refused), with
`sh`, `ch` the sine and cosine of the heading and `sp`, `cp` of the pitch:

    north = round_div(  distance cp ch, F^2 )
    east  = round_div(  distance cp sh, F^2 )
    down  = round_div( -distance sp,    F   )

## 9. Heading and pitch to Gobbo Azimuth and Gobbo Tilt, and back

Both take a place and a frame: the drone frame for a heading from true north,
the Gobbo frame for a heading from the N-Line.

- **Heading and pitch to Gobbo Azimuth and Gobbo Tilt**: section 8 back with
  the distance `ONE`, section 5 from North, East, Down, then section 7.
- **Gobbo Azimuth and Gobbo Tilt to heading and pitch**: section 7 back with
  the distance `ONE`, section 5 to North, East, Down, then section 8.

The distance `ONE` is used only inside this step, so the limit of section 1
on a length is not applied to it.

## 10. What an implementation gives

| Function | Input | Answer |
|---|---|---|
| point of a Gobbo Voxel | path, depth | point |
| point of a position | latitude, longitude, height or none | point |
| K | point | K (section 3) |
| frame | point, frame name | North, East, Down |
| to North, East, Down | point, frame name, displacement | north, east, down |
| from North, East, Down | point, frame name, north, east, down | displacement |
| Gobbo Azimuth and Tilt | displacement | azimuth, tilt, distance |
| from Gobbo Azimuth and Tilt | azimuth, tilt, distance | displacement |
| heading and pitch | north, east, down | heading, pitch, distance |
| from heading and pitch | heading, pitch, distance | north, east, down |
| heading to Gobbo | point, frame name, heading, pitch | azimuth, tilt |
| Gobbo to heading | point, frame name, azimuth, tilt | heading, pitch |

The frame name is the text `gobbo` or `drone`. Any other name is refused.

## 11. What this document does not do

- It does not say where magnetic north is. That needs a model of the Earth's
  field and a date, which sit above the datum.
- It does not read a compass, correct a reading or guess a reference. A
  heading goes in with the frame its producer states.
- It does not change the float64 functions an implementation already has for
  the same frame. Those stay as they are. The whole-number answers here are
  the ones every implementation shares.

## 12. Conformance

[`../conformance/direction-vectors.json`](../conformance/direction-vectors.json)
holds 3,740 cases: points of Gobbo Voxels and of positions, K, frames of both
kinds, North, East, Down both ways, Gobbo Azimuth and Tilt both ways, heading
and pitch both ways, heading to Gobbo and back, on the axis, at the Earth's
centre, beside the place where the drone frame is refused, at the corners of
the datum, and every input that must be refused. An implementation MUST give
every answer exactly and MUST refuse every case marked `refused`.
