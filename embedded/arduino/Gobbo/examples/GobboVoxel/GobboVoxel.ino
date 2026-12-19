// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.
//
// The Gobbo Voxel that holds a place, a STAMP sentence for a reading taken
// there, and its stamp_id. The same input gives the same text on every
// board and in every other Gobbo SDK.
#include <gobbo.h>

void setup() {
  Serial.begin(115200);
  delay(500);

  const double lat = 38.870996167380284, lon = -77.05597707092063, alt = 0;

  char *voxel = gobbo_voxel_path_int(lat, lon, alt, 22);
  char *octal = gobbo_voxel_path_oct(lat, lon, alt, 22);
  Serial.print("Gobbo Voxel at depth 22: ");
  Serial.println(voxel);  // 48752105195416256316

  double error = 0.5;
  char *sentence = gobbo_stamp_sentence(octal, voxel, 22, "1797562800000", "sensor:roof",
                                        "temperature", "21.4", "Cel", &error, "esp32.demo", 0, NULL);
  Serial.println(sentence);

  char *id = gobbo_stamp_id(octal, voxel, 22, 1797562800000LL, "sensor:roof", "temperature",
                            "21.4", NULL, &lat, &lon, &alt, "esp32.demo", 1797562800000LL);
  Serial.print("stamp_id: ");
  Serial.println(id);

  double place[3];
  if (gobbo_voxel_center_lla(voxel, 22, place) == 0) {
    Serial.printf("Centre of that Gobbo Voxel: %.7f, %.7f, %.1f m\n", place[0], place[1], place[2]);
  }

  gobbo_string_free(id);
  gobbo_string_free(sentence);
  gobbo_string_free(octal);
  gobbo_string_free(voxel);
}

void loop() {}
