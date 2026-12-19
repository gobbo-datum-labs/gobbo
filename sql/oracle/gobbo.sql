-- SPDX-License-Identifier: Apache-2.0
-- Copyright Gobbo Datum Labs.
--
-- Gobbo 9D Voxel Datum and Gobbo STAMP for Oracle Database.
--
-- Inventor: Adam Gobbo. Owner: Gobbo Datum Labs. Use of the names is governed
-- by EULA.md and TRADEMARKS.md at the root of the Gobbo SDK.
--
-- One script: a Java class that runs inside the database (Oracle JVM), the
-- SQL types of its answers and the PL/SQL package GOBBO that SQL calls. Run
-- it once in the schema that should own the functions, with SQL*Plus or SQLcl:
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
import java.util.regex.Matcher;
import java.util.regex.Pattern;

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

  // asWritten is the size line (stampvec:2): the letters are hashed exactly as
  // written. Every earlier line passes false and is unchanged.
  static void hashText(double[] vec, String field, int start, int length, String text, boolean asWritten) {
    if (text == null || text.isEmpty()) return;
    byte[] data = (asWritten ? text : textField(field, text)).getBytes(StandardCharsets.UTF_8);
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
      Double positionErrorM, boolean asWritten) {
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
    hashText(vec, "assignment", 32, 160, assignment, asWritten);
    hashText(vec, "metric", 192, 160, metric, asWritten);
    hashText(vec, "point", 352, 64, (pointValue != null && !pointValue.isEmpty()) ? pointValue : pt, asWritten);
    hashText(vec, "pointUnit", 416, 32, pointUnit, asWritten);
    hashText(vec, "source", 448, 64, source, asWritten);
    return vec;
  }

  // The 512 numbers as their float64 bit patterns: 16 hexadecimal digits each.
  public static String vectorHex(String pathInt, BigDecimal depth, String temporal, String assignment,
      String metric, String point, BigDecimal createdAtMs, String source, String factKind,
      String pointValue, String lat, String lon, String alt, String pointUnit, String pointError,
      String positionErrorM) {
    return hexOfVector(vectorOf(pathInt, depth, temporal, assignment, metric, point, createdAtMs, source,
        factKind, pointValue, opt(lat), opt(lon), opt(alt), pointUnit, opt(pointError), opt(positionErrorM),
        false));
  }

  static String hexOfVector(double[] vec) {
    StringBuilder sb = new StringBuilder(512 * 16);
    for (int i = 0; i < vec.length; i++) sb.append(bitsOf(Double.valueOf(vec[i])));
    return sb.toString();
  }

  // A float64 as the 16 hexadecimal digits of its bits; null stays null.
  static String bitsOf(Double v) {
    if (v == null) return null;
    String h = Long.toHexString(Double.doubleToRawLongBits(v.doubleValue()));
    return zeros(16 - h.length()) + h;
  }

  // The 512 numbers as a JSON array; each number reads back to the same float64.
  public static String vectorJson(String pathInt, BigDecimal depth, String temporal, String assignment,
      String metric, String point, BigDecimal createdAtMs, String source, String factKind,
      String pointValue, String lat, String lon, String alt, String pointUnit, String pointError,
      String positionErrorM) {
    return jsonOfVector(vectorOf(pathInt, depth, temporal, assignment, metric, point, createdAtMs, source,
        factKind, pointValue, opt(lat), opt(lon), opt(alt), pointUnit, opt(pointError), opt(positionErrorM),
        false));
  }

  static String jsonOfVector(double[] vec) {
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

  // ---- the size line (spec/STAMP_LINE_4.md) ---------------------------------
  // Identity epoch 4, stampv:4, factv:2 and stampvec:2. The Gobbo Voxel is the
  // stated position at the size the stated error calls for. Every cell can
  // enter as letters, and letters are hashed exactly as written. Nothing above
  // changes. Every method gives the one answer the standard defines or
  // refuses; none substitutes a default.

  static final BigInteger FS_PER_SECOND = BigInteger.TEN.pow(15);
  static final BigInteger FS_PER_MS = BigInteger.TEN.pow(12);
  static final BigInteger DAY_S = BigInteger.valueOf(86400);
  static final Pattern DECIMAL4 =
      Pattern.compile("([+-]?)(?:([0-9]+)\\.?([0-9]*)|\\.([0-9]+))(?:[eE]([+-]?[0-9]+))?");
  static final Pattern TIME4 = Pattern.compile("([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2})"
      + "(?:[T ]([0-9]{2})(?::([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]{1,15}))?)?)?(Z)?)?)?)?");

  static IllegalArgumentException refuse4(String message) {
    return new IllegalArgumentException("gobbo line 4: " + message);
  }

  // A number written as decimal text, at the 10^30 scale (section 3.1).
  static BigInteger decimalFx(String text) {
    String t = trimSpaces(text == null ? "" : text);
    Matcher m = (t.length() >= 1 && t.length() <= 64) ? DECIMAL4.matcher(t) : null;
    if (m == null || !m.matches()) throw refuse4("not a decimal number as this line reads it");
    String bare = m.group(4);
    String whole = bare != null ? "" : m.group(2);
    String frac = bare != null ? bare : m.group(3);
    String expText = m.group(5);
    BigInteger exp = expText == null ? ZERO
        : new BigInteger(expText.charAt(0) == '+' ? expText.substring(1) : expText);
    if (exp.abs().compareTo(BigInteger.valueOf(99)) > 0) {
      throw refuse4("the exponent of a decimal text must be from -99 to 99");
    }
    BigInteger unscaled = new BigInteger(whole + frac);
    int shift = exp.intValue() - frac.length() + 30;
    BigInteger magnitude = shift >= 0 ? unscaled.multiply(BigInteger.TEN.pow(shift))
        : roundDiv(unscaled, BigInteger.TEN.pow(-shift));
    return "-".equals(m.group(1)) ? magnitude.negate() : magnitude;
  }

  // The float64 nearest to fx / 10^30, ties to even, by whole numbers (3.2).
  static double float64FromFx(BigInteger fx) {
    if (fx.signum() == 0) return 0.0;
    BigInteger n = fx.abs();
    BigInteger top = ONE.shiftLeft(53);
    BigInteger low = ONE.shiftLeft(52);
    int e = n.bitLength() - FX.bitLength() - 53;
    BigInteger m = ZERO, rem = ZERO, den = ONE;
    while (true) {
      BigInteger num = e >= 0 ? n : n.shiftLeft(-e);
      den = e >= 0 ? FX.shiftLeft(e) : FX;
      BigInteger[] qr = num.divideAndRemainder(den);
      m = qr[0];
      rem = qr[1];
      if (m.compareTo(top) >= 0) e++;
      else if (m.compareTo(low) < 0) e--;
      else break;
    }
    int half = rem.shiftLeft(1).compareTo(den);
    if (half > 0 || (half == 0 && m.testBit(0))) m = m.add(ONE);
    if (m.equals(top)) {
      m = low;
      e++;
    }
    long bits = (fx.signum() < 0 ? 1L << 63 : 0L) | ((long) (e + 52 + 1023) << 52) | m.subtract(low).longValue();
    return Double.longBitsToDouble(bits);
  }

  static BigInteger radius4(double e) {
    if (!finite(e) || e <= 0.0) throw refuse4("position error must be finite and greater than 0");
    return ceilDiv(float64ToFx(e), FX_PER_PM);
  }

  // Deepest depth whose Gobbo Voxel edge is at least the width of the error (4.2).
  static int sizeDepth4(BigInteger rPm) {
    if (rPm.signum() < 1) throw refuse4("error radius must be at least one picometre");
    BigInteger width = rPm.shiftLeft(1);
    int depth = 0;
    while (depth < MAX_DEPTH && width.shiftLeft(depth + 1).compareTo(ROOT_PM) <= 0) depth++;
    return depth;
  }

  // No error stated: the position is read as exact.
  static int depth4(Double errorM) {
    return errorM == null ? MAX_DEPTH : sizeDepth4(radius4(errorM.doubleValue()));
  }

  static BigInteger[] gridNumbers4(double lat, double lon, double alt) {
    if (!finite(lat) || !finite(lon) || !finite(alt)) {
      throw refuse4("latitude, longitude and height must be finite numbers");
    }
    if (lat < -90.0 || lat > 90.0) throw refuse4("latitude must be from -90 to 90");
    if (lon < -180.0 || lon > 180.0) throw refuse4("longitude must be from -180 to 180");
    try {
      return gridOf(ecefPmOf(lat, lon, alt));
    } catch (IllegalArgumentException ex) {
      throw refuse4("the position is outside the datum");
    }
  }

  // A position given as letters: the decimal texts enter the transform as
  // whole numbers, with no float64 between. A null height is "not stated".
  static BigInteger[] gridText4(String latText, String lonText, String altText) {
    BigInteger latFx = decimalFx(latText);
    BigInteger lonFx = decimalFx(lonText);
    BigInteger altFx = altText == null ? ZERO : decimalFx(altText);
    if (latFx.abs().compareTo(BigInteger.valueOf(90).multiply(FX)) > 0) throw refuse4("latitude must be from -90 to 90");
    if (lonFx.abs().compareTo(BigInteger.valueOf(180).multiply(FX)) > 0) throw refuse4("longitude must be from -180 to 180");
    // Nothing farther than the datum edge from the ellipsoid can be inside the datum.
    if (altFx.abs().compareTo(BigInteger.valueOf(1000000000L).multiply(FX)) > 0) {
      throw refuse4("the position is outside the datum");
    }
    BigInteger[] t = trace(latFx, lonFx, altFx);
    try {
      return gridOf(new BigInteger[] {
        roundDiv(t[12], FX_PER_PM), roundDiv(t[13], FX_PER_PM), roundDiv(t[14], FX_PER_PM)
      });
    } catch (IllegalArgumentException ex) {
      throw refuse4("the position is outside the datum");
    }
  }

  static Double floatOfText4(String text) {
    return text == null ? null : Double.valueOf(float64FromFx(decimalFx(text)));
  }

  public static String decimalFxText(String text) {
    return decimalFx(text).toString();
  }

  public static double decimalFloat64(String text) {
    return float64FromFx(decimalFx(text));
  }

  public static double float64FromFxText(String fx) {
    String s = fx == null ? "" : fx;
    if (!allDigits(s.startsWith("-") ? s.substring(1) : s)) throw refuse4("fx must be a whole number");
    return float64FromFx(new BigInteger(s));
  }

  public static int sizeDepth(BigDecimal rPm) {
    BigInteger r;
    try {
      r = rPm == null ? null : rPm.toBigIntegerExact();
    } catch (ArithmeticException e) {
      r = null;
    }
    if (r == null) throw refuse4("error radius must be whole picometres");
    return sizeDepth4(r);
  }

  // altBits and errorBits null: height not stated, error not stated.
  public static String voxelForError4(double lat, double lon, String altBits, String errorBits) {
    Double alt = opt(altBits);
    BigInteger[] g = gridNumbers4(lat, lon, alt == null ? 0.0 : alt.doubleValue());
    return voxelText(g, depth4(opt(errorBits)));
  }

  public static String voxelForText(String latText, String lonText, String altText, String errorText) {
    BigInteger[] g = gridText4(latText, lonText, altText);
    return voxelText(g, depth4(floatOfText4(errorText)));
  }

  // ---- time: nested UTC cells (section 5) -----------------------------------

  static long daysInMonth(long y, long m) {
    if (m == 2) return (y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)) ? 29 : 28;
    return (m == 4 || m == 6 || m == 9 || m == 11) ? 30 : 31;
  }

  // The cell a text names: its canonical text, its level, its first instant
  // and the first instant after it, in femtoseconds from 1970-01-01T00:00:00 UTC.
  static Object[] cell4(String text) {
    Matcher m = TIME4.matcher(text == null ? "" : text);
    if (!m.matches()) throw refuse4("not a time as this line reads it");
    String[] p = new String[7];
    for (int k = 0; k < 7; k++) p[k] = m.group(k + 1);
    long y = Long.parseLong(p[0]);
    long mo = p[1] == null ? 1 : Long.parseLong(p[1]);
    long d = p[2] == null ? 1 : Long.parseLong(p[2]);
    long h = p[3] == null ? 0 : Long.parseLong(p[3]);
    long mi = p[4] == null ? 0 : Long.parseLong(p[4]);
    long sec = p[5] == null ? 0 : Long.parseLong(p[5]);
    String frac = p[6];
    if (mo < 1 || mo > 12 || d < 1 || d > daysInMonth(y, mo) || h > 23 || mi > 59 || sec > 59) {
      throw refuse4("not a time as this line reads it");
    }
    int level = 1 + (frac == null ? 0 : frac.length());
    for (int k = 1; k <= 5; k++) {
      if (p[k] != null) level++;
    }
    BigInteger dayFs = DAY_S.multiply(FS_PER_SECOND);
    BigInteger start = BigInteger.valueOf(daysFromCivil(y, mo, d)).multiply(DAY_S)
        .add(BigInteger.valueOf(h * 3600 + mi * 60 + sec)).multiply(FS_PER_SECOND);
    if (frac != null) start = start.add(new BigInteger(frac).multiply(BigInteger.TEN.pow(15 - frac.length())));
    BigInteger end;
    if (level == 1) {
      end = BigInteger.valueOf(daysFromCivil(y + 1, 1, 1)).multiply(dayFs);
    } else if (level == 2) {
      end = BigInteger.valueOf(mo == 12 ? daysFromCivil(y + 1, 1, 1) : daysFromCivil(y, mo + 1, 1)).multiply(dayFs);
    } else if (level == 3) {
      end = start.add(dayFs);
    } else if (level == 4) {
      end = start.add(BigInteger.valueOf(3600).multiply(FS_PER_SECOND));
    } else if (level == 5) {
      end = start.add(BigInteger.valueOf(60).multiply(FS_PER_SECOND));
    } else {
      end = start.add(BigInteger.TEN.pow(15 - (level - 6)));
    }
    String[] sep = {"-", "-", "T", ":", ":"};
    StringBuilder canonical = new StringBuilder(p[0]);
    for (int k = 0; k < 5; k++) {
      if (p[k + 1] != null) canonical.append(sep[k]).append(p[k + 1]);
    }
    if (frac != null) canonical.append('.').append(frac);
    return new Object[] {canonical.toString(), Integer.valueOf(level), start, end};
  }

  // canonical | level | startFs | endFs
  public static String timeCell(String text) {
    Object[] c = cell4(text);
    return c[0] + "|" + c[1] + "|" + c[2] + "|" + c[3];
  }

  // The time cell of a Unix count in a stated unit: s, ms, us, ns or fs (5.3).
  public static String timeCellFromUnix(BigDecimal countIn, String unit) {
    int n;
    if ("s".equals(unit)) n = 0;
    else if ("ms".equals(unit)) n = 3;
    else if ("us".equals(unit)) n = 6;
    else if ("ns".equals(unit)) n = 9;
    else if ("fs".equals(unit)) n = 15;
    else throw refuse4("the unit of a Unix count must be s, ms, us, ns or fs");
    BigInteger count;
    try {
      count = countIn == null ? null : countIn.toBigIntegerExact();
    } catch (ArithmeticException e) {
      count = null;
    }
    if (count == null) throw refuse4("a Unix count must be a whole number");
    BigInteger scale = BigInteger.TEN.pow(n);
    BigInteger seconds = floorDiv(count, scale);
    BigInteger frac = count.subtract(seconds.multiply(scale));
    BigInteger days = floorDiv(seconds, DAY_S);
    long sod = seconds.subtract(days.multiply(DAY_S)).longValue();
    if (days.compareTo(BigInteger.valueOf(-800000)) < 0 || days.compareTo(BigInteger.valueOf(3000000)) > 0) {
      throw refuse4("the year of a time must be from 0000 to 9999");
    }
    long[] c = civilFromDays(days.longValue());
    if (c[0] < 0 || c[0] > 9999) throw refuse4("the year of a time must be from 0000 to 9999");
    String text = pad(c[0], 4) + "-" + pad(c[1], 2) + "-" + pad(c[2], 2) + "T" + pad(sod / 3600, 2) + ":"
        + pad(sod % 3600 / 60, 2) + ":" + pad(sod % 60, 2);
    if (n > 0) {
      String f = frac.toString();
      text = text + "." + zeros(n - f.length()) + f;
    }
    return (String) cell4(text)[0];
  }

  // Whether time cell A contains time cell B (5.4): 1 or 0.
  public static int timeContains(String a, String b) {
    Object[] ca = cell4(a);
    Object[] cb = cell4(b);
    return ((BigInteger) ca[2]).compareTo((BigInteger) cb[2]) <= 0
        && ((BigInteger) cb[3]).compareTo((BigInteger) ca[3]) <= 0 ? 1 : 0;
  }

  // ---- stampv:4 and factv:2 (sections 6 and 7) ------------------------------

  // Text exactly as written (6.2): well-formed, no control character, nothing changed.
  static String text4(String field, String value) {
    if (value == null) return "";
    for (int k = 0; k < value.length(); k++) {
      char ch = value.charAt(k);
      if (ch <= 0x1F || ch == 0x7F) throw refuse4(field + " holds a control character");
      if (Character.isHighSurrogate(ch)) {
        if (k + 1 >= value.length() || !Character.isLowSurrogate(value.charAt(k + 1))) {
          throw refuse4(field + " is not well-formed text");
        }
        k++;
      } else if (Character.isLowSurrogate(ch)) {
        throw refuse4(field + " is not well-formed text");
      }
    }
    return value;
  }

  static String number4(String field, Double v) {
    if (v == null) return "";
    if (!finite(v.doubleValue())) throw refuse4(field + " must be finite");
    return jsNumber(v.doubleValue());
  }

  static void shared4(StringBuilder sb, String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point) {
    int d = depth3(depth);
    sb.append('\n').append(line("pathInt", path3(pathInt, d).toString()));
    sb.append('\n').append(line("depth", Integer.toString(d)));
    sb.append('\n').append(line("temporal", (String) cell4(temporal)[0]));
    sb.append('\n').append(line("assignment", text4("assignment", assignment)));
    sb.append('\n').append(line("metric", text4("metric", metric)));
    sb.append('\n').append(line("point", text4("point", point)));
  }

  public static String canonical4(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    boolean known = false;
    for (int i = 0; i < FACT_KINDS.length; i++) known |= FACT_KINDS[i].equals(factKind);
    if (!known) {
      throw refuse4("factKind must be one of raw_measurement, derived_measurement, estimate, label, correction");
    }
    String positionError = "not stated";
    Double pos = opt(positionErrorBits);
    if (pos != null) {
      radius4(pos.doubleValue());
      positionError = jsNumber(pos.doubleValue());
    }
    Double pe = opt(pointErrorBits);
    if (pe != null && (!finite(pe.doubleValue()) || pe.doubleValue() < 0.0)) {
      throw refuse4("pointError must be finite and 0 or greater");
    }
    StringBuilder sb = new StringBuilder("stampv:4");
    sb.append('\n').append(line("datumId", "gobbo:v1"));
    sb.append('\n').append(line("epoch", "4"));
    shared4(sb, pathInt, depth, temporal, assignment, metric, point);
    sb.append('\n').append(line("pointValue", text4("pointValue", pointValue)));
    sb.append('\n').append(line("lat", number4("lat", opt(latBits))));
    sb.append('\n').append(line("lon", number4("lon", opt(lonBits))));
    sb.append('\n').append(line("alt", number4("alt", opt(altBits))));
    sb.append('\n').append(line("latText", text4("latText", latText)));
    sb.append('\n').append(line("lonText", text4("lonText", lonText)));
    sb.append('\n').append(line("altText", text4("altText", altText)));
    sb.append('\n').append(line("positionError", positionError));
    sb.append('\n').append(line("pointError", number4("pointError", pe)));
    sb.append('\n').append(line("factKind", factKind));
    sb.append('\n').append(line("source", text4("source", source)));
    sb.append('\n').append(line("createdAt", time3("createdAt", createdAtMs)));
    return sb.toString();
  }

  public static String stampId4(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    return sha256Hex(canonical4(pathInt, depth, temporal, assignment, metric, point, source,
        createdAtMs, factKind, positionErrorBits, pointValue, latBits, lonBits, altBits, latText,
        lonText, altText, pointErrorBits));
  }

  public static String factCanonical2(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point) {
    StringBuilder sb = new StringBuilder("factv:2");
    sb.append('\n').append(line("datumId", "gobbo:v1"));
    shared4(sb, pathInt, depth, temporal, assignment, metric, point);
    return sb.toString();
  }

  public static String factId2(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point) {
    return sha256Hex(factCanonical2(pathInt, depth, temporal, assignment, metric, point));
  }

  // ---- the STAMP vector of this line: stampvec:2 (section 10) ---------------
  // The stampvec:1 vector with the time read from the time cell (indices 7, 8
  // and 27) and the letters hashed exactly as written. It refuses whatever
  // the record ID refuses.

  static double[] vector4(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    canonical4(pathInt, depth, temporal, assignment, metric, point, source, createdAtMs, factKind,
        positionErrorBits, pointValue, latBits, lonBits, altBits, latText, lonText, altText, pointErrorBits);
    Object[] cell = cell4(temporal);
    double[] v = vectorOf(pathInt, depth, "0", assignment, metric, point, createdAtMs, source, factKind,
        pointValue, opt(latBits), opt(lonBits), opt(altBits), null, opt(pointErrorBits),
        opt(positionErrorBits), true);
    BigInteger startFs = (BigInteger) cell[2];
    BigInteger startMs = floorDiv(startFs, FS_PER_MS);
    v[7] = (double) startMs.longValue();
    v[8] = (double) startFs.subtract(startMs.multiply(FS_PER_MS)).longValue();
    v[27] = ((Integer) cell[1]).intValue();
    return v;
  }

  public static String vectorHex4(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    return hexOfVector(vector4(pathInt, depth, temporal, assignment, metric, point, source, createdAtMs,
        factKind, positionErrorBits, pointValue, latBits, lonBits, altBits, latText, lonText, altText,
        pointErrorBits));
  }

  public static String vectorJson4(String pathInt, BigDecimal depth, String temporal,
      String assignment, String metric, String point, String source, BigDecimal createdAtMs,
      String factKind, String positionErrorBits, String pointValue, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String pointErrorBits) {
    return jsonOfVector(vector4(pathInt, depth, temporal, assignment, metric, point, source, createdAtMs,
        factKind, positionErrorBits, pointValue, latBits, lonBits, altBits, latText, lonText, altText,
        pointErrorBits));
  }

  // ---- comparing two Gobbo Voxels (section 11) -------------------------------

  // The centre of a Gobbo Voxel on each axis, in units of half a depth-60 edge.
  static BigInteger[] centreUnits4(BigInteger path, int depth) {
    BigInteger[] c = cellFromPath(path, depth);
    for (int axis = 0; axis < 3; axis++) {
      c[axis] = c[axis].shiftLeft(1).add(ONE).shiftLeft(MAX_DEPTH - depth);
    }
    return c;
  }

  // relation | centrePm | edgeAPm | edgeBPm. Two records in the same Gobbo
  // Voxel are at the same location. Otherwise the distance is centre to
  // centre, and each edge says how far a fact may sit from its centre.
  // Nothing else is worked out here.
  public static String compareVoxels(String pathA, BigDecimal depthA, String pathB, BigDecimal depthB) {
    int da = depth3(depthA), db = depth3(depthB);
    BigInteger a = path3(pathA, da), b = path3(pathB, db);
    boolean aHoldsB = da <= db && b.shiftRight(3 * (db - da)).equals(a);
    boolean bHoldsA = db <= da && a.shiftRight(3 * (da - db)).equals(b);
    String relation = aHoldsB && bHoldsA ? "same" : aHoldsB ? "a_holds_b" : bHoldsA ? "b_holds_a" : "apart";
    BigInteger[] ca = centreUnits4(a, da);
    BigInteger[] cb = centreUnits4(b, db);
    BigInteger squared = ZERO;
    for (int axis = 0; axis < 3; axis++) {
      BigInteger diff = cb[axis].subtract(ca[axis]);
      squared = squared.add(diff.multiply(diff));
    }
    BigInteger centre = isqrt(squared.multiply(ROOT_PM).multiply(ROOT_PM).shiftRight(122));
    return relation + "|" + centre + "|" + ROOT_PM.shiftRight(da) + "|" + ROOT_PM.shiftRight(db);
  }

  // ---- making a record (section 9) -------------------------------------------

  static String dash(String v) {
    return v == null ? "-" : v;
  }

  // pathInt | depth | temporal | lat | lon | alt | positionError | stampId |
  // factId | address. The four numbers are float64 bits; "-" is not stated.
  public static String makeRecord4(String time, String assignment, String metric, String point,
      String source, BigDecimal createdAtMs, String factKind, String latBits, String lonBits,
      String altBits, String latText, String lonText, String altText, String positionErrorBits,
      String positionErrorText, String pointErrorBits, String pointValue) {
    Double lat = opt(latBits), lon = opt(lonBits), alt = opt(altBits);
    Double stated = opt(positionErrorBits);
    boolean numbers = lat != null || lon != null || alt != null;
    boolean letters = latText != null || lonText != null || altText != null;
    if (numbers == letters) throw refuse4("the position is given as numbers or as letters, one of the two");
    if (stated != null && positionErrorText != null) {
      throw refuse4("the position error is given as a number or as letters, not both");
    }
    Double error = positionErrorText != null ? floatOfText4(positionErrorText) : stated;
    if (error != null) radius4(error.doubleValue());
    BigInteger[] g;
    if (letters) {
      if (latText == null || lonText == null) throw refuse4("latitude and longitude are both needed");
      g = gridText4(latText, lonText, altText);
      lat = floatOfText4(latText);
      lon = floatOfText4(lonText);
      alt = floatOfText4(altText);
    } else {
      if (lat == null || lon == null) throw refuse4("latitude and longitude are both needed");
      g = gridNumbers4(lat.doubleValue(), lon.doubleValue(), alt == null ? 0.0 : alt.doubleValue());
    }
    int depth = depth4(error);
    String path = pathFromGrid(g, depth).toString();
    BigDecimal d = BigDecimal.valueOf(depth);
    String cell = (String) cell4(time)[0];
    String id = stampId4(path, d, cell, assignment, metric, point, source, createdAtMs, factKind,
        bitsOf(error), pointValue, bitsOf(lat), bitsOf(lon), bitsOf(alt), latText, lonText, altText,
        pointErrorBits);
    String fact = factId2(path, d, cell, assignment, metric, point);
    return path + "|" + depth + "|" + cell + "|" + bitsOf(lat) + "|" + bitsOf(lon) + "|" + dash(bitsOf(alt))
        + "|" + dash(bitsOf(error)) + "|" + id + "|" + fact + "|" + formatAddress(path, d);
  }

  // ---- directions by whole numbers (spec/DIRECTIONS.md) ----------------------
  //
  // Lengths are whole picometres, a unit direction is three whole numbers in
  // parts of 10^30 (FX), an angle is whole picodegrees. A frame is nine
  // numbers: North x, y, z, East x, y, z, Down x, y, z.

  static final BigInteger DIR_MAX_POINT = OFFSET_PM;
  static final BigInteger DIR_MAX_LENGTH = TWO.multiply(ROOT_PM);
  static final BigInteger DIR_MAX_LENGTH_SQ = DIR_MAX_LENGTH.multiply(DIR_MAX_LENGTH);
  static final BigInteger DIR_FX2 = FX.multiply(FX);
  static final BigInteger DIR_G = FX.subtract(E2_FX);
  static final BigInteger DIR_A2 = BigInteger.valueOf(6378137L).multiply(PM_PER_M).pow(2);
  static final BigInteger DIR_DEGREE = BigInteger.TEN.pow(12);
  static final BigInteger DIR_QUARTER_TURN = BigInteger.valueOf(90).multiply(DIR_DEGREE);
  static final BigInteger DIR_HALF_TURN = BigInteger.valueOf(180).multiply(DIR_DEGREE);
  static final BigInteger DIR_FULL_TURN = BigInteger.valueOf(360).multiply(DIR_DEGREE);

  static IllegalArgumentException refuseDir(String message) {
    return new IllegalArgumentException("gobbo directions: " + message);
  }

  static IllegalArgumentException noDown() {
    return refuseDir("straight down has no one answer this close to the Earth's centre");
  }

  static BigInteger dirWhole(BigDecimal v, String name) {
    if (v == null) throw refuseDir(name + " is required");
    try {
      return v.toBigIntegerExact();
    } catch (ArithmeticException e) {
      throw refuseDir(name + " must be a whole number");
    }
  }

  static BigInteger[] dirPoint(BigDecimal x, BigDecimal y, BigDecimal z) {
    BigInteger[] p = {dirWhole(x, "the point"), dirWhole(y, "the point"), dirWhole(z, "the point")};
    for (int i = 0; i < 3; i++) {
      if (p[i].abs().compareTo(DIR_MAX_POINT) > 0) throw refuseDir("the point is outside the datum");
    }
    return p;
  }

  static BigInteger dirSumSq(BigInteger[] v) {
    return v[0].multiply(v[0]).add(v[1].multiply(v[1])).add(v[2].multiply(v[2]));
  }

  static BigInteger[] dirLengths(BigDecimal a, BigDecimal b, BigDecimal c) {
    BigInteger[] v = {dirWhole(a, "a displacement"), dirWhole(b, "a displacement"), dirWhole(c, "a displacement")};
    for (int i = 0; i < 3; i++) {
      if (v[i].abs().compareTo(DIR_MAX_LENGTH) > 0) throw refuseDir("the displacement is too long");
    }
    if (dirSumSq(v).compareTo(DIR_MAX_LENGTH_SQ) > 0) throw refuseDir("the displacement is too long");
    return v;
  }

  static boolean dirDrone(String kind) {
    if ("gobbo".equals(kind)) return false;
    if ("drone".equals(kind)) return true;
    throw refuseDir("the frame is 'gobbo' or 'drone'");
  }

  // The direction of (a, b, c) at length 10^30, each part cut toward zero (section 4).
  static BigInteger[] dirUnit(BigInteger a, BigInteger b, BigInteger c) {
    BigInteger[] v = {a, b, c};
    BigInteger m = dirSumSq(v);
    BigInteger[] out = new BigInteger[3];
    for (int i = 0; i < 3; i++) {
      BigInteger r = isqrt(v[i].multiply(v[i]).multiply(DIR_FX2).divide(m));
      out[i] = v[i].signum() < 0 ? r.negate() : r;
    }
    return out;
  }

  static BigInteger dirKTest(BigInteger c1, BigInteger c2, BigInteger k) {
    BigInteger uu = FX.add(k).pow(2);
    BigInteger vv = DIR_G.add(k).pow(2);
    return c1.multiply(vv).add(c2.multiply(uu)).subtract(DIR_A2.multiply(uu).multiply(vv));
  }

  // The whole number K that fixes straight down through the ellipsoid at the
  // point (section 3): the largest K above -G with T(K) >= 0.
  static BigInteger dirK(BigInteger[] p) {
    BigInteger p2 = p[0].multiply(p[0]).add(p[1].multiply(p[1]));
    BigInteger z2 = p[2].multiply(p[2]);
    BigInteger c1 = p2.multiply(DIR_FX2);
    BigInteger c2 = DIR_G.multiply(z2).multiply(FX);
    BigInteger k = isqrt(p2.multiply(FX).add(DIR_G.multiply(z2)).multiply(FX).divide(DIR_A2)).subtract(FX)
        .max(isqrt(c2.divide(DIR_A2)).subtract(DIR_G)).max(ONE.subtract(DIR_G));
    BigInteger t = dirKTest(c1, c2, k);
    if (t.signum() < 0) throw noDown();
    while (true) {
      BigInteger u = FX.add(k);
      BigInteger v = DIR_G.add(k);
      BigInteger step = t.multiply(u).multiply(v)
          .divide(TWO.multiply(c1.multiply(v.pow(3)).add(c2.multiply(u.pow(3)))));
      if (step.signum() <= 0) break;
      k = k.add(step);
      t = dirKTest(c1, c2, k);
    }
    BigInteger d = ONE;
    while (dirKTest(c1, c2, k.add(d)).signum() >= 0) {
      k = k.add(d);
      d = d.shiftLeft(1);
    }
    while (d.compareTo(ONE) > 0) {
      d = d.shiftRight(1);
      if (dirKTest(c1, c2, k.add(d)).signum() >= 0) k = k.add(d);
    }
    return k;
  }

  // North, East and Down at the point (sections 2 to 4).
  static BigInteger[] dirFrame(BigInteger[] p, boolean drone) {
    BigInteger x = p[0], y = p[1], z = p[2];
    if (x.signum() == 0 && y.signum() == 0) {
      if (z.signum() == 0) {
        if (drone) throw noDown();
        return new BigInteger[] {ZERO, ZERO, FX, ZERO, FX, ZERO, ZERO, ZERO, FX.negate()};
      }
      BigInteger s = z.signum() < 0 ? FX.negate() : FX;
      return new BigInteger[] {ZERO, s, ZERO, FX, ZERO, ZERO, ZERO, ZERO, s.negate()};
    }
    BigInteger wh = ONE, wv = ONE;
    if (drone) {
      BigInteger k = dirK(p);
      wh = DIR_G.add(k);
      wv = FX.add(k);
    }
    BigInteger p2 = x.multiply(x).add(y.multiply(y));
    BigInteger[] n = dirUnit(x.multiply(z).multiply(wv).negate(), y.multiply(z).multiply(wv).negate(), p2.multiply(wh));
    BigInteger[] e = dirUnit(y.negate(), x, ZERO);
    BigInteger[] d = dirUnit(x.multiply(wh).negate(), y.multiply(wh).negate(), z.multiply(wv).negate());
    return new BigInteger[] {n[0], n[1], n[2], e[0], e[1], e[2], d[0], d[1], d[2]};
  }

  static BigInteger[] dirToNed(BigInteger[] f, BigInteger[] d) {
    BigInteger[] out = new BigInteger[3];
    for (int r = 0; r < 3; r++) {
      out[r] = roundDiv(
          f[3 * r].multiply(d[0]).add(f[3 * r + 1].multiply(d[1])).add(f[3 * r + 2].multiply(d[2])), FX);
    }
    return out;
  }

  static BigInteger[] dirFromNed(BigInteger[] f, BigInteger[] v) {
    BigInteger[] out = new BigInteger[3];
    for (int i = 0; i < 3; i++) {
      out[i] = roundDiv(v[0].multiply(f[i]).add(v[1].multiply(f[3 + i])).add(v[2].multiply(f[6 + i])), FX);
    }
    return out;
  }

  // The angle whose tangent is t / 10^30, 0 <= t <= 10^30, in radians at 10^30 (section 6.1).
  static BigInteger dirAtan(BigInteger start) {
    BigInteger t = start;
    for (int i = 0; i < 3; i++) t = roundDiv(t.multiply(FX), FX.add(isqrt(DIR_FX2.add(t.multiply(t)))));
    BigInteger t2 = roundDiv(t.multiply(t), FX);
    BigInteger power = t;
    BigInteger total = t;
    for (long k = 1; ; k++) {
      power = roundDiv(power.multiply(t2), FX);
      if (power.signum() == 0) break;
      BigInteger term = roundDiv(power, BigInteger.valueOf(2 * k + 1));
      total = k % 2 == 1 ? total.subtract(term) : total.add(term);
    }
    return total.multiply(EIGHT);
  }

  // The angle of the direction (x, y) from the x axis toward the y axis, -pi to pi (section 6.2).
  static BigInteger dirAngle(BigInteger y, BigInteger x) {
    BigInteger a = y.abs();
    BigInteger b = x.abs();
    BigInteger angle = a.compareTo(b) <= 0
        ? dirAtan(roundDiv(a.multiply(FX), b))
        : HALF_PI_FX.subtract(dirAtan(roundDiv(b.multiply(FX), a)));
    if (x.signum() < 0) angle = PI_FX.subtract(angle);
    return y.signum() < 0 ? angle.negate() : angle;
  }

  // The angle of the direction (x, sqrt(y2)) from the x axis, 0 to pi (section 6.2).
  static BigInteger dirAngleRoot(BigInteger y2, BigInteger x) {
    BigInteger x2 = x.multiply(x);
    BigInteger angle = y2.compareTo(x2) <= 0
        ? dirAtan(isqrt(y2.multiply(DIR_FX2).divide(x2)))
        : HALF_PI_FX.subtract(dirAtan(isqrt(x2.multiply(DIR_FX2).divide(y2))));
    return x.signum() < 0 ? PI_FX.subtract(angle) : angle;
  }

  static BigInteger dirPdeg(BigInteger angle) {
    return roundDiv(angle.multiply(DIR_HALF_TURN), PI_FX);
  }

  // sine, cosine of an angle in picodegrees, at 10^30.
  static BigInteger[] dirSinCos(BigInteger pdeg) {
    BigInteger rad = roundDiv(pdeg.multiply(PI_FX), DIR_HALF_TURN);
    return new BigInteger[] {trig(rad, true), trig(rad, false)};
  }

  static BigInteger dirAngleIn(BigDecimal v, String name, BigInteger low, BigInteger high) {
    BigInteger a = dirWhole(v, name);
    if (a.compareTo(low) < 0 || a.compareTo(high) > 0) throw refuseDir(name + " is out of range");
    return a;
  }

  static BigInteger dirDistance(BigDecimal v) {
    BigInteger d = dirWhole(v, "distance");
    if (d.signum() < 0 || d.compareTo(DIR_MAX_LENGTH) > 0) throw refuseDir("distance is out of range");
    return d;
  }

  static BigInteger[] dirAzimuthTilt(BigInteger[] d) {
    BigInteger h2 = d[0].multiply(d[0]).add(d[1].multiply(d[1]));
    BigInteger d2 = h2.add(d[2].multiply(d[2]));
    if (d2.signum() == 0) return new BigInteger[] {ZERO, ZERO, ZERO};
    BigInteger azimuth = h2.signum() == 0 ? ZERO : dirPdeg(dirAngle(d[1], d[0].negate())).mod(DIR_FULL_TURN);
    return new BigInteger[] {azimuth, dirPdeg(dirAngleRoot(h2, d[2].negate())), isqrt(d2)};
  }

  static BigInteger[] dirFromAzimuthTilt(BigInteger azimuth, BigInteger tilt, BigInteger distance) {
    BigInteger[] a = dirSinCos(azimuth.mod(DIR_FULL_TURN));
    BigInteger[] t = dirSinCos(tilt);
    return new BigInteger[] {
      roundDiv(distance.multiply(t[0]).multiply(a[1]).negate(), DIR_FX2),
      roundDiv(distance.multiply(t[0]).multiply(a[0]), DIR_FX2),
      roundDiv(distance.multiply(t[1]).negate(), FX)
    };
  }

  static BigInteger[] dirHeadingPitch(BigInteger[] v) {
    BigInteger h2 = v[0].multiply(v[0]).add(v[1].multiply(v[1]));
    BigInteger d2 = h2.add(v[2].multiply(v[2]));
    if (d2.signum() == 0) return new BigInteger[] {ZERO, ZERO, ZERO};
    BigInteger heading = h2.signum() == 0 ? ZERO : dirPdeg(dirAngle(v[1], v[0])).mod(DIR_FULL_TURN);
    return new BigInteger[] {
      heading, DIR_QUARTER_TURN.subtract(dirPdeg(dirAngleRoot(h2, v[2].negate()))), isqrt(d2)
    };
  }

  static BigInteger[] dirFromHeadingPitch(BigInteger heading, BigInteger pitch, BigInteger distance) {
    BigInteger[] h = dirSinCos(heading.mod(DIR_FULL_TURN));
    BigInteger[] p = dirSinCos(pitch);
    return new BigInteger[] {
      roundDiv(distance.multiply(p[1]).multiply(h[1]), DIR_FX2),
      roundDiv(distance.multiply(p[1]).multiply(h[0]), DIR_FX2),
      roundDiv(distance.multiply(p[0]).negate(), FX)
    };
  }

  // altBits null: the height is not stated, the point on the ellipsoid.
  public static String pointOfPosition(double lat, double lon, String altBits) {
    Double alt = opt(altBits);
    BigInteger[] g = gridNumbers4(lat, lon, alt == null ? 0.0 : alt.doubleValue());
    return join(new BigInteger[] {g[0].subtract(OFFSET_PM), g[1].subtract(OFFSET_PM), g[2].subtract(OFFSET_PM)});
  }

  public static BigDecimal ellipsoidK(BigDecimal x, BigDecimal y, BigDecimal z) {
    return new BigDecimal(dirK(dirPoint(x, y, z)));
  }

  public static String directionFrame(BigDecimal x, BigDecimal y, BigDecimal z, String kind) {
    return join(dirFrame(dirPoint(x, y, z), dirDrone(kind)));
  }

  public static String toNed(BigDecimal x, BigDecimal y, BigDecimal z, BigDecimal dx, BigDecimal dy,
      BigDecimal dz, String kind) {
    BigInteger[] d = dirLengths(dx, dy, dz);
    return join(dirToNed(dirFrame(dirPoint(x, y, z), dirDrone(kind)), d));
  }

  public static String fromNed(BigDecimal x, BigDecimal y, BigDecimal z, BigDecimal north, BigDecimal east,
      BigDecimal down, String kind) {
    BigInteger[] v = dirLengths(north, east, down);
    return join(dirFromNed(dirFrame(dirPoint(x, y, z), dirDrone(kind)), v));
  }

  public static String azimuthTilt(BigDecimal dx, BigDecimal dy, BigDecimal dz) {
    return join(dirAzimuthTilt(dirLengths(dx, dy, dz)));
  }

  public static String fromAzimuthTilt(BigDecimal azimuth, BigDecimal tilt, BigDecimal distance) {
    BigInteger a = dirAngleIn(azimuth, "azimuth", ZERO, DIR_FULL_TURN);
    BigInteger t = dirAngleIn(tilt, "tilt", ZERO, DIR_HALF_TURN);
    return join(dirFromAzimuthTilt(a, t, dirDistance(distance)));
  }

  public static String headingPitch(BigDecimal north, BigDecimal east, BigDecimal down) {
    return join(dirHeadingPitch(dirLengths(north, east, down)));
  }

  public static String fromHeadingPitch(BigDecimal heading, BigDecimal pitch, BigDecimal distance) {
    BigInteger h = dirAngleIn(heading, "heading", ZERO, DIR_FULL_TURN);
    BigInteger p = dirAngleIn(pitch, "pitch", DIR_QUARTER_TURN.negate(), DIR_QUARTER_TURN);
    return join(dirFromHeadingPitch(h, p, dirDistance(distance)));
  }

  // azimuth | tilt
  public static String headingToGobbo(BigDecimal x, BigDecimal y, BigDecimal z, BigDecimal heading,
      BigDecimal pitch, String kind) {
    BigInteger[] f = dirFrame(dirPoint(x, y, z), dirDrone(kind));
    BigInteger h = dirAngleIn(heading, "heading", ZERO, DIR_FULL_TURN);
    BigInteger p = dirAngleIn(pitch, "pitch", DIR_QUARTER_TURN.negate(), DIR_QUARTER_TURN);
    BigInteger[] a = dirAzimuthTilt(dirFromNed(f, dirFromHeadingPitch(h, p, FX)));
    return a[0] + "|" + a[1];
  }

  // heading | pitch
  public static String gobboToHeading(BigDecimal x, BigDecimal y, BigDecimal z, BigDecimal azimuth,
      BigDecimal tilt, String kind) {
    BigInteger[] f = dirFrame(dirPoint(x, y, z), dirDrone(kind));
    BigInteger a = dirAngleIn(azimuth, "azimuth", ZERO, DIR_FULL_TURN);
    BigInteger t = dirAngleIn(tilt, "tilt", ZERO, DIR_HALF_TURN);
    BigInteger[] h = dirHeadingPitch(dirToNed(f, dirFromAzimuthTilt(a, t, FX)));
    return h[0] + "|" + h[1];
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

-- The size line (spec/STAMP_LINE_4.md).

-- One UTC time cell: the whole year, month, day, hour, minute, second or
-- decimal of a second. time_level is 1 year, 2 month, 3 day, 4 hour, 5 minute,
-- 6 second, 6 + n for n decimals of a second. start_fs is its first instant
-- and end_fs the first instant after it, in femtoseconds from
-- 1970-01-01T00:00:00 UTC.
CREATE OR REPLACE TYPE gobbo_time_cell_t FORCE AS OBJECT (
  canonical  VARCHAR2(40),
  time_level NUMBER(2),
  start_fs   NUMBER,
  end_fs     NUMBER
);
/

-- Two Gobbo Voxels side by side: the sure fact first (same, a_holds_b,
-- b_holds_a or apart), then centre to centre and the two edges, in whole
-- picometres (rounded down).
CREATE OR REPLACE TYPE gobbo_comparison_t FORCE AS OBJECT (
  relation  VARCHAR2(10),
  centre_pm NUMBER,
  edge_a_pm NUMBER,
  edge_b_pm NUMBER
);
/

-- One row of the level table (spec/LEVELS.md): the edge of the Gobbo Voxel
-- at a level in whole picometres (rounded down) and the fewest written digits
-- of a latitude or longitude that reach it. dms_unit is the smallest unit
-- that must be written in degrees, minutes and seconds (degree, minute or
-- second) and dms_decimals its decimals; dm_unit and dm_decimals are the same
-- for degrees and decimal minutes; dd_decimals is the decimals of a degree;
-- height_decimals is the decimals of a metre.
CREATE OR REPLACE TYPE gobbo_level_row_t FORCE AS OBJECT (
  voxel_level     NUMBER(2),
  edge_pm         NUMBER,
  dms_unit        VARCHAR2(6),
  dms_decimals    NUMBER(2),
  dm_unit         VARCHAR2(6),
  dm_decimals     NUMBER(2),
  dd_decimals     NUMBER(2),
  height_decimals NUMBER(2)
);
/

-- The level table: all 61 rows, level 0 first.
CREATE OR REPLACE TYPE gobbo_level_table_t FORCE AS TABLE OF gobbo_level_row_t;
/

-- One record of the size line. alt NULL: the height was not stated.
-- position_error NULL: the error was not stated.
CREATE OR REPLACE TYPE gobbo_record_t FORCE AS OBJECT (
  path_int       VARCHAR2(60),
  depth          NUMBER(2),
  temporal       VARCHAR2(40),
  lat            BINARY_DOUBLE,
  lon            BINARY_DOUBLE,
  alt            BINARY_DOUBLE,
  position_error BINARY_DOUBLE,
  stamp_id       VARCHAR2(64),   -- the record ID (stampv:4)
  fact_id        VARCHAR2(64),   -- the fact ID (factv:2)
  address        VARCHAR2(80)    -- the written address (gv1)
);
/

-- Directions by whole numbers (spec/DIRECTIONS.md). Lengths are whole
-- picometres (_pm) and angles whole picodegrees (_pdeg, 10^12 to the degree).

-- North, East and Down at a place, each a unit direction along the Earth's
-- axes in parts of 10^30.
CREATE OR REPLACE TYPE gobbo_frame_t FORCE AS OBJECT (
  north_x NUMBER, north_y NUMBER, north_z NUMBER,
  east_x  NUMBER, east_y  NUMBER, east_z  NUMBER,
  down_x  NUMBER, down_y  NUMBER, down_z  NUMBER
);
/

-- A displacement as North, East and Down.
CREATE OR REPLACE TYPE gobbo_ned_pm_t FORCE AS OBJECT (
  north_pm NUMBER, east_pm NUMBER, down_pm NUMBER
);
/

-- Gobbo Azimuth (0 up to 360 degrees) and Gobbo Tilt (0 to 180 degrees) with
-- the distance. distance_pm is NULL where only a direction was asked for.
CREATE OR REPLACE TYPE gobbo_azimuth_tilt_t FORCE AS OBJECT (
  azimuth_pdeg NUMBER, tilt_pdeg NUMBER, distance_pm NUMBER
);
/

-- Heading (0 up to 360 degrees from North toward East) and pitch (-90 to 90
-- degrees up from level) with the distance. distance_pm is NULL where only a
-- direction was asked for.
CREATE OR REPLACE TYPE gobbo_heading_pitch_t FORCE AS OBJECT (
  heading_pdeg NUMBER, pitch_pdeg NUMBER, distance_pm NUMBER
);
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

  -- The size line (spec/STAMP_LINE_4.md): identity epoch 4, stampv:4, factv:2
  -- and stampvec:2. The Gobbo Voxel is the stated position at the size the
  -- stated error calls for. NULL height: not stated (the point on the
  -- ellipsoid). NULL error: not stated (the position is read as exact, depth
  -- 60). Letters are hashed exactly as written.
  --
  -- A number written as decimal text, at the 10^30 scale; it can have more
  -- digits than a NUMBER holds, so it is text here.
  FUNCTION decimal_fx(decimal_text VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION float8_from_fx(fx VARCHAR2) RETURN BINARY_DOUBLE DETERMINISTIC;
  FUNCTION decimal_float8(decimal_text VARCHAR2) RETURN BINARY_DOUBLE DETERMINISTIC;
  -- The depth for an error radius in whole picometres.
  FUNCTION size_depth(r_pm NUMBER) RETURN NUMBER DETERMINISTIC;
  FUNCTION voxel_for_error_4(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT NULL,
                             error_m BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC;
  FUNCTION voxel_for_text(lat_text VARCHAR2, lon_text VARCHAR2, alt_text VARCHAR2 DEFAULT NULL,
                          error_text VARCHAR2 DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC;
  -- Time: nested UTC cells, as written. A Unix count needs its unit stated:
  -- s, ms, us, ns or fs. time_contains answers 1 or 0.
  FUNCTION time_cell(time_text VARCHAR2) RETURN gobbo_time_cell_t DETERMINISTIC;
  FUNCTION time_cell_from_unix(unix_count NUMBER, unit VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION time_contains(cell_a VARCHAR2, cell_b VARCHAR2) RETURN NUMBER DETERMINISTIC;
  FUNCTION stamp4_canonical(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION stamp4_id(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION fact2_canonical(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
                           assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION fact2_id(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
                    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC;
  -- The STAMP vector of a record of this line (stampvec:2).
  FUNCTION stamp4_vector(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_vector_t DETERMINISTIC;
  -- The same vector as JSON text, for TO_VECTOR(text, 512, FLOAT64).
  FUNCTION stamp4_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN CLOB DETERMINISTIC;
  -- Two Gobbo Voxels: the same location, one holding the other, or apart;
  -- then centre to centre and each edge. Nothing else is worked out.
  FUNCTION compare_voxels(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER)
    RETURN gobbo_comparison_t DETERMINISTIC;
  -- A record from what a producer states. The position is numbers (lat, lon,
  -- alt) or letters (lat_text, lon_text, alt_text), never both; the error is
  -- a number or letters, or neither when none was recorded. For a table, call
  -- it once for every value cell: metric is the column header, point the cell.
  FUNCTION make_record_4(
    time_text VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2,
    created_at_ms NUMBER, fact_kind VARCHAR2,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    position_error BINARY_DOUBLE DEFAULT NULL, position_error_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL) RETURN gobbo_record_t DETERMINISTIC;

  -- The level table (spec/LEVELS.md). level_row is the row of one level from
  -- 0 to 60; level_table is all 61 rows, for SELECT * FROM TABLE(gobbo.level_table).
  -- Whole numbers only. The level of a record comes from its stated error,
  -- never from how many digits were written.
  FUNCTION level_row(voxel_level NUMBER) RETURN gobbo_level_row_t DETERMINISTIC;
  FUNCTION level_table RETURN gobbo_level_table_t DETERMINISTIC;

  -- Directions by whole numbers (spec/DIRECTIONS.md): the G-Line, the H-Plane
  -- and the N-Line of a place, the North, East, Down a drone uses there, and
  -- the turns between them and Gobbo Azimuth and Gobbo Tilt. kind is 'gobbo'
  -- (Down is the G-Line, North is the N-Line) or 'drone' (Down is straight
  -- down through the WGS 84 ellipsoid, North is true north). A NULL is
  -- refused, except a height that is not stated.
  FUNCTION point_of_voxel(path_int VARCHAR2, depth NUMBER) RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION point_of_position(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION ellipsoid_k(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER) RETURN NUMBER DETERMINISTIC;
  FUNCTION direction_frame(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, kind VARCHAR2)
    RETURN gobbo_frame_t DETERMINISTIC;
  FUNCTION to_ned(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, dx_pm NUMBER, dy_pm NUMBER, dz_pm NUMBER,
                  kind VARCHAR2) RETURN gobbo_ned_pm_t DETERMINISTIC;
  FUNCTION from_ned(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, north_pm NUMBER, east_pm NUMBER, down_pm NUMBER,
                    kind VARCHAR2) RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION azimuth_tilt(dx_pm NUMBER, dy_pm NUMBER, dz_pm NUMBER) RETURN gobbo_azimuth_tilt_t DETERMINISTIC;
  FUNCTION from_azimuth_tilt(azimuth_pdeg NUMBER, tilt_pdeg NUMBER, distance_pm NUMBER)
    RETURN gobbo_xyz_pm_t DETERMINISTIC;
  FUNCTION heading_pitch(north_pm NUMBER, east_pm NUMBER, down_pm NUMBER)
    RETURN gobbo_heading_pitch_t DETERMINISTIC;
  FUNCTION from_heading_pitch(heading_pdeg NUMBER, pitch_pdeg NUMBER, distance_pm NUMBER)
    RETURN gobbo_ned_pm_t DETERMINISTIC;
  FUNCTION heading_to_gobbo(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, heading_pdeg NUMBER, pitch_pdeg NUMBER,
                            kind VARCHAR2) RETURN gobbo_azimuth_tilt_t DETERMINISTIC;
  FUNCTION gobbo_to_heading(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, azimuth_pdeg NUMBER, tilt_pdeg NUMBER,
                            kind VARCHAR2) RETURN gobbo_heading_pitch_t DETERMINISTIC;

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

  FUNCTION j_decimal_fx(decimal_text VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.decimalFxText(java.lang.String) return java.lang.String';
  FUNCTION j_float8_from_fx(fx VARCHAR2) RETURN BINARY_DOUBLE
    AS LANGUAGE JAVA NAME 'GobboDb.float64FromFxText(java.lang.String) return double';
  FUNCTION j_decimal_float8(decimal_text VARCHAR2) RETURN BINARY_DOUBLE
    AS LANGUAGE JAVA NAME 'GobboDb.decimalFloat64(java.lang.String) return double';
  FUNCTION j_size_depth(r_pm NUMBER) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.sizeDepth(java.math.BigDecimal) return int';
  FUNCTION j_voxel_for_error_4(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt_bits VARCHAR2, error_bits VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxelForError4(double, double, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_voxel_for_text(lat_text VARCHAR2, lon_text VARCHAR2, alt_text VARCHAR2, error_text VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.voxelForText(java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_time_cell(time_text VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.timeCell(java.lang.String) return java.lang.String';
  FUNCTION j_time_cell_from_unix(unix_count NUMBER, unit VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.timeCellFromUnix(java.math.BigDecimal, java.lang.String) return java.lang.String';
  FUNCTION j_time_contains(cell_a VARCHAR2, cell_b VARCHAR2) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.timeContains(java.lang.String, java.lang.String) return int';
  FUNCTION j_canonical4(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.canonical4(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_stamp_id4(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.stampId4(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_fact_canonical2(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2,
    metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.factCanonical2(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_fact_id2(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2,
    metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.factId2(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_vector_hex4(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.vectorHex4(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_vector_json4(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2, assignment VARCHAR2, metric VARCHAR2,
    point VARCHAR2, source VARCHAR2, created_at_ms NUMBER, fact_kind VARCHAR2, position_error VARCHAR2,
    point_value VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2, lat_text VARCHAR2, lon_text VARCHAR2,
    alt_text VARCHAR2, point_error VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.vectorJson4(java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';
  FUNCTION j_compare_voxels(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.compareVoxels(java.lang.String, java.math.BigDecimal, java.lang.String, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_make_record4(
    time_text VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2,
    created_at_ms NUMBER, fact_kind VARCHAR2, lat VARCHAR2, lon VARCHAR2, alt VARCHAR2,
    lat_text VARCHAR2, lon_text VARCHAR2, alt_text VARCHAR2, position_error VARCHAR2,
    position_error_text VARCHAR2, point_error VARCHAR2, point_value VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.makeRecord4(java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.math.BigDecimal, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String, java.lang.String) return java.lang.String';

  FUNCTION j_point_of_position(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt_bits VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.pointOfPosition(double, double, java.lang.String) return java.lang.String';
  FUNCTION j_ellipsoid_k(x NUMBER, y NUMBER, z NUMBER) RETURN NUMBER
    AS LANGUAGE JAVA NAME 'GobboDb.ellipsoidK(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal) return java.math.BigDecimal';
  FUNCTION j_direction_frame(x NUMBER, y NUMBER, z NUMBER, kind VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.directionFrame(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.lang.String) return java.lang.String';
  FUNCTION j_to_ned(x NUMBER, y NUMBER, z NUMBER, dx NUMBER, dy NUMBER, dz NUMBER, kind VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.toNed(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.lang.String) return java.lang.String';
  FUNCTION j_from_ned(x NUMBER, y NUMBER, z NUMBER, n NUMBER, e NUMBER, d NUMBER, kind VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.fromNed(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.lang.String) return java.lang.String';
  FUNCTION j_azimuth_tilt(dx NUMBER, dy NUMBER, dz NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.azimuthTilt(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_from_azimuth_tilt(azimuth NUMBER, tilt NUMBER, distance NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.fromAzimuthTilt(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_heading_pitch(n NUMBER, e NUMBER, d NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.headingPitch(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_from_heading_pitch(heading NUMBER, pitch NUMBER, distance NUMBER) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.fromHeadingPitch(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal) return java.lang.String';
  FUNCTION j_heading_to_gobbo(x NUMBER, y NUMBER, z NUMBER, heading NUMBER, pitch NUMBER, kind VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.headingToGobbo(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.lang.String) return java.lang.String';
  FUNCTION j_gobbo_to_heading(x NUMBER, y NUMBER, z NUMBER, azimuth NUMBER, tilt NUMBER, kind VARCHAR2) RETURN VARCHAR2
    AS LANGUAGE JAVA NAME 'GobboDb.gobboToHeading(java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.math.BigDecimal, java.lang.String) return java.lang.String';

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

  -- A float64 back from its 16 hexadecimal digits; '-' and NULL are "not stated".
  FUNCTION from_bits(hex VARCHAR2) RETURN BINARY_DOUBLE IS
  BEGIN
    IF hex IS NULL OR hex = '-' THEN
      RETURN NULL;
    END IF;
    RETURN UTL_RAW.CAST_TO_BINARY_DOUBLE(HEXTORAW(hex));
  END;

  FUNCTION as_vector(hex VARCHAR2) RETURN gobbo_vector_t IS
    v gobbo_vector_t := gobbo_vector_t();
  BEGIN
    v.EXTEND(512);
    FOR i IN 1 .. 512 LOOP
      v(i) := UTL_RAW.CAST_TO_BINARY_DOUBLE(HEXTORAW(SUBSTR(hex, 16 * i - 15, 16)));
    END LOOP;
    RETURN v;
  END;

  -- Public -----------------------------------------------------------------

  FUNCTION version RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN '4.1.0';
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

  -- The size line ------------------------------------------------------------

  FUNCTION decimal_fx(decimal_text VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_decimal_fx(decimal_text);
  END;

  FUNCTION float8_from_fx(fx VARCHAR2) RETURN BINARY_DOUBLE DETERMINISTIC IS
  BEGIN
    RETURN j_float8_from_fx(fx);
  END;

  FUNCTION decimal_float8(decimal_text VARCHAR2) RETURN BINARY_DOUBLE DETERMINISTIC IS
  BEGIN
    RETURN j_decimal_float8(decimal_text);
  END;

  FUNCTION size_depth(r_pm NUMBER) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_size_depth(r_pm);
  END;

  FUNCTION voxel_for_error_4(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT NULL,
                             error_m BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel_for_error_4(required(lat, 'lat'), required(lon, 'lon'), bits(alt), bits(error_m)));
  END;

  FUNCTION voxel_for_text(lat_text VARCHAR2, lon_text VARCHAR2, alt_text VARCHAR2 DEFAULT NULL,
                          error_text VARCHAR2 DEFAULT NULL) RETURN gobbo_voxel_t DETERMINISTIC IS
  BEGIN
    RETURN as_voxel(j_voxel_for_text(lat_text, lon_text, alt_text, error_text));
  END;

  FUNCTION time_cell(time_text VARCHAR2) RETURN gobbo_time_cell_t DETERMINISTIC IS
    t VARCHAR2(200) := j_time_cell(time_text);
  BEGIN
    RETURN gobbo_time_cell_t(part(t, 1), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)), TO_NUMBER(part(t, 4)));
  END;

  FUNCTION time_cell_from_unix(unix_count NUMBER, unit VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_time_cell_from_unix(unix_count, unit);
  END;

  FUNCTION time_contains(cell_a VARCHAR2, cell_b VARCHAR2) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_time_contains(cell_a, cell_b);
  END;

  FUNCTION stamp4_canonical(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_canonical4(path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  END;

  FUNCTION stamp4_id(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_stamp_id4(path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  END;

  FUNCTION fact2_canonical(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
                           assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_fact_canonical2(path_int, depth, temporal, assignment, metric, point);
  END;

  FUNCTION fact2_id(path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
                    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN j_fact_id2(path_int, depth, temporal, assignment, metric, point);
  END;

  FUNCTION stamp4_vector(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN gobbo_vector_t DETERMINISTIC IS
    hex VARCHAR2(8192) := j_vector_hex4(path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  BEGIN
    RETURN as_vector(hex);
  END;

  FUNCTION stamp4_vector_json(
    path_int VARCHAR2, depth NUMBER, temporal VARCHAR2,
    assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2, created_at_ms NUMBER,
    fact_kind VARCHAR2, position_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL) RETURN CLOB DETERMINISTIC IS
    text VARCHAR2(32767) := j_vector_json4(path_int, depth, temporal, assignment, metric, point, source, created_at_ms, fact_kind,
                        bits(position_error), point_value, bits(lat), bits(lon), bits(alt),
                        lat_text, lon_text, alt_text, bits(point_error));
  BEGIN
    RETURN TO_CLOB(text);
  END;

  FUNCTION compare_voxels(path_a VARCHAR2, depth_a NUMBER, path_b VARCHAR2, depth_b NUMBER)
    RETURN gobbo_comparison_t DETERMINISTIC IS
    t VARCHAR2(200) := j_compare_voxels(path_a, depth_a, path_b, depth_b);
  BEGIN
    RETURN gobbo_comparison_t(part(t, 1), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)), TO_NUMBER(part(t, 4)));
  END;

  FUNCTION make_record_4(
    time_text VARCHAR2, assignment VARCHAR2, metric VARCHAR2, point VARCHAR2, source VARCHAR2,
    created_at_ms NUMBER, fact_kind VARCHAR2,
    lat BINARY_DOUBLE DEFAULT NULL, lon BINARY_DOUBLE DEFAULT NULL, alt BINARY_DOUBLE DEFAULT NULL,
    lat_text VARCHAR2 DEFAULT NULL, lon_text VARCHAR2 DEFAULT NULL, alt_text VARCHAR2 DEFAULT NULL,
    position_error BINARY_DOUBLE DEFAULT NULL, position_error_text VARCHAR2 DEFAULT NULL,
    point_error BINARY_DOUBLE DEFAULT NULL, point_value VARCHAR2 DEFAULT NULL) RETURN gobbo_record_t DETERMINISTIC IS
    t VARCHAR2(600) := j_make_record4(time_text, assignment, metric, point, source, created_at_ms, fact_kind,
                                      bits(lat), bits(lon), bits(alt), lat_text, lon_text, alt_text,
                                      bits(position_error), position_error_text, bits(point_error), point_value);
  BEGIN
    RETURN gobbo_record_t(part(t, 1), TO_NUMBER(part(t, 2)), part(t, 3), from_bits(part(t, 4)),
                          from_bits(part(t, 5)), from_bits(part(t, 6)), from_bits(part(t, 7)),
                          part(t, 8), part(t, 9), part(t, 10));
  END;


  -- The level table (spec/LEVELS.md) ------------------------------------------

  -- Smallest n >= 0 with width <= unit_edges * 10^n. Every number here is a
  -- whole number of at most 37 digits, which NUMBER holds exactly.
  FUNCTION level_decimals(width NUMBER, unit_edges NUMBER) RETURN NUMBER IS
    n NUMBER := 0;
    reach NUMBER := unit_edges;
  BEGIN
    WHILE width > reach LOOP
      reach := reach * 10;
      n := n + 1;
    END LOOP;
    RETURN n;
  END;

  FUNCTION level_row(voxel_level NUMBER) RETURN gobbo_level_row_t DETERMINISTIC IS
    root CONSTANT NUMBER := 1000000000000000000000;
    degree_pm CONSTANT NUMBER := 111319490793273573;
    two_to NUMBER := 1;
    width NUMBER;
    dms_unit VARCHAR2(6) := 'degree';
    dms_decimals NUMBER := 0;
    dm_unit VARCHAR2(6) := 'degree';
    dm_decimals NUMBER := 0;
  BEGIN
    IF voxel_level IS NULL OR voxel_level <> TRUNC(voxel_level) OR voxel_level < 0 OR voxel_level > 60 THEN
      raise_application_error(-20000, 'gobbo levels: level must be a whole number from 0 to 60');
    END IF;
    FOR i IN 1 .. voxel_level LOOP
      two_to := two_to * 2;
    END LOOP;
    width := degree_pm * two_to;
    IF width > root THEN
      dm_unit := 'minute';
      dm_decimals := level_decimals(width, root * 60);
      IF width <= root * 60 THEN
        dms_unit := 'minute';
      ELSE
        dms_unit := 'second';
        dms_decimals := level_decimals(width, root * 3600);
      END IF;
    END IF;
    RETURN gobbo_level_row_t(
      voxel_level, TRUNC(root / two_to), dms_unit, dms_decimals, dm_unit, dm_decimals,
      level_decimals(width, root), level_decimals(1000000000000 * two_to, root));
  END;

  FUNCTION level_table RETURN gobbo_level_table_t DETERMINISTIC IS
    rows_out gobbo_level_table_t := gobbo_level_table_t();
  BEGIN
    FOR i IN 0 .. 60 LOOP
      rows_out.EXTEND;
      rows_out(rows_out.COUNT) := level_row(i);
    END LOOP;
    RETURN rows_out;
  END;

  -- Directions by whole numbers (spec/DIRECTIONS.md) --------------------------

  FUNCTION as_ned(text VARCHAR2) RETURN gobbo_ned_pm_t IS
  BEGIN
    RETURN gobbo_ned_pm_t(TO_NUMBER(part(text, 1)), TO_NUMBER(part(text, 2)), TO_NUMBER(part(text, 3)));
  END;

  FUNCTION point_of_voxel(path_int VARCHAR2, depth NUMBER) RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_center_pm(path_int, whole_depth(depth)));
  END;

  FUNCTION point_of_position(lat BINARY_DOUBLE, lon BINARY_DOUBLE, alt BINARY_DOUBLE DEFAULT NULL)
    RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_point_of_position(required(lat, 'lat'), required(lon, 'lon'), bits(alt)));
  END;

  FUNCTION ellipsoid_k(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER) RETURN NUMBER DETERMINISTIC IS
  BEGIN
    RETURN j_ellipsoid_k(x_pm, y_pm, z_pm);
  END;

  FUNCTION direction_frame(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, kind VARCHAR2)
    RETURN gobbo_frame_t DETERMINISTIC IS
    t VARCHAR2(400) := j_direction_frame(x_pm, y_pm, z_pm, kind);
  BEGIN
    RETURN gobbo_frame_t(
      TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)),
      TO_NUMBER(part(t, 4)), TO_NUMBER(part(t, 5)), TO_NUMBER(part(t, 6)),
      TO_NUMBER(part(t, 7)), TO_NUMBER(part(t, 8)), TO_NUMBER(part(t, 9)));
  END;

  FUNCTION to_ned(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, dx_pm NUMBER, dy_pm NUMBER, dz_pm NUMBER,
                  kind VARCHAR2) RETURN gobbo_ned_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_ned(j_to_ned(x_pm, y_pm, z_pm, dx_pm, dy_pm, dz_pm, kind));
  END;

  FUNCTION from_ned(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, north_pm NUMBER, east_pm NUMBER, down_pm NUMBER,
                    kind VARCHAR2) RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_from_ned(x_pm, y_pm, z_pm, north_pm, east_pm, down_pm, kind));
  END;

  FUNCTION azimuth_tilt(dx_pm NUMBER, dy_pm NUMBER, dz_pm NUMBER) RETURN gobbo_azimuth_tilt_t DETERMINISTIC IS
    t VARCHAR2(200) := j_azimuth_tilt(dx_pm, dy_pm, dz_pm);
  BEGIN
    RETURN gobbo_azimuth_tilt_t(TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)));
  END;

  FUNCTION from_azimuth_tilt(azimuth_pdeg NUMBER, tilt_pdeg NUMBER, distance_pm NUMBER)
    RETURN gobbo_xyz_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_xyz(j_from_azimuth_tilt(azimuth_pdeg, tilt_pdeg, distance_pm));
  END;

  FUNCTION heading_pitch(north_pm NUMBER, east_pm NUMBER, down_pm NUMBER)
    RETURN gobbo_heading_pitch_t DETERMINISTIC IS
    t VARCHAR2(200) := j_heading_pitch(north_pm, east_pm, down_pm);
  BEGIN
    RETURN gobbo_heading_pitch_t(TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), TO_NUMBER(part(t, 3)));
  END;

  FUNCTION from_heading_pitch(heading_pdeg NUMBER, pitch_pdeg NUMBER, distance_pm NUMBER)
    RETURN gobbo_ned_pm_t DETERMINISTIC IS
  BEGIN
    RETURN as_ned(j_from_heading_pitch(heading_pdeg, pitch_pdeg, distance_pm));
  END;

  FUNCTION heading_to_gobbo(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, heading_pdeg NUMBER, pitch_pdeg NUMBER,
                            kind VARCHAR2) RETURN gobbo_azimuth_tilt_t DETERMINISTIC IS
    t VARCHAR2(200) := j_heading_to_gobbo(x_pm, y_pm, z_pm, heading_pdeg, pitch_pdeg, kind);
  BEGIN
    RETURN gobbo_azimuth_tilt_t(TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), NULL);
  END;

  FUNCTION gobbo_to_heading(x_pm NUMBER, y_pm NUMBER, z_pm NUMBER, azimuth_pdeg NUMBER, tilt_pdeg NUMBER,
                            kind VARCHAR2) RETURN gobbo_heading_pitch_t DETERMINISTIC IS
    t VARCHAR2(200) := j_gobbo_to_heading(x_pm, y_pm, z_pm, azimuth_pdeg, tilt_pdeg, kind);
  BEGIN
    RETURN gobbo_heading_pitch_t(TO_NUMBER(part(t, 1)), TO_NUMBER(part(t, 2)), NULL);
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
