-- SPDX-License-Identifier: Apache-2.0
-- Copyright Gobbo Datum Labs.
--
-- Gobbo 9D Voxel Datum and Gobbo STAMP for Oracle Database.
--
-- Inventor: Adam Gobbo. Owner: Gobbo Datum Labs. Use of the names is governed
-- by EULA.md and TRADEMARKS.md at the root of the Gobbo SDK.
--
-- One script: a Java class that runs inside the database (Oracle JVM), five
-- SQL types and the PL/SQL package GOBBO that SQL calls. Run it once in the
-- schema that should own the functions, with SQL*Plus or SQLcl:
--
--     sqlplus user/password@//host:1521/service @gobbo.sql
--
-- The schema needs CREATE PROCEDURE and CREATE TYPE, and the database needs
-- Oracle JVM (it is part of Oracle Database Free and of the standard
-- installs; on Amazon RDS it is the JVM option). The Java source is written
-- for Java 8, the oldest Oracle JVM still supported.
--
-- Everything that decides a Gobbo Voxel address is exact integer arithmetic
-- (java.math.BigInteger), following spec/GOBBO_DATUM_V2_EXACT_TRANSFORM.md
-- step by step, so the answers are the same as in every other language of
-- the Gobbo SDK. sql/test/run_conformance.py proves that against the shared
-- conformance pack.
--
-- A Gobbo Voxel path can have 55 digits, more than an Oracle NUMBER holds
-- exactly, so path_int is VARCHAR2 here. Latitude, longitude and altitude
-- are BINARY_DOUBLE; a NUMBER column is converted for you.

SET DEFINE OFF
SET SQLBLANKLINES ON
WHENEVER SQLERROR EXIT FAILURE

CREATE OR REPLACE AND COMPILE JAVA SOURCE NAMED "GobboDb" AS
// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
import java.math.BigDecimal;
import java.math.BigInteger;
import java.math.MathContext;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;

public class GobboDb {
  static final BigInteger ZERO = BigInteger.ZERO;
  static final BigInteger ONE = BigInteger.ONE;
  static final BigInteger TWO = BigInteger.valueOf(2);
  static final BigInteger EIGHT = BigInteger.valueOf(8);
  static final BigInteger FX = BigInteger.TEN.pow(30);
  static final BigInteger FX_PER_PM = BigInteger.TEN.pow(18);
  static final BigInteger ROOT_PM = BigInteger.TEN.pow(21);
  static final BigInteger OFFSET_PM = BigInteger.valueOf(5).multiply(BigInteger.TEN.pow(20));
  static final BigInteger PM_PER_M = BigInteger.TEN.pow(12);
  static final BigInteger PI_FX = new BigInteger("3141592653589793238462643383280");
  static final BigInteger HALF_PI_FX = roundDiv(PI_FX, TWO);
  static final BigInteger A_FX = BigInteger.valueOf(6378137L).multiply(FX);
  static final BigInteger B_FX = BigInteger.valueOf(6356752314245L).multiply(BigInteger.TEN.pow(24));
  static final BigInteger E2_FX =
      FX.subtract(roundDiv(B_FX.multiply(B_FX), roundDiv(A_FX.multiply(A_FX), FX)));
  static final BigInteger MAX_SAFE = BigInteger.valueOf(9007199254740991L);
  static final int MAX_DEPTH = 60;
  static final String[] FACT_KINDS =
      {"raw_measurement", "derived_measurement", "estimate", "label", "correction"};

  static IllegalArgumentException refuse(String message) {
    return new IllegalArgumentException("gobbo: " + message);
  }

  // ---- integer helpers (transform spec section 3) -------------------------

  static BigInteger floorDiv(BigInteger n, BigInteger d) {
    BigInteger[] qr = n.divideAndRemainder(d);
    return (qr[1].signum() != 0 && n.signum() < 0) ? qr[0].subtract(ONE) : qr[0];
  }

  static BigInteger roundDiv(BigInteger n, BigInteger d) {
    return floorDiv(n.shiftLeft(1).add(d), d.shiftLeft(1));
  }

  static BigInteger ceilDiv(BigInteger n, BigInteger d) {
    return floorDiv(n.add(d).subtract(ONE), d);
  }

  static BigInteger mulFx(BigInteger a, BigInteger b) {
    return roundDiv(a.multiply(b), FX);
  }

  static BigInteger isqrt(BigInteger n) {
    if (n.signum() < 0) throw refuse("square root of a negative number");
    if (n.compareTo(TWO) < 0) return n;
    BigInteger x = ONE.shiftLeft((n.bitLength() + 1) / 2);
    while (true) {
      BigInteger next = x.add(n.divide(x)).shiftRight(1);
      if (next.compareTo(x) >= 0) return x;
      x = next;
    }
  }

  // ---- input (section 5) ---------------------------------------------------

  static BigInteger float64ToFx(double v) {
    if (Double.isNaN(v) || Double.isInfinite(v)) throw refuse("a coordinate must be a finite number");
    long bits = Double.doubleToRawLongBits(v);
    boolean negative = bits < 0;
    int rawExp = (int) ((bits >>> 52) & 0x7FF);
    long frac = bits & 0xFFFFFFFFFFFFFL;
    BigInteger m;
    int e;
    if (rawExp == 0) {
      if (frac == 0) return ZERO;
      m = BigInteger.valueOf(frac);
      e = -1074;
    } else {
      m = BigInteger.valueOf(frac | (1L << 52));
      e = rawExp - 1075;
    }
    BigInteger mag = e >= 0 ? m.multiply(FX).shiftLeft(e) : roundDiv(m.multiply(FX), ONE.shiftLeft(-e));
    return negative ? mag.negate() : mag;
  }

  // ---- deterministic sine and cosine (section 6) ---------------------------

  static BigInteger sinTaylor(BigInteger x) {
    BigInteger x2 = mulFx(x, x);
    BigInteger t = x;
    BigInteger sum = x;
    for (long k = 1; ; k++) {
      t = mulFx(t, x2);
      t = roundDiv(t, BigInteger.valueOf((2 * k) * (2 * k + 1))).negate();
      sum = sum.add(t);
      if (t.signum() == 0) return sum;
    }
  }

  static BigInteger cosTaylor(BigInteger x) {
    BigInteger x2 = mulFx(x, x);
    BigInteger t = FX;
    BigInteger sum = FX;
    for (long k = 1; ; k++) {
      t = mulFx(t, x2);
      t = roundDiv(t, BigInteger.valueOf((2 * k - 1) * (2 * k))).negate();
      if (t.signum() == 0) return sum;
      sum = sum.add(t);
    }
  }

  static BigInteger trig(BigInteger rad, boolean sine) {
    BigInteger k = roundDiv(rad, HALF_PI_FX);
    BigInteger r = rad.subtract(k.multiply(HALF_PI_FX));
    int q = k.mod(BigInteger.valueOf(4)).intValue();
    if (sine) {
      switch (q) {
        case 0: return sinTaylor(r);
        case 1: return cosTaylor(r);
        case 2: return sinTaylor(r).negate();
        default: return cosTaylor(r).negate();
      }
    }
    switch (q) {
      case 0: return cosTaylor(r);
      case 1: return sinTaylor(r).negate();
      case 2: return cosTaylor(r).negate();
      default: return sinTaylor(r);
    }
  }

  // ---- latitude, longitude, altitude to ECEF (section 7) -------------------

  // latFx, lonFx, altFx, phi, lambda, sinPhi, cosPhi, sinLambda, cosLambda,
  // w, n, nReduced, x, y, z; all at scale 10^30.
  static BigInteger[] trace(BigInteger latIn, BigInteger lonIn, BigInteger alt) {
    BigInteger ninety = BigInteger.valueOf(90).multiply(FX);
    BigInteger half = BigInteger.valueOf(180).multiply(FX);
    BigInteger full = BigInteger.valueOf(360).multiply(FX);
    BigInteger lat = latIn.max(ninety.negate()).min(ninety);
    BigInteger lon = lonIn.add(half).mod(full).subtract(half);
    BigInteger phi = roundDiv(lat.multiply(PI_FX), half);
    BigInteger lambda = roundDiv(lon.multiply(PI_FX), half);
    BigInteger s = trig(phi, true);
    BigInteger c = trig(phi, false);
    BigInteger sl = trig(lambda, true);
    BigInteger cl = trig(lambda, false);
    BigInteger w = isqrt(FX.subtract(mulFx(E2_FX, mulFx(s, s))).multiply(FX));
    BigInteger n = roundDiv(A_FX.multiply(FX), w);
    BigInteger nh = n.add(alt);
    BigInteger x = mulFx(mulFx(nh, c), cl);
    BigInteger y = mulFx(mulFx(nh, c), sl);
    BigInteger nr = mulFx(n, FX.subtract(E2_FX));
    BigInteger z = mulFx(nr.add(alt), s);
    return new BigInteger[] {lat, lon, alt, phi, lambda, s, c, sl, cl, w, n, nr, x, y, z};
  }

  static BigInteger[] ecefPmOf(double lat, double lon, double alt) {
    BigInteger[] t = trace(float64ToFx(lat), float64ToFx(lon), float64ToFx(alt));
    return new BigInteger[] {roundDiv(t[12], FX_PER_PM), roundDiv(t[13], FX_PER_PM), roundDiv(t[14], FX_PER_PM)};
  }

  // ---- the Gobbo Voxel grid (section 8) ------------------------------------

  static int checkDepth(int depth) {
    if (depth < 0 || depth > MAX_DEPTH) throw refuse("depth must be between 0 and 60, got " + depth);
    return depth;
  }

  static BigInteger gPm(BigInteger ecefPm) {
    BigInteger g = ecefPm.add(OFFSET_PM);
    if (g.signum() < 0 || g.compareTo(ROOT_PM) >= 0) throw refuse("point outside the root Gobbo Voxel");
    return g;
  }

  static BigInteger[] gridOf(BigInteger[] ecefPm) {
    return new BigInteger[] {gPm(ecefPm[0]), gPm(ecefPm[1]), gPm(ecefPm[2])};
  }

  static BigInteger axisIndex(BigInteger g, int depth) {
    BigInteger i = floorDiv(g.shiftLeft(depth), ROOT_PM);
    BigInteger last = ONE.shiftLeft(depth).subtract(ONE);
    return i.max(ZERO).min(last);
  }

  static BigInteger minPm(BigInteger index, int depth) {
    return ceilDiv(index.multiply(ROOT_PM), ONE.shiftLeft(depth));
  }

  static BigInteger pathFromCell(BigInteger ix, BigInteger iy, BigInteger iz, int depth) {
    BigInteger p = ZERO;
    for (int level = 0; level < depth; level++) {
      int s = depth - 1 - level;
      int digit = (ix.testBit(s) ? 4 : 0) | (iy.testBit(s) ? 2 : 0) | (iz.testBit(s) ? 1 : 0);
      p = p.shiftLeft(3).or(BigInteger.valueOf(digit));
    }
    return p;
  }

  static BigInteger[] cellFromPath(BigInteger path, int depth) {
    BigInteger ix = ZERO, iy = ZERO, iz = ZERO;
    for (int level = 0; level < depth; level++) {
      if (path.testBit(3 * level + 2)) ix = ix.setBit(level);
      if (path.testBit(3 * level + 1)) iy = iy.setBit(level);
      if (path.testBit(3 * level)) iz = iz.setBit(level);
    }
    return new BigInteger[] {ix, iy, iz};
  }

  static BigInteger pathFromGrid(BigInteger[] g, int depth) {
    return pathFromCell(axisIndex(g[0], depth), axisIndex(g[1], depth), axisIndex(g[2], depth), depth);
  }

  static BigInteger parsePath(String pathInt, int depth) {
    checkDepth(depth);
    String s = pathInt == null ? "" : pathInt.trim();
    if (!allDigits(s)) throw refuse("path_int is not a whole number, zero or more: " + pathInt);
    BigInteger p = new BigInteger(s);
    if (p.bitLength() > 3 * depth) throw refuse("path_int " + s + " is not a Gobbo Voxel at depth " + depth);
    return p;
  }

  static String octOf(BigInteger path, int depth) {
    if (depth == 0) return "0";
    StringBuilder sb = new StringBuilder(path.toString(8));
    while (sb.length() < depth) sb.insert(0, '0');
    return sb.toString();
  }

  static String voxelText(BigInteger[] g, int depth) {
    BigInteger p = pathFromGrid(g, depth);
    return p.toString() + "|" + octOf(p, depth) + "|" + depth;
  }

  static BigInteger[] centerOf(BigInteger path, int depth) {
    if (depth == 0) return new BigInteger[] {ZERO, ZERO, ZERO};
    BigInteger[] c = cellFromPath(path.shiftLeft(3).or(BigInteger.valueOf(7)), depth + 1);
    return new BigInteger[] {
      minPm(c[0], depth + 1).subtract(OFFSET_PM),
      minPm(c[1], depth + 1).subtract(OFFSET_PM),
      minPm(c[2], depth + 1).subtract(OFFSET_PM)
    };
  }

  static double pmToM(BigInteger pm) {
    BigInteger[] qr = pm.divideAndRemainder(PM_PER_M);
    return qr[0].doubleValue() + qr[1].doubleValue() / 1e12;
  }

  static BigInteger whole(BigDecimal v, String name) {
    if (v == null) throw refuse(name + " is required");
    try {
      return v.toBigIntegerExact();
    } catch (ArithmeticException e) {
      throw refuse(name + " must be a whole number");
    }
  }

  // ---- what SQL calls: the datum -------------------------------------------

  public static String fxTrace(double lat, double lon, double alt) {
    BigInteger[] t = trace(float64ToFx(lat), float64ToFx(lon), float64ToFx(alt));
    t[0] = float64ToFx(lat);
    t[1] = float64ToFx(lon);
    return join(t);
  }

  public static String ecefPm(double lat, double lon, double alt) {
    return join(ecefPmOf(lat, lon, alt));
  }

  public static BigDecimal ecefMToPm(double v) {
    return new BigDecimal(roundDiv(float64ToFx(v), FX_PER_PM));
  }

  public static String voxel(double lat, double lon, double alt, int depth) {
    return voxelText(gridOf(ecefPmOf(lat, lon, alt)), checkDepth(depth));
  }

  public static String voxelFromEcefPm(BigDecimal x, BigDecimal y, BigDecimal z, int depth) {
    BigInteger[] e = {whole(x, "x_pm"), whole(y, "y_pm"), whole(z, "z_pm")};
    return voxelText(gridOf(e), checkDepth(depth));
  }

  public static String voxelForPrecision(double lat, double lon, double alt, double precisionM) {
    BigInteger[] g = gridOf(ecefPmOf(lat, lon, alt));
    double p = precisionM;
    if (Double.isNaN(p) || Double.isInfinite(p)) p = 5.0;
    else if (p < 0.001) p = 0.001;
    BigInteger r = ceilDiv(BigInteger.valueOf(23).multiply(float64ToFx(p)), BigInteger.valueOf(20).multiply(FX_PER_PM));
    BigInteger twoR = r.shiftLeft(1);
    int d;
    if (r.signum() <= 0) {
      d = MAX_DEPTH;
    } else if (twoR.compareTo(ROOT_PM) > 0) {
      d = -1;
    } else {
      d = 0;
      while (d < MAX_DEPTH && twoR.shiftLeft(d + 1).compareTo(ROOT_PM) <= 0) d++;
    }
    int chosen = 0;
    for (; d >= 0; d--) {
      boolean inside = true;
      for (int axis = 0; axis < 3 && inside; axis++) {
        inside = floorDiv(g[axis].subtract(r).shiftLeft(d), ROOT_PM)
            .equals(floorDiv(g[axis].add(r).shiftLeft(d), ROOT_PM));
      }
      if (inside) {
        chosen = d;
        break;
      }
    }
    return voxelText(g, chosen);
  }

  public static String boundsPm(String pathInt, int depth) {
    BigInteger[] c = cellFromPath(parsePath(pathInt, depth), depth);
    return join(new BigInteger[] {
      minPm(c[0], depth), minPm(c[1], depth), minPm(c[2], depth),
      minPm(c[0].add(ONE), depth), minPm(c[1].add(ONE), depth), minPm(c[2].add(ONE), depth)
    });
  }

  public static String centerPm(String pathInt, int depth) {
    return join(centerOf(parsePath(pathInt, depth), depth));
  }

  // which: 0 latitude, 1 longitude (degrees), 2 altitude (metres). Display only.
  public static double centerLla(String pathInt, int depth, int which) {
    BigInteger[] c = centerOf(parsePath(pathInt, depth), depth);
    double x = pmToM(c[0]), y = pmToM(c[1]), z = pmToM(c[2]);
    final double a = 6378137.0;
    final double b = 6356752.314245;
    final double e2 = 1.0 - (b * b) / (a * a);
    double p = StrictMath.sqrt(x * x + y * y);
    double phi = StrictMath.atan2(z, p * (1 - e2));
    double alt = 0.0;
    for (int i = 0; i < 50; i++) {
      double s = StrictMath.sin(phi);
      double co = StrictMath.cos(phi);
      double w = StrictMath.sqrt(1 - e2 * s * s);
      double n = a / w;
      alt = p * co + z * s - a * w;
      double next = StrictMath.atan2(z, p * (1 - e2 * n / (n + alt)));
      if (next == phi) break;
      phi = next;
    }
    if (which == 0) return phi * (180.0 / Math.PI);
    if (which == 1) return StrictMath.atan2(y, x) * (180.0 / Math.PI);
    return alt + 0.0;
  }

  public static String pathIntToOct(String pathInt, int depth) {
    return octOf(parsePath(pathInt, depth), depth);
  }

  public static String pathOctToInt(String pathOct) {
    String s = pathOct == null ? "" : pathOct;
    if (s.isEmpty() || s.length() > MAX_DEPTH) throw refuse("not an octal Gobbo Voxel path: " + pathOct);
    for (int i = 0; i < s.length(); i++) {
      char ch = s.charAt(i);
      if (ch < '0' || ch > '7') throw refuse("not an octal Gobbo Voxel path: " + pathOct);
    }
    return new BigInteger(s, 8).toString();
  }

  public static String ancestor(String pathInt, int depth, int toDepth) {
    BigInteger p = parsePath(pathInt, depth);
    if (toDepth < 0 || toDepth > depth) throw refuse("to_depth must be between 0 and the depth of the voxel");
    return p.shiftRight(3 * (depth - toDepth)).toString();
  }

  // ---- STAMP identity: stampv:2 --------------------------------------------

  public static String jsNumber(double d) {
    if (Double.isNaN(d) || Double.isInfinite(d)) throw refuse("stampv:2 rejects a number that is not finite");
    if (d == 0.0) return "0";
    boolean negative = d < 0;
    double a = Math.abs(d);
    // The shortest decimal that reads back to the same double; of two with
    // the same length, the one nearer the exact value.
    BigDecimal exact = new BigDecimal(a);
    BigDecimal shortest = exact;
    for (int k = 1; k <= 17; k++) {
      BigDecimal down = exact.round(new MathContext(k, RoundingMode.DOWN));
      BigDecimal up = exact.round(new MathContext(k, RoundingMode.UP));
      boolean downOk = down.doubleValue() == a;
      boolean upOk = up.doubleValue() == a;
      if (downOk && upOk) {
        int cmp = exact.subtract(down).compareTo(up.subtract(exact));
        if (cmp < 0) {
          shortest = down;
        } else if (cmp > 0) {
          shortest = up;
        } else {
          shortest = exact.round(new MathContext(k, RoundingMode.HALF_EVEN));
        }
        break;
      }
      if (downOk || upOk) {
        shortest = downOk ? down : up;
        break;
      }
    }
    BigDecimal dec = shortest.stripTrailingZeros();
    String digits = dec.unscaledValue().toString();
    int k = digits.length();
    int n = k - dec.scale();
    String out;
    if (k <= n && n <= 21) {
      out = digits + zeros(n - k);
    } else if (0 < n && n <= 21) {
      out = digits.substring(0, n) + "." + digits.substring(n);
    } else if (-6 < n && n <= 0) {
      out = "0." + zeros(-n) + digits;
    } else {
      int e = n - 1;
      out = digits.substring(0, 1) + (k > 1 ? "." + digits.substring(1) : "")
          + "e" + (e >= 0 ? "+" : "-") + Math.abs(e);
    }
    return negative ? "-" + out : out;
  }

  static BigInteger temporalMsOf(String temporal) {
    String s = temporal == null ? "" : temporal.trim();
    int dot = s.indexOf('.');
    if (dot >= 0) s = s.substring(0, dot);
    if (!allDigits(s)) return null;
    BigInteger big = new BigInteger(s);
    int n = s.length();
    if (n >= 22) return big.divide(BigInteger.TEN.pow(12));
    if (n >= 17) return big.divide(BigInteger.TEN.pow(6));
    if (n >= 15) return big.divide(BigInteger.TEN.pow(3));
    if (n >= 12) return big;
    return big.multiply(BigInteger.valueOf(1000));
  }

  public static BigDecimal temporalMs(String temporal) {
    BigInteger ms = temporalMsOf(temporal);
    return ms == null ? null : new BigDecimal(ms);
  }

  static String textField(String field, String value) {
    String v = Normalizer.normalize(value == null ? "" : value, Normalizer.Form.NFC);
    for (int i = 0; i < v.length(); i++) {
      char ch = v.charAt(i);
      if (ch <= 0x1F || ch == 0x7F) throw refuse("stampv:2 field \"" + field + "\" contains a control character");
    }
    return v;
  }

  static String intField(String field, BigDecimal value) {
    BigInteger v = whole(value, field);
    if (v.abs().compareTo(MAX_SAFE) > 0) throw refuse("stampv:2 field \"" + field + "\" is outside the safe integer range");
    return v.toString();
  }

  static String line(String key, String value) {
    return key + ":" + value.getBytes(StandardCharsets.UTF_8).length + ":" + value;
  }

  // An optional float64 arrives as its 16 hexadecimal digits, or null when not given.
  static Double opt(String bits) {
    if (bits == null || bits.isEmpty()) return null;
    return Double.valueOf(Double.longBitsToDouble(Long.parseUnsignedLong(bits, 16)));
  }

  static String numberField(Double v) {
    return v == null ? "" : jsNumber(v.doubleValue());
  }

  public static String canonical(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String pathOct, String pointValue, String latBits, String lonBits, String altBits) {
    Double lat = opt(latBits), lon = opt(lonBits), alt = opt(altBits);
    String path = pathInt == null ? "" : pathInt.trim();
    if (!allDigits(path)) throw refuse("stampv:2 field \"pathInt\" must be a whole number, zero or more");
    BigInteger d = whole(depth, "depth");
    if (d.signum() < 0) throw refuse("stampv:2 field \"depth\" must be zero or more");
    StringBuilder sb = new StringBuilder("stampv:2");
    sb.append('\n').append(line("datumId", "gobbo:v1"));
    sb.append('\n').append(line("pathOct", textField("pathOct", pathOct)));
    sb.append('\n').append(line("pathInt", new BigInteger(path).toString()));
    sb.append('\n').append(line("depth", d.toString()));
    sb.append('\n').append(line("temporal", intField("temporal", temporalMs)));
    sb.append('\n').append(line("assignment", textField("assignment", assignment)));
    sb.append('\n').append(line("metric", textField("metric", metric)));
    sb.append('\n').append(line("point", textField("point", point)));
    sb.append('\n').append(line("pointValue", textField("pointValue", pointValue)));
    sb.append('\n').append(line("lat", numberField(lat)));
    sb.append('\n').append(line("lon", numberField(lon)));
    sb.append('\n').append(line("alt", numberField(alt)));
    sb.append('\n').append(line("source", textField("source", source)));
    sb.append('\n').append(line("createdAt", intField("createdAt", createdAtMs)));
    return sb.toString();
  }

  static byte[] sha256(byte[] data) {
    try {
      return MessageDigest.getInstance("SHA-256").digest(data);
    } catch (java.security.NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }

  public static String stampId(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String pathOct, String pointValue, String latBits, String lonBits, String altBits) {
    byte[] h = sha256(canonical(pathInt, depth, temporalMs, assignment, metric, point, source,
        createdAtMs, pathOct, pointValue, latBits, lonBits, altBits).getBytes(StandardCharsets.UTF_8));
    StringBuilder sb = new StringBuilder(64);
    for (int i = 0; i < h.length; i++) {
      sb.append(Character.forDigit((h[i] >> 4) & 15, 16)).append(Character.forDigit(h[i] & 15, 16));
    }
    return sb.toString();
  }

  // ---- the STAMP sentence ---------------------------------------------------

  static long daysFromCivil(long y, long m, long d) {
    y = m <= 2 ? y - 1 : y;
    long era = (y >= 0 ? y : y - 399) / 400;
    long yoe = y - era * 400;
    long doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    return era * 146097 + (yoe * 365 + yoe / 4 - yoe / 100 + doy) - 719468;
  }

  static long[] civilFromDays(long z) {
    z += 719468;
    long era = (z >= 0 ? z : z - 146096) / 146097;
    long doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    long mp = (5 * doy + 2) / 153;
    long d = doy - (153 * mp + 2) / 5 + 1;
    long m = mp < 10 ? mp + 3 : mp - 9;
    return new long[] {yoe + era * 400 + (m <= 2 ? 1 : 0), m, d};
  }

  static String pad(long v, int width) {
    StringBuilder sb = new StringBuilder(Long.toString(v));
    while (sb.length() < width) sb.insert(0, '0');
    return sb.toString();
  }

  static String isoFromMs(long ms) {
    long days = Math.floorDiv(ms, 86400000L);
    long rem = Math.floorMod(ms, 86400000L);
    long[] c = civilFromDays(days);
    return pad(c[0], 4) + "-" + pad(c[1], 2) + "-" + pad(c[2], 2) + "T" + pad(rem / 3600000, 2) + ":"
        + pad(rem / 60000 % 60, 2) + ":" + pad(rem / 1000 % 60, 2) + "." + pad(rem % 1000, 3) + "Z";
  }

  static boolean allDigits(String s) {
    if (s.isEmpty()) return false;
    for (int i = 0; i < s.length(); i++) {
      char ch = s.charAt(i);
      if (ch < '0' || ch > '9') return false;
    }
    return true;
  }

  static long num(String s) {
    return allDigits(s) ? Long.parseLong(s) : -1;
  }

  // Strict ISO-8601: YYYY-MM-DDTHH:MM[:SS[.fff]] with Z, +HH:MM, -HH:MM or no zone (UTC).
  static Long isoToMs(String raw) {
    if (raw.length() < 16) return null;
    if (raw.charAt(4) != '-' || raw.charAt(7) != '-' || raw.charAt(10) != 'T' || raw.charAt(13) != ':') return null;
    long y = num(raw.substring(0, 4)), mo = num(raw.substring(5, 7)), d = num(raw.substring(8, 10));
    long h = num(raw.substring(11, 13)), mi = num(raw.substring(14, 16));
    if (y < 0 || mo < 0 || d < 0 || h < 0 || mi < 0) return null;
    String rest = raw.substring(16);
    long sec = 0, ms = 0;
    if (rest.startsWith(":")) {
      if (rest.length() < 3) return null;
      sec = num(rest.substring(1, 3));
      if (sec < 0) return null;
      rest = rest.substring(3);
      if (rest.startsWith(".")) {
        int end = 1;
        while (end < rest.length() && rest.charAt(end) >= '0' && rest.charAt(end) <= '9') end++;
        if (end == 1) return null;
        String digits = (rest.substring(1, end) + "00").substring(0, 3);
        ms = Long.parseLong(digits);
        rest = rest.substring(end);
      }
    }
    long offsetMin = 0;
    if (!rest.isEmpty() && !rest.equals("Z")) {
      if (rest.length() != 6 || (rest.charAt(0) != '+' && rest.charAt(0) != '-') || rest.charAt(3) != ':') return null;
      long oh = num(rest.substring(1, 3)), om = num(rest.substring(4, 6));
      if (oh < 0 || om < 0) return null;
      offsetMin = oh * 60 + om;
      if (rest.charAt(0) == '-') offsetMin = -offsetMin;
    }
    if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || sec > 59) return null;
    long days = daysFromCivil(y, mo, d);
    long[] c = civilFromDays(days);
    if (c[0] != y || c[1] != mo || c[2] != d) return null;
    return Long.valueOf(days * 86400000L + (h * 60 + mi - offsetMin) * 60000L + sec * 1000 + ms);
  }

  static String timePhrase(String temporal) {
    String raw = temporal == null ? "" : temporal.trim();
    BigInteger big = temporalMsOf(raw);
    Long ms = null;
    if (big != null) {
      // Past the year 9999 there is no agreed spelling; keep the text.
      if (big.compareTo(BigInteger.valueOf(253402300799999L)) > 0) return raw;
      ms = Long.valueOf(big.longValue());
    } else {
      ms = isoToMs(raw);
    }
    return ms == null ? raw : isoFromMs(ms.longValue());
  }

  public static String sentence(BigDecimal depth, String temporal, String assignment, String metric,
      String point, String pathOct, String pathInt, String pointUnit, String pointErrorBits,
      String source, String tense, String issuedAt) {
    Double pointError = opt(pointErrorBits);
    if (depth == null) throw refuse("depth is required");
    String voxel = (pathOct != null && !pathOct.isEmpty()) ? pathOct
        : (pathInt == null || pathInt.isEmpty() ? "0" : pathInt);
    String unit = pointUnit == null ? "" : pointUnit.trim();
    String who = assignment == null ? "" : assignment.trim();
    String what = metric == null ? "" : metric.trim();
    String pt = point == null ? "" : point;
    String val = (unit.isEmpty() ? pt : pt + " " + unit).trim();
    String src = source == null ? "" : source.trim();
    String t = tense == null ? "present" : tense;
    String verb;
    if (t.equals("present")) verb = "of";
    else if (t.equals("future")) verb = "will be";
    else throw refuse("tense must be present or future, got " + tense);
    if (who.isEmpty()) who = "unknown's";
    else if (who.endsWith("s") || who.endsWith("S")) who = who + "'";
    else who = who + "'s";
    StringBuilder out = new StringBuilder();
    out.append("At ").append(voxel).append('@').append(whole(depth, "depth")).append(" at ")
        .append(timePhrase(temporal)).append(", ").append(who).append(' ')
        .append(what.isEmpty() ? "value" : what).append(' ').append(verb).append(' ')
        .append(val.isEmpty() ? "\u2014" : val);
    if (pointError != null) {
      double e = pointError.doubleValue();
      if (Double.isNaN(e) || Double.isInfinite(e) || e < 0) throw refuse("point_error must be a finite number, zero or more");
      out.append(" \u00B1").append(jsNumber(e));
    }
    if (!src.isEmpty()) out.append(", per ").append(src);
    if (t.equals("future") && issuedAt != null && !issuedAt.isEmpty()) out.append(", issued ").append(timePhrase(issuedAt));
    return out.append('.').toString();
  }

  // ---- the STAMP vector: stampvec:1 -----------------------------------------

  static String trimSpaces(String s) {
    int a = 0, b = s.length();
    while (a < b && s.charAt(a) == ' ') a++;
    while (b > a && s.charAt(b - 1) == ' ') b--;
    return s.substring(a, b);
  }

  // The Point as a number, or null when it is text.
  static Double pointNumber(String point) {
    String t = trimSpaces(point);
    int i = 0, n = t.length();
    if (i < n && (t.charAt(i) == '+' || t.charAt(i) == '-')) i++;
    int intDigits = 0, fracDigits = 0;
    while (i < n && isDigit(t.charAt(i))) { i++; intDigits++; }
    if (i < n && t.charAt(i) == '.') {
      i++;
      while (i < n && isDigit(t.charAt(i))) { i++; fracDigits++; }
    }
    if (intDigits == 0 && fracDigits == 0) return null;
    if (i < n && (t.charAt(i) == 'e' || t.charAt(i) == 'E')) {
      i++;
      if (i < n && (t.charAt(i) == '+' || t.charAt(i) == '-')) i++;
      int expDigits = 0;
      while (i < n && isDigit(t.charAt(i))) { i++; expDigits++; }
      if (expDigits == 0) return null;
    }
    if (i != n) return null;
    double v = Double.parseDouble(t);
    if (Double.isNaN(v) || Double.isInfinite(v)) return null;
    return Double.valueOf(v + 0.0);
  }

  static boolean isDigit(char ch) {
    return ch >= '0' && ch <= '9';
  }

  static void pair(double[] vec, int index, String name, Double value, boolean nonNegative) {
    if (value == null) return;
    double v = value.doubleValue();
    if (Double.isNaN(v) || Double.isInfinite(v) || (nonNegative && v < 0)) {
      throw refuse(name + " must be a finite number" + (nonNegative ? ", zero or more" : ""));
    }
    vec[index] = 1.0;
    vec[index + 1] = v + 0.0;
  }

  static void hashText(double[] vec, String field, int start, int length, String text) {
    if (text == null || text.isEmpty()) return;
    byte[] data = textField(field, text).getBytes(StandardCharsets.UTF_8);
    byte[] prefix = ("stampvec:1|" + field + "|").getBytes(StandardCharsets.US_ASCII);
    List<byte[]> features = new ArrayList<byte[]>();
    features.add(concat(prefix, (byte) '=', data, 0, data.length));
    byte[] token = new byte[data.length];
    int used = 0;
    for (int i = 0; i <= data.length; i++) {
      int b = i < data.length ? data[i] & 0xFF : -1;
      if (b >= 0x41 && b <= 0x5A) {
        token[used++] = (byte) (b + 0x20);
      } else if ((b >= 0x30 && b <= 0x39) || (b >= 0x61 && b <= 0x7A) || b >= 0x80) {
        token[used++] = (byte) b;
      } else if (used > 0) {
        features.add(concat(prefix, (byte) '~', token, 0, used));
        used = 0;
      }
    }
    for (byte[] feature : features) {
      byte[] h = sha256(feature);
      long first = ((h[0] & 0xFFL) << 24) | ((h[1] & 0xFFL) << 16) | ((h[2] & 0xFFL) << 8) | (h[3] & 0xFFL);
      int index = (int) (first % length);
      vec[start + index] += ((h[4] & 1) == 0) ? 1.0 : -1.0;
    }
  }

  static byte[] concat(byte[] prefix, byte mark, byte[] data, int from, int count) {
    byte[] out = new byte[prefix.length + 1 + count];
    System.arraycopy(prefix, 0, out, 0, prefix.length);
    out[prefix.length] = mark;
    System.arraycopy(data, from, out, prefix.length + 1, count);
    return out;
  }

  static double[] vectorOf(String pathInt, BigDecimal depthIn, String temporal, String assignment,
      String metric, String point, BigDecimal createdAtMs, String source, String factKind,
      String pointValue, Double lat, Double lon, Double alt, String pointUnit, Double pointError,
      Double positionErrorM) {
    BigInteger depthBig = whole(depthIn, "depth");
    if (depthBig.signum() < 0 || depthBig.compareTo(BigInteger.valueOf(MAX_DEPTH)) > 0) {
      throw refuse("depth must be between 0 and 60, got " + depthBig);
    }
    int depth = depthBig.intValue();
    BigInteger path = parsePath(pathInt, depth);

    String digits = trimSpaces(temporal == null ? "" : temporal);
    int dot = digits.indexOf('.');
    if (dot >= 0) digits = digits.substring(0, dot);
    int n = digits.length();
    if (!allDigits(digits) || n > 30) throw refuse("temporal must be a Unix time in digits, got " + temporal);
    BigInteger ms;
    BigInteger rest = ZERO;
    if (n >= 22) {
      ms = new BigInteger(digits.substring(0, n - 12));
      rest = new BigInteger(digits.substring(n - 12));
    } else if (n >= 17) {
      ms = new BigInteger(digits.substring(0, n - 6));
      rest = new BigInteger(digits.substring(n - 6)).multiply(BigInteger.TEN.pow(6));
    } else if (n >= 15) {
      ms = new BigInteger(digits.substring(0, n - 3));
      rest = new BigInteger(digits.substring(n - 3)).multiply(BigInteger.TEN.pow(9));
    } else if (n >= 12) {
      ms = new BigInteger(digits);
    } else {
      ms = new BigInteger(digits + "000");
    }
    if (ms.compareTo(MAX_SAFE) > 0) throw refuse("temporal is out of range: " + temporal);
    BigInteger created = whole(createdAtMs, "created_at_ms");
    if (created.signum() < 0 || created.compareTo(MAX_SAFE) > 0) throw refuse("created_at_ms is out of range");
    String kindName = factKind == null ? "raw_measurement" : factKind;
    int kind = -1;
    for (int i = 0; i < FACT_KINDS.length; i++) {
      if (FACT_KINDS[i].equals(kindName)) kind = i;
    }
    if (kind < 0) throw refuse("fact_kind " + factKind + " is not one of the five kinds");

    double[] vec = new double[512];
    BigInteger[] c = centerOf(path, depth);
    for (int axis = 0; axis < 3; axis++) {
      BigInteger[] qr = c[axis].divideAndRemainder(PM_PER_M);
      vec[2 * axis] = qr[0].doubleValue() + 0.0;
      vec[2 * axis + 1] = qr[1].doubleValue() + 0.0;
    }
    vec[6] = depth;
    vec[7] = ms.doubleValue();
    vec[8] = rest.doubleValue();
    vec[9] = created.doubleValue();
    String pt = point == null ? "" : point;
    Double number = pointNumber(pt);
    if (number != null) {
      vec[10] = 1.0;
      vec[11] = number.doubleValue();
    }
    pair(vec, 12, "point_error", pointError, true);
    pair(vec, 14, "position_error_m", positionErrorM, true);
    pair(vec, 16, "lat", lat, false);
    pair(vec, 18, "lon", lon, false);
    pair(vec, 20, "alt", alt, false);
    vec[22 + kind] = 1.0;
    hashText(vec, "assignment", 32, 160, assignment);
    hashText(vec, "metric", 192, 160, metric);
    hashText(vec, "point", 352, 64, (pointValue != null && !pointValue.isEmpty()) ? pointValue : pt);
    hashText(vec, "pointUnit", 416, 32, pointUnit);
    hashText(vec, "source", 448, 64, source);
    return vec;
  }

  // The 512 numbers as their float64 bit patterns: 16 hexadecimal digits each.
  public static String vectorHex(String pathInt, BigDecimal depth, String temporal, String assignment,
      String metric, String point, BigDecimal createdAtMs, String source, String factKind,
      String pointValue, String lat, String lon, String alt, String pointUnit, String pointError,
      String positionErrorM) {
    double[] vec = vectorOf(pathInt, depth, temporal, assignment, metric, point, createdAtMs, source,
        factKind, pointValue, opt(lat), opt(lon), opt(alt), pointUnit, opt(pointError), opt(positionErrorM));
    StringBuilder sb = new StringBuilder(512 * 16);
    for (int i = 0; i < vec.length; i++) {
      String h = Long.toHexString(Double.doubleToRawLongBits(vec[i]));
      for (int z = h.length(); z < 16; z++) sb.append('0');
      sb.append(h);
    }
    return sb.toString();
  }

  // The 512 numbers as a JSON array; each number reads back to the same float64.
  public static String vectorJson(String pathInt, BigDecimal depth, String temporal, String assignment,
      String metric, String point, BigDecimal createdAtMs, String source, String factKind,
      String pointValue, String lat, String lon, String alt, String pointUnit, String pointError,
      String positionErrorM) {
    double[] vec = vectorOf(pathInt, depth, temporal, assignment, metric, point, createdAtMs, source,
        factKind, pointValue, opt(lat), opt(lon), opt(alt), pointUnit, opt(pointError), opt(positionErrorM));
    StringBuilder sb = new StringBuilder(4096);
    sb.append('[');
    for (int i = 0; i < vec.length; i++) {
      if (i > 0) sb.append(',');
      sb.append(jsNumber(vec[i]));
    }
    return sb.append(']').toString();
  }

  // ---- small helpers ---------------------------------------------------------

  static String zeros(int count) {
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < count; i++) sb.append('0');
    return sb.toString();
  }

  // ---- the exactitude line (spec/STAMP_LINE_3.md) ---------------------------
  // Identity epoch 3, stampv:3, factv:1 and the written address gv1. Nothing
  // above changes. Every method gives the one answer the standard defines or
  // refuses; none substitutes a default.

  static final BigInteger MAX_TIME_MS = BigInteger.valueOf(253402300799999L);

  static IllegalArgumentException refuse3(String message) {
    return new IllegalArgumentException("gobbo line 3: " + message);
  }

  static boolean finite(double v) {
    return !Double.isNaN(v) && !Double.isInfinite(v);
  }

  static BigInteger errorRadiusPm(double e) {
    if (!finite(e) || e <= 0.0) throw refuse3("position error must be finite and greater than 0");
    return ceilDiv(float64ToFx(e), FX_PER_PM);
  }

  public static String voxelForError(double lat, double lon, double alt, String errorBits) {
    if (!finite(lat) || !finite(lon) || !finite(alt)) {
      throw refuse3("latitude, longitude and height must be finite numbers");
    }
    if (lat < -90.0 || lat > 90.0) throw refuse3("latitude must be from -90 to 90");
    if (lon < -180.0 || lon > 180.0) throw refuse3("longitude must be from -180 to 180");
    BigInteger[] g;
    try {
      g = gridOf(ecefPmOf(lat, lon, alt));
    } catch (IllegalArgumentException ex) {
      throw refuse3("the position is outside the datum");
    }
    Double error = opt(errorBits);
    int depth = MAX_DEPTH;
    if (error != null) {
      BigInteger r = errorRadiusPm(error.doubleValue());
      for (int axis = 0; axis < 3; axis++) {
        if (r.signum() < 1 || g[axis].subtract(r).signum() < 0 || g[axis].add(r).compareTo(ROOT_PM) >= 0) {
          throw refuse3("the error volume is not inside the datum");
        }
      }
      for (; depth >= 0; depth--) {
        boolean inside = true;
        for (int axis = 0; axis < 3 && inside; axis++) {
          inside = floorDiv(g[axis].subtract(r).shiftLeft(depth), ROOT_PM)
              .equals(floorDiv(g[axis].add(r).shiftLeft(depth), ROOT_PM));
        }
        if (inside) break;
      }
    }
    return voxelText(g, depth);
  }

  static int depth3(BigDecimal depth) {
    BigInteger d;
    try {
      d = depth == null ? null : depth.toBigIntegerExact();
    } catch (ArithmeticException e) {
      d = null;
    }
    if (d == null || d.signum() < 0 || d.compareTo(BigInteger.valueOf(MAX_DEPTH)) > 0) {
      throw refuse3("depth must be a whole number from 0 to 60");
    }
    return d.intValue();
  }

  static BigInteger path3(String pathInt, int depth) {
    if (pathInt == null || !allDigits(pathInt)) throw refuse3("pathInt must be a whole number from 0 to 8^depth - 1");
    BigInteger p = new BigInteger(pathInt);
    if (p.bitLength() > 3 * depth) throw refuse3("pathInt must be a whole number from 0 to 8^depth - 1");
    return p;
  }

  public static int voxelContains(String pathA, BigDecimal depthA, String pathB, BigDecimal depthB) {
    int da = depth3(depthA), db = depth3(depthB);
    BigInteger a = path3(pathA, da), b = path3(pathB, db);
    return da <= db && b.shiftRight(3 * (db - da)).equals(a) ? 1 : 0;
  }

  static String time3(String name, BigDecimal ms) {
    BigInteger v;
    try {
      v = ms == null ? null : ms.toBigIntegerExact();
    } catch (ArithmeticException e) {
      v = null;
    }
    if (v == null || v.signum() < 0 || v.compareTo(MAX_TIME_MS) > 0) {
      throw refuse3(name + " must be whole milliseconds from 0 to 253402300799999");
    }
    return v.toString();
  }

  public static BigDecimal timeMsFromText(String text) {
    if (text == null || text.length() > 31 || !allDigits(text)) {
      throw refuse3("time text must be 1 to 31 ASCII digits");
    }
    BigInteger v = new BigInteger(text);
    int n = text.length();
    BigInteger ms = n >= 22 ? v.divide(BigInteger.TEN.pow(12))
        : n >= 17 ? v.divide(BigInteger.TEN.pow(6))
        : n >= 15 ? v.divide(BigInteger.TEN.pow(3))
        : n >= 12 ? v
        : v.multiply(BigInteger.valueOf(1000));
    return new BigDecimal(time3("time", new BigDecimal(ms)));
  }

  static String text3(String field, String value) {
    String v = Normalizer.normalize(value == null ? "" : value, Normalizer.Form.NFC);
    for (int i = 0; i < v.length(); i++) {
      char ch = v.charAt(i);
      if (ch <= 0x1F || ch == 0x7F) throw refuse3(field + " holds a control character");
    }
    return v;
  }

  static String number3(String field, Double v) {
    if (v == null) return "";
    if (!finite(v.doubleValue())) throw refuse3(field + " must be finite");
    return jsNumber(v.doubleValue());
  }

  static void shared3(StringBuilder sb, String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point) {
    int d = depth3(depth);
    sb.append('\n').append(line("pathInt", path3(pathInt, d).toString()));
    sb.append('\n').append(line("depth", Integer.toString(d)));
    sb.append('\n').append(line("temporal", time3("temporal", temporalMs)));
    sb.append('\n').append(line("assignment", text3("assignment", assignment)));
    sb.append('\n').append(line("metric", text3("metric", metric)));
    sb.append('\n').append(line("point", text3("point", point)));
  }

  public static String canonical3(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    boolean known = false;
    for (int i = 0; i < FACT_KINDS.length; i++) known |= FACT_KINDS[i].equals(factKind);
    if (!known) {
      throw refuse3("factKind must be one of raw_measurement, derived_measurement, estimate, label, correction");
    }
    String positionError = "not stated";
    Double pos = opt(positionErrorBits);
    if (pos != null) {
      errorRadiusPm(pos.doubleValue());
      positionError = jsNumber(pos.doubleValue());
    }
    Double pe = opt(pointErrorBits);
    if (pe != null && (!finite(pe.doubleValue()) || pe.doubleValue() < 0.0)) {
      throw refuse3("pointError must be finite and 0 or greater");
    }
    StringBuilder sb = new StringBuilder("stampv:3");
    sb.append('\n').append(line("datumId", "gobbo:v1"));
    sb.append('\n').append(line("epoch", "3"));
    shared3(sb, pathInt, depth, temporalMs, assignment, metric, point);
    sb.append('\n').append(line("pointValue", text3("pointValue", pointValue)));
    sb.append('\n').append(line("lat", number3("lat", opt(latBits))));
    sb.append('\n').append(line("lon", number3("lon", opt(lonBits))));
    sb.append('\n').append(line("alt", number3("alt", opt(altBits))));
    sb.append('\n').append(line("latText", text3("latText", latText)));
    sb.append('\n').append(line("lonText", text3("lonText", lonText)));
    sb.append('\n').append(line("altText", text3("altText", altText)));
    sb.append('\n').append(line("positionError", positionError));
    sb.append('\n').append(line("pointError", number3("pointError", pe)));
    sb.append('\n').append(line("factKind", factKind));
    sb.append('\n').append(line("source", text3("source", source)));
    sb.append('\n').append(line("createdAt", time3("createdAt", createdAtMs)));
    return sb.toString();
  }

  static String sha256Hex(String text) {
    byte[] h = sha256(text.getBytes(StandardCharsets.UTF_8));
    StringBuilder sb = new StringBuilder(64);
    for (int i = 0; i < h.length; i++) {
      sb.append(Character.forDigit((h[i] >> 4) & 15, 16)).append(Character.forDigit(h[i] & 15, 16));
    }
    return sb.toString();
  }

  public static String stampId3(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    return sha256Hex(canonical3(pathInt, depth, temporalMs, assignment, metric, point, source,
        createdAtMs, factKind, positionErrorBits, pointValue, latBits, lonBits, altBits, latText,
        lonText, altText, pointErrorBits));
  }

  public static String factCanonical(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point) {
    StringBuilder sb = new StringBuilder("factv:1");
    sb.append('\n').append(line("datumId", "gobbo:v1"));
    shared3(sb, pathInt, depth, temporalMs, assignment, metric, point);
    return sb.toString();
  }

  public static String factId(String pathInt, BigDecimal depth, BigDecimal temporalMs,
      String assignment, String metric, String point) {
    return sha256Hex(factCanonical(pathInt, depth, temporalMs, assignment, metric, point));
  }

  static String two(int v) {
    return v < 10 ? "0" + v : Integer.toString(v);
  }

  static String checkDigits3(BigInteger path, int depth) {
    BigInteger n = new BigInteger(two(depth) + path.toString());
    return two(98 - n.multiply(BigInteger.valueOf(100)).mod(BigInteger.valueOf(97)).intValue());
  }

  public static String formatAddress(String pathInt, BigDecimal depth) {
    int d = depth3(depth);
    BigInteger p = path3(pathInt, d);
    return "gv1:" + d + ":" + p.toString() + ":" + checkDigits3(p, d);
  }

  static boolean plain(String s, int maxLength) {
    return allDigits(s) && s.length() <= maxLength && (s.length() == 1 || s.charAt(0) != '0');
  }

  public static String parseAddress(String text) {
    String[] parts = text == null ? new String[0] : text.split(":", -1);
    if (parts.length != 4 || !parts[0].equals("gv1") || !plain(parts[1], 2) || !plain(parts[2], 1000)
        || parts[3].length() != 2 || !allDigits(parts[3])) {
      throw refuse3("not a written Gobbo Voxel address");
    }
    int d = Integer.parseInt(parts[1]);
    if (d > MAX_DEPTH) throw refuse3("depth must be a whole number from 0 to 60");
    BigInteger p = path3(parts[2], d);
    if (!parts[3].equals(checkDigits3(p, d))) throw refuse3("the check digits of the address do not match");
    return p.toString() + "|" + octOf(p, d) + "|" + d;
  }

  static String join(BigInteger[] values) {
    StringBuilder sb = new StringBuilder();
    for (int i = 0; i < values.length; i++) {
      if (i > 0) sb.append('|');
      sb.append(values[i].toString());
    }
    return sb.toString();
  }
}
/

-- ---------------------------------------------------------------------------
-- SQL types for answers that have more than one part
-- ---------------------------------------------------------------------------

CREATE OR REPLACE TYPE gobbo_voxel_t FORCE AS OBJECT (
  path_int VARCHAR2(60),   -- decimal path (up to 55 digits)
  path_oct VARCHAR2(60),   -- octal path, one digit per level
  depth    NUMBER(2)
);
/

CREATE OR REPLACE TYPE gobbo_xyz_pm_t FORCE AS OBJECT (
  x_pm NUMBER, y_pm NUMBER, z_pm NUMBER          -- ECEF, whole picometres
);
/

CREATE OR REPLACE TYPE gobbo_bounds_pm_t FORCE AS OBJECT (
  min_gx_pm NUMBER, min_gy_pm NUMBER, min_gz_pm NUMBER,   -- inside the voxel
  max_gx_pm NUMBER, max_gy_pm NUMBER, max_gz_pm NUMBER    -- first value outside it
);
/

CREATE OR REPLACE TYPE gobbo_lla_t FORCE AS OBJECT (
  lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE  -- degrees, degrees, metres
);
/

CREATE OR REPLACE TYPE gobbo_vector_t FORCE AS VARRAY(512) OF BINARY_DOUBLE;
/

-- ---------------------------------------------------------------------------
-- The package SQL calls
-- ---------------------------------------------------------------------------

CREATE OR REPLACE PACKAGE gobbo AUTHID DEFINER AS
  FUNCTION version RETURN VARCHAR2 DETERMINISTIC;

  -- WGS-84 latitude and longitude (degrees) and altitude (metres above the
  -- ellipsoid) to ECEF in whole picometres. This is the identity transform.
  FUNCTION lla_to_ecef_pm(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT 0)
    RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION ecef_m_to_pm(v BINARY_DOUBLE) RETURN NUMBER DETERMINISTIC;

  -- The Gobbo Voxel that holds a position at a depth (0 to 60).
  FUNCTION voxel(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN gobbo_voxel_t DETERMINISTIC;
  FUNCTION path_int(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION path_oct(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION voxel_from_ecef_pm(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, depth NUMBER)
    RETURN gobbo_voxel_t DETERMINISTIC;

  -- Sphere-in-Voxel: the deepest Gobbo Voxel that fully contains a position
  -- and its uncertainty of precision_m metres.
  FUNCTION voxel_for_precision(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE,
                               precision_m BINARY_DOUBLE)
    RETURN gobbo_voxel_t DETERMINISTIC;

  -- A Gobbo Voxel back to numbers.
  FUNCTION voxel_bounds_pm(path_int VARCHAR2, depth NUMBER) RETURN gobbo_bounds_pm_t DETERMINISTIC;
  FUNCTION voxel_center_ecef_pm(path_int VARCHAR2, depth NUMBER) RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION voxel_center_lla(path_int VARCHAR2, depth NUMBER) RETURN gobbo_lla_t DETERMINISTIC;
  FUNCTION voxel_ancestor(path_int VARCHAR2, depth NUMBER, to_depth NUMBER) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION path_int_to_oct(path_int VARCHAR2, depth NUMBER) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION path_oct_to_int(path_oct VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;

  -- STAMP identity (stampv:2).
  FUNCTION js_number(x BINARY_DOUBLE) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION temporal_ms(temporal VARCHAR2) RETURN NUMBER DETERMINISTIC;
  FUNCTION stamp_canonical(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    path_oct VARCHAR2 DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION stamp_id(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    path_oct VARCHAR2 DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC;

  -- The STAMP sentence. tense is 'present', or 'future' for an E-STAMP.
  FUNCTION stamp_sentence(
    depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2,
    path_oct VARCHAR2 DEFAULT NULL, path_int VARCHAR2 DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    source VARCHAR2 DEFAULT NULL, tense VARCHAR2 DEFAULT 'present', issued_at VARCHAR2 DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC;

  -- The STAMP vector (stampvec:1): 512 float64 numbers.
  FUNCTION stamp_vector(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, created_at_ms NUMBER,
    source VARCHAR2 DEFAULT NULL, fact_kind VARCHAR2 DEFAULT 'raw_measurement',
    point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    position_error_m BINARY_DOUBLE DEFAULT NULL)
    RETURN gobbo_vector_t DETERMINISTIC;
  -- The same vector as JSON text, for TO_VECTOR(text, 512, FLOAT64).
  FUNCTION stamp_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, created_at_ms NUMBER,
    source VARCHAR2 DEFAULT NULL, fact_kind VARCHAR2 DEFAULT 'raw_measurement',
    point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    position_error_m BINARY_DOUBLE DEFAULT NULL)
    RETURN CLOB DETERMINISTIC;

  -- For the conformance run: every intermediate of the transform, at scale 10^30.
  FUNCTION fx_trace(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE) RETURN VARCHAR2 DETERMINISTIC;
  -- The exactitude line (spec/STAMP_LINE_3.md): identity epoch 3, stampv:3,
  -- factv:1 and the written address gv1. error_m and position_error NULL mean
  -- "not stated". voxel_contains answers 1 or 0.
  FUNCTION voxel_for_error(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE,
                           error_m BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC;
  FUNCTION voxel_contains(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER)
    RETURN NUMBER DETERMINISTIC;
  FUNCTION time_ms_from_text(time_text VARCHAR2) RETURN NUMBER DETERMINISTIC;
  FUNCTION stamp3_canonical(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION stamp3_id(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC;
  -- The STAMP vector of a record of this line (spec section 10): the
  -- stampvec:1 vector unchanged; "not stated" stays not stated.
  FUNCTION stamp3_vector(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_vector_t DETERMINISTIC;
  -- The same vector as JSON text, for TO_VECTOR(text, 512, FLOAT64).
  FUNCTION stamp3_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN CLOB DETERMINISTIC;
  FUNCTION fact_canonical(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
                          assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION fact_id(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
                   assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION format_address(path_int VARCHAR2, depth NUMBER) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION parse_address(address VARCHAR2) RETURN gobbo_voxel_t DETERMINISTIC;

END gobbo;
/

CREATE OR REPLACE PACKAGE BODY gobbo AS

  -- Java entry points ------------------------------------------------------

  FUNCTION j_fx_trace(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.fxTrace(double, double, double) return java.lang.String';
  FUNCTION j_ecef_pm(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.ecefPm(double, double, double) return java.lang.String';
  FUNCTION j_ecef_m_to_pm(v BINARY_DOUBLE) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.ecefMToPm(double) return java.math.BigDecimal';
  FUNCTION j_voxel(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxel(double, double, double, int) return java.lang.String';
  FUNCTION j_voxel_from_ecef_pm(x NUMBER, y NUMBER, z NUMBER, depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxelFromEcefPm(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, int) return java.lang.String';
  FUNCTION j_voxel_for_precision(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, p BINARY_DOUBLE) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxelForPrecision(double, double, double, double) return java.lang.String';
  FUNCTION j_bounds_pm(path_int VARCHAR2, depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.boundsPm(java.lang.String, int) return java.lang.String';
  FUNCTION j_center_pm(path_int VARCHAR2, depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.centerPm(java.lang.String, int) return java.lang.String';
  FUNCTION j_center_lla(path_int VARCHAR2, depth PLS_INTEGER, which PLS_INTEGER) RETURN BINARY_DOUBLE
    AS LANGUAGE JAVA NAME 'GobboDb.centerLla(java.lang.String, int, int) return double';
  FUNCTION j_path_int_to_oct(path_int VARCHAR2, depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.pathIntToOct(java.lang.String, int) return java.lang.String';
  FUNCTION j_path_oct_to_int(path_oct VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.pathOctToInt(java.lang.String) return java.lang.String';
  FUNCTION j_ancestor(path_int VARCHAR2, depth PLS_INTEGER, to_depth PLS_INTEGER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.ancestor(java.lang.String, int, int) return java.lang.String';
  FUNCTION j_js_number(x BINARY_DOUBLE) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.jsNumber(double) return java.lang.String';
  FUNCTION j_temporal_ms(temporal VARCHAR2) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.temporalMs(java.lang.String) return java.math.BigDecimal';
  FUNCTION j_canonical(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, path_oct VARCHAR2, point_value VARCHAR2,
    lat VARCHAR2, lon VARCHAR2, alt VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.canonical(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_stamp_id(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, path_oct VARCHAR2, point_value VARCHAR2,
    lat VARCHAR2, lon VARCHAR2, alt VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.stampId(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_sentence(
    depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2,
    path_oct VARCHAR2, path_int VARCHAR2, point_unit VARCHAR2, point_error VARCHAR2,
    source VARCHAR2, tense VARCHAR2, issued_at VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.sentence(java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_vector_hex(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, created_at_ms NUMBER, source VARCHAR2, fact_kind VARCHAR2, point_value VARCHAR2,
    lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, point_unit VARCHAR2,
    point_error VARCHAR2, position_error_m VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.vectorHex(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, created_at_ms NUMBER, source VARCHAR2, fact_kind VARCHAR2, point_value VARCHAR2,
    lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, point_unit VARCHAR2,
    point_error VARCHAR2, position_error_m VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.vectorJson(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';

  FUNCTION j_voxel_for_error(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, error_bits VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxelForError(double, double, double, java.lang.String) return java.lang.String';
  FUNCTION j_voxel_contains(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.voxelContains(java.lang.String, java.math.BigDecimal, java.lang.String, java.math.BigDecimal) return int';
  FUNCTION j_time_ms_from_text(time_text VARCHAR2) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.timeMsFromText(java.lang.String) return java.math.BigDecimal';
  FUNCTION j_canonical3(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.canonical3(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_stamp_id3(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.stampId3(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_fact_canonical(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2,
                            metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.factCanonical(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_fact_id(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER, assignment VARCHAR2,
                     metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.factId(java.lang.String, java.math.BigDecimal, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_format_address(path_int VARCHAR2, depth NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.formatAddress(java.lang.String, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_parse_address(address VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.parseAddress(java.lang.String) return java.lang.String';

  -- Helpers ----------------------------------------------------------------

  FUNCTION required(v BINARY_DOUBLE, name VARCHAR2) RETURN BINARY_DOUBLE IS
  BEGIN
    IF v IS NULL THEN
      raise_application_error(-20000, 'gobbo: ' || name || ' is required');
    END IF;
    RETURN v;
  END;

  -- An optional float64 for Java: its 16 hexadecimal digits, or NULL.
  FUNCTION bits(v BINARY_DOUBLE) RETURN VARCHAR2 IS
  BEGIN
    IF v IS NULL THEN
      RETURN NULL;
    END IF;
    RETURN RAWTOHEX(UTL_RAW.CAST_FROM_BINARY_DOUBLE(v));
  END;

  FUNCTION whole_depth(depth NUMBER) RETURN PLS_INTEGER IS
  BEGIN
    IF depth IS NULL OR depth <> TRUNC(depth) OR depth < 0 OR depth > 60 THEN
      raise_application_error(-20000, 'gobbo: depth must be a whole number between 0 and 60');
    END IF;
    RETURN depth;
  END;

  FUNCTION part(text VARCHAR2, n PLS_INTEGER) RETURN VARCHAR2 IS
  BEGIN
    RETURN REGEXP_SUBSTR(text, '[^|]+', 1, n);
  END;

  FUNCTION as_voxel(text VARCHAR2) RETURN gobbo_voxel_t IS
  BEGIN
    RETURN gobbo_voxel_t(part(text, 1), part(text, 2), TO_NUMBER(part(text, 3)));
  END;

  FUNCTION as_xyz(text VARCHAR2) RETURN gobbo_xyz_pm_t IS
  BEGIN
    RETURN gobbo_xyz_pm_t(TO_NUMBER(part(text, 1)), TO_NUMBER(part(text, 2)), TO_NUMBER(part(text, 3)));
  END;

  -- Public -----------------------------------------------------------------

  FUNCTION version RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN '4.0.0';
  END;

  FUNCTION lla_to_ecef_pm(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT 0)
    RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_ecef_pm(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt')));
  END;

  FUNCTION ecef_m_to_pm(v BINARY_DOUBLE) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_ecef_m_to_pm(required(v, 'the coordinate'));
  END;

  FUNCTION voxel(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt'), whole_depth(depth)));
  END;

  FUNCTION path_int(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN part(j_voxel(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt'), whole_depth(depth)), 1);
  END;

  FUNCTION path_oct(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE, depth NUMBER)
    RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN part(j_voxel(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt'), whole_depth(depth)), 2);
  END;

  FUNCTION voxel_from_ecef_pm(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, depth NUMBER)
    RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel_from_ecef_pm(x_pm, y_pm, z_pm, whole_depth(depth)));
  END;

  FUNCTION voxel_for_precision(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE,
                               precision_m BINARY_DOUBLE)
    RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel_for_precision(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt'),
                                          required(precision_m, 'precision_m')));
  END;

  FUNCTION voxel_bounds_pm(path_int VARCHAR2, depth NUMBER) RETURN gobbo_bounds_pm_t DETERMINISTIC IS
    t VARCHAR2(400) := j_bounds_pm(path_int, whole_depth(depth));
  BEGIN
    RETURN gobbo_bounds_pm_t(TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)),
                             TO_NUMBER(part(t, 4)), TO_NUMBER(part(t, 5)), TO_NUMBER(part(t, 6)));
  END;

  FUNCTION voxel_center_ecef_pm(path_int VARCHAR2, depth NUMBER) RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_center_pm(path_int, whole_depth(depth)));
  END;

  FUNCTION voxel_center_lla(path_int VARCHAR2, depth NUMBER) RETURN gobbo_lla_t DETERMINISTIC IS
    d PLS_INTEGER := whole_depth(depth);
  BEGIN
    RETURN gobbo_lla_t(j_center_lla(path_int, d, 0), j_center_lla(path_int, d, 1), j_center_lla(path_int, d, 2));
  END;

  FUNCTION voxel_ancestor(path_int VARCHAR2, depth NUMBER, to_depth NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_ancestor(path_int, whole_depth(depth), whole_depth(to_depth));
  END;

  FUNCTION path_int_to_oct(path_int VARCHAR2, depth NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_path_int_to_oct(path_int, whole_depth(depth));
  END;

  FUNCTION path_oct_to_int(path_oct VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_path_oct_to_int(path_oct);
  END;

  FUNCTION js_number(x BINARY_DOUBLE) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    IF x IS NULL THEN
      RETURN NULL;
    END IF;
    RETURN j_js_number(x);
  END;

  FUNCTION temporal_ms(temporal VARCHAR2) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_temporal_ms(temporal);
  END;

  FUNCTION stamp_canonical(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    path_oct VARCHAR2 DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_canonical(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms,
                       path_oct, point_value, bits(lat), bits(lon), bits(alt));
  END;

  FUNCTION stamp_id(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    path_oct VARCHAR2 DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_stamp_id(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms,
                      path_oct, point_value, bits(lat), bits(lon), bits(alt));
  END;

  FUNCTION stamp_sentence(
    depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2,
    path_oct VARCHAR2 DEFAULT NULL, path_int VARCHAR2 DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    source VARCHAR2 DEFAULT NULL, tense VARCHAR2 DEFAULT 'present', issued_at VARCHAR2 DEFAULT NULL)
    RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_sentence(depth, temporal, assignment, metric, point, path_oct, path_int, point_unit,
                      bits(point_error), source, tense, issued_at);
  END;

  FUNCTION stamp_vector(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, created_at_ms NUMBER,
    source VARCHAR2 DEFAULT NULL, fact_kind VARCHAR2 DEFAULT 'raw_measurement',
    point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    position_error_m BINARY_DOUBLE DEFAULT NULL)
    RETURN gobbo_vector_t DETERMINISTIC IS
    hex VARCHAR2(8192) := j_vector_hex(path_int, depth, temporal, assignment, metric, point,
                                       created_at_ms, source, fact_kind, point_value, bits(lat), bits(lon),
                                       bits(alt), point_unit, bits(point_error), bits(position_error_m));
    v gobbo_vector_t := gobbo_vector_t();
  BEGIN
    v.EXTEND(512);
    FOR i IN 1 .. 512 LOOP
      v(i) := UTL_RAW.CAST_TO_BINARY_DOUBLE(HEXTORAW(SUBSTR(hex, 16 * i - 15, 16)));
    END LOOP;
    RETURN v;
  END;

  FUNCTION stamp_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, created_at_ms NUMBER,
    source VARCHAR2 DEFAULT NULL, fact_kind VARCHAR2 DEFAULT 'raw_measurement',
    point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    point_unit VARCHAR2 DEFAULT NULL, point_error BINARY_DOUBLE DEFAULT NULL,
    position_error_m BINARY_DOUBLE DEFAULT NULL)
    RETURN CLOB DETERMINISTIC IS
    text VARCHAR2(32767) := j_vector_json(path_int, depth, temporal, assignment, metric, point,
                                          created_at_ms, source, fact_kind, point_value, bits(lat), bits(lon),
                                          bits(alt), point_unit, bits(point_error), bits(position_error_m));
  BEGIN
    RETURN TO_CLOB(text);
  END;

  FUNCTION fx_trace(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_fx_trace(lat, lon, alt);
  END;

  FUNCTION voxel_for_error(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE,
                           error_m BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel_for_error(required(lat, 'lat'), required(lon, 'lon'), required(alt, 'alt'), bits(error_m)));
  END;

  FUNCTION voxel_contains(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER)
    RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_voxel_contains(path_a, depth_a, path_b, depth_b);
  END;

  FUNCTION time_ms_from_text(time_text VARCHAR2) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_time_ms_from_text(time_text);
  END;

  FUNCTION stamp3_canonical(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_canonical3(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  END;

  FUNCTION stamp3_id(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_stamp_id3(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  END;

  -- 27 digits of time: read by stampvec:1 as femtoseconds, so index 7 is the
  -- milliseconds and index 8 is 0 for every time of this line.
  FUNCTION stamp3_vector(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_vector_t DETERMINISTIC IS
    id VARCHAR2(64) := stamp3_id(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
                                   position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error);
  BEGIN
    RETURN stamp_vector(path_int, depth, LPAD(TO_CHAR(TRUNC(temporal_ms)), 15, '0') || '000000000000',
                        assignment, metric, point, created_at_ms, source, fact_kind, point_value,
                        lat, lon, alt, NULL, point_error, position_error);
  END;

  FUNCTION stamp3_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN CLOB DETERMINISTIC IS
    id VARCHAR2(64) := stamp3_id(path_int, depth, temporal_ms, assignment, metric, point, source, created_at_ms, fact_kind,
                                   position_error, point_value, lat, lon, alt, lat_text, lon_text, alt_text, point_error);
  BEGIN
    RETURN stamp_vector_json(path_int, depth, LPAD(TO_CHAR(TRUNC(temporal_ms)), 15, '0') || '000000000000',
                             assignment, metric, point, created_at_ms, source, fact_kind, point_value,
                             lat, lon, alt, NULL, point_error, position_error);
  END;

  FUNCTION fact_canonical(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
                          assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_fact_canonical(path_int, depth, temporal_ms, assignment, metric, point);
  END;

  FUNCTION fact_id(path_int VARCHAR2, depth NUMBER, temporal_ms NUMBER,
                   assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_fact_id(path_int, depth, temporal_ms, assignment, metric, point);
  END;

  FUNCTION format_address(path_int VARCHAR2, depth NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_format_address(path_int, depth);
  END;

  FUNCTION parse_address(address VARCHAR2) RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_parse_address(address));
  END;

END gobbo;
/

-- Stop if anything above did not compile.
DECLARE
  bad VARCHAR2(4000);
BEGIN
  SELECT LISTAGG(object_type || ' ' || object_name, ', ') WITHIN GROUP (ORDER BY object_name)
    INTO bad
    FROM user_objects
   WHERE status <> 'VALID'
     AND (object_name IN ('GOBBO', 'GobboDb') OR object_name LIKE 'GOBBO\_%\_T' ESCAPE '\');
  IF bad IS NOT NULL THEN
    raise_application_error(-20001, 'gobbo: these did not compile: ' || bad);
  END IF;
END;
/

EXIT
