# iPhone and Android: latitude, longitude, height and compass in Gobbo records

A phone states where it is, how sure it is, how high it is, what time it is
and which way it points. This page says what each phone gives and where each
value goes in a record of the Gobbo 9D Voxel Datum with STAMP Technology.

There is one rule: **pass what the phone states, unchanged, and never fill in
what it did not state.**

## 1. What the phone gives

| Value | iPhone (Core Location) | Android |
|---|---|---|
| Latitude, longitude | `CLLocation.coordinate.latitude`, `.longitude`: decimal degrees, 64-bit number | `Location.getLatitude()`, `getLongitude()`: decimal degrees, 64-bit number |
| Position error | `horizontalAccuracy`: metres, 64-bit number. The radius of uncertainty around the position. A negative value means the latitude and longitude are not valid. | `getAccuracy()`: metres, 32-bit number. The radius at the 68th percentile. Only when `hasAccuracy()` is true. |
| Height above the WGS 84 ellipsoid | `ellipsoidalAltitude`: metres (iOS 15 and later). Valid only when `verticalAccuracy` is greater than 0; otherwise it holds 0.0 and must not be used. | `getAltitude()`: metres. Only when `hasAltitude()` is true. |
| Height above mean sea level | `altitude`: metres | `getMslAltitudeMeters()`: metres, only when `hasMslAltitude()` is true |
| Time | `timestamp`: a `Date` | `getTime()`: whole milliseconds since 1970-01-01 UTC |
| Compass heading | `CLHeading.trueHeading` (from true north) and `magneticHeading` (from magnetic north): degrees, 0 is north, 90 is east. `headingAccuracy`: degrees. A negative value means the heading is not valid. `trueHeading` needs location updates switched on. | `DeviceOrientation.headingDegrees` and `headingErrorDegrees` (0 to 180) from the Fused Orientation Provider (`play-services-location` 21.2.0 or later). Measured from true north when the phone knows the local magnetic declination, otherwise from magnetic north. |
| Direction of travel | `course`: degrees from true north | `getBearing()`: degrees, the direction of travel, not the way the phone points |

The sources are listed at the end of this page.

## 2. Where each value goes

| Record | iPhone | Android | Rule |
|---|---|---|---|
| `lat`, `lon` | `coordinate.latitude`, `coordinate.longitude` | `latitude`, `longitude` | Pass the 64-bit number itself. Do not round it and do not turn it into text and back. |
| `positionError` | `horizontalAccuracy` | `accuracy.toDouble()` when `hasAccuracy()`, otherwise leave it out | The error the phone states sizes the Gobbo Voxel. Left out means "not stated": the position is read as exact. Zero or a negative number is refused. |
| `alt` | `ellipsoidalAltitude` when `verticalAccuracy > 0`, otherwise leave it out | `altitude` when `hasAltitude()`, otherwise leave it out | Height in the datum is height above the WGS 84 ellipsoid. Left out means "not stated": the record is the point on the ellipsoid and carries no height. |
| `time` | `timestamp` as whole milliseconds | `time` | A Unix count is given with its unit, here `ms`. The time is always UTC. |
| the fact (`metric`, `point`, `pointError`) | for a compass: `trueHeading` and `headingAccuracy` | for a compass: `headingDegrees` and `headingErrorDegrees` | A heading is a fact measured at that place and time. It is not part of the position. |

The names of the assignment and the metric are yours. Put the unit in the
metric name, for example `true_heading_deg`. The datum does not keep a word
list.

### Do not use these as the height

`CLLocation.altitude` and `Location.getMslAltitudeMeters()` are heights above
mean sea level. They are not heights above the ellipsoid, and the two can
differ by tens of metres. Never pass them as `alt`. If your app needs the sea
level height, record it as a fact of its own, with a metric name of yours.

### 32-bit numbers on Android

Android gives the accuracy, and the heading, as 32-bit numbers. Widen them
with `toDouble()`. That keeps the exact value the phone stated. Do not print
them and read them back.

## 3. The number format reaches every level

Both phones give latitude and longitude as decimal degrees in a 64-bit
number. That format holds far more than any phone can measure:

| Size of the coordinate | Smallest step the format can hold | Level it reaches | Edge of that Gobbo Voxel |
|---|---|---|---|
| 128° to 180° | 3.2 nm | 58 | 3.47 nm |
| 64° to 128° | 1.6 nm | 59 | 1.73 nm |
| under 64° | 0.8 nm or finer | 60 | 0.87 nm |

So the format is never the limit. The SDK takes the 64-bit number exactly as
the phone gives it. The full table of levels and written digits is in
[`spec/LEVELS.md`](../spec/LEVELS.md).

## 4. The level comes from the error the phone states

The Gobbo Voxel of a record is the stated position, at the size the stated
error calls for. The same error gives the same level everywhere on Earth.

| Error the phone states | Level | Edge of the Gobbo Voxel |
|---|---|---|
| 1 m | 28 | 3.73 m |
| 3 m | 27 | 7.45 m |
| 5 m | 26 | 14.9 m |
| 10 m | 25 | 29.8 m |
| 30 m | 23 | 119 m |
| 65 m | 22 | 238 m |
| 1,000 m | 18 | 3.81 km |
| not stated | 60 | 0.87 nm |

The datum does not change the error. iPhone and Android do not state it the
same way (Android states the 68th percentile; Apple states a radius of
uncertainty). The record keeps the number each phone gave.

## 5. The compass

- **True heading** is measured from true north, the direction of the North
  Pole. The north of the datum (the N-Line) is also the direction of the
  North Pole, never magnetic north. Use the true heading when the phone has
  one.
- **Magnetic heading** is measured from magnetic north. It is a different
  fact. If you record it, give it its own metric name, for example
  `magnetic_heading_deg`.
- **Direction of travel** (`course` on iPhone, `getBearing()` on Android) is
  where the phone is moving, not where it points. It is a third fact with
  its own metric name.
- On Android the Fused Orientation Provider says the heading is from true
  north only when it knows the local magnetic declination. On older code
  that reads the rotation vector sensor, the angle is from magnetic north,
  and true heading is that angle plus the declination from
  `GeomagneticField`.
- When the phone says a heading is not valid, make no record.

## 6. iPhone (Swift)

```swift
import CoreLocation
import Gobbo

/// One compass reading at the phone's position, as a Gobbo record.
/// Returns nil when the phone says the position or the heading is not valid.
func headingRecord(location: CLLocation, heading: CLHeading, device: String) throws -> Record4? {
    guard location.horizontalAccuracy >= 0, heading.headingAccuracy >= 0, heading.trueHeading >= 0 else {
        return nil
    }
    // Height above the WGS 84 ellipsoid, and only when the phone says it is valid.
    let height: Double? = location.verticalAccuracy > 0 ? location.ellipsoidalAltitude : nil
    let factMs = Int64((heading.timestamp.timeIntervalSince1970 * 1000).rounded())
    let nowMs = Int64((Date().timeIntervalSince1970 * 1000).rounded())
    return try Line4.makeRecord(RecordInput4(
        time: try Line4.timeCellFromUnix(GobboInt(factMs), unit: "ms").text,
        assignment: device,
        metric: "true_heading_deg",
        point: try Gobbo.jsNumberString(heading.trueHeading),
        source: "ios.corelocation",
        createdAtMs: nowMs,
        factKind: "raw_measurement",
        lat: location.coordinate.latitude,
        lon: location.coordinate.longitude,
        alt: height,
        positionError: location.horizontalAccuracy,
        pointError: heading.headingAccuracy))
}
```

## 7. Android (Kotlin)

```kotlin
import android.location.Location
import com.gobbodatumlabs.gobbo.Gobbo
import com.gobbodatumlabs.gobbo.Line4
import com.gobbodatumlabs.gobbo.Record4
import com.gobbodatumlabs.gobbo.RecordInput4
import com.google.android.gms.location.DeviceOrientation
import java.math.BigInteger

/** One compass reading at the phone's position, as a Gobbo record. */
fun headingRecord(location: Location, orientation: DeviceOrientation, device: String): Record4 =
    Line4.makeRecord(RecordInput4(
        time = Line4.timeCellFromUnix(BigInteger.valueOf(location.time), "ms").text,
        assignment = device,
        metric = "heading_deg",
        point = Gobbo.jsNumberString(orientation.headingDegrees.toDouble()),
        source = "android.fused",
        createdAtMs = System.currentTimeMillis(),
        factKind = "raw_measurement",
        lat = location.latitude,
        lon = location.longitude,
        // Height above the WGS 84 ellipsoid, and only when the phone has one.
        alt = if (location.hasAltitude()) location.altitude else null,
        positionError = if (location.hasAccuracy()) location.accuracy.toDouble() else null,
        pointError = orientation.headingErrorDegrees.toDouble(),
    ))
```

The record has `stampId` (the record ID), `factId` (the same for every
producer of the same fact) and `address` (the written Gobbo Voxel).

## 8. Check your build

Every SDK gives the same record for the same values. Make this record on
your phone build and compare:

| Input | Value |
|---|---|
| latitude, longitude | 13.4443, 144.7937 |
| height above the ellipsoid | 85 m |
| position error | 5 m |
| time | 1797675617123 ms (2026-12-19T10:20:17.123 UTC) |
| assignment | `phone:demo-1` |
| metric, point, point error | `true_heading_deg`, 271.5, 3 |
| source, fact kind | `phone-guide`, `raw_measurement` |
| created | 1797675617623 ms |

| Answer | Value |
|---|---|
| address | `gv1:26:134924688922145116500449:50` |
| record ID | `44a1cebbc18b0f8a416fdfdd04b65ae9b05286a3473700cd91b666b537c7b0ad` |
| fact ID | `d089e1da89f23277c790afe5293d8edbf3e2c40665671f83967260a50bd85bf6` |

With the height left out the address is
`gv1:26:134924688922145116502118:87`. With the error left out the level is
60 and the address is
`gv1:60:684149451591057564874781497421753188775863075318050044:29`.

The Swift and Kotlin test suites in this repository make these same records
(`swift/Tests/GobboTests/PhoneGuideTests.swift`,
`kotlin/src/test/kotlin/PhoneGuideTest.kt`).

## Sources

Read on 19 December 2026.

- Apple, Core Location: [CLLocation](https://developer.apple.com/documentation/corelocation/cllocation),
  [altitude](https://developer.apple.com/documentation/corelocation/cllocation/altitude),
  [ellipsoidalAltitude](https://developer.apple.com/documentation/corelocation/cllocation/ellipsoidalaltitude),
  [horizontalAccuracy](https://developer.apple.com/documentation/corelocation/cllocation/horizontalaccuracy),
  [CLHeading](https://developer.apple.com/documentation/corelocation/clheading),
  [trueHeading](https://developer.apple.com/documentation/corelocation/clheading/trueheading),
  [headingAccuracy](https://developer.apple.com/documentation/corelocation/clheading/headingaccuracy).
- Android: [Location](https://developer.android.com/reference/android/location/Location).
- Google Play services: [DeviceOrientation](https://developers.google.com/android/reference/com/google/android/gms/location/DeviceOrientation),
  [the Fused Orientation Provider](https://android-developers.googleblog.com/2024/03/introducing-fused-orientation-provider-api.html).
