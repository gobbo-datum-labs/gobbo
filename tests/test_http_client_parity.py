"""Ensure Python GobboClient defines every method in scripts/sdk-http-surface.json."""

import json
import os
import unittest


class TestHttpClientParity(unittest.TestCase):
    def test_manifest_methods_exist(self) -> None:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
        manifest = os.path.join(repo_root, "scripts", "sdk-http-surface.json")
        if not os.path.isfile(manifest):
            # The TS/Python parity manifest lives in the private monorepo;
            # standalone SDK checkouts and installed wheels don't ship it.
            self.skipTest(f"parity manifest not present outside the monorepo: {manifest}")
        with open(manifest, encoding="utf-8") as f:
            surface = json.load(f)
        from gobbo.http_client import GobboClient

        for row in surface["methods"]:
            py_name = row["py"]
            self.assertTrue(
                callable(getattr(GobboClient, py_name, None)),
                msg=f"GobboClient missing {py_name}",
            )


if __name__ == "__main__":
    unittest.main()
