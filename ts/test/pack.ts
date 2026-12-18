// SPDX-License-Identifier: Apache-2.0
// Copyright Gobbo Datum Labs.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/** Load one file of the shared conformance pack (../../conformance). */
export function loadPack(name: string): unknown {
  const here = dirname(fileURLToPath(import.meta.url));
  return JSON.parse(readFileSync(join(here, "..", "..", "conformance", name), "utf8"));
}
