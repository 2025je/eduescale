import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "build_road_catalog.py"


class RoadCatalogCommandTests(unittest.TestCase):
    def test_creates_catalog_from_positional_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            graph = Path(directory) / "graph.tar"
            output = Path(directory) / "catalog.json"
            tile = b"example tile"
            with tarfile.open(graph, "w") as archive:
                member = tarfile.TarInfo("0/000.gph")
                member.size = len(tile)
                archive.addfile(member, io.BytesIO(tile))

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(graph), str(output)],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            catalog = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(catalog["graphSize"], graph.stat().st_size)
            self.assertEqual(catalog["tiles"][0]["path"], "0/000.gph")
            self.assertEqual(
                catalog["tiles"][0]["sha256"], hashlib.sha256(tile).hexdigest()
            )
            self.assertIn("Cataloged 1 tiles", result.stdout)
            self.assertEqual(result.stderr, "")

    def test_missing_arguments_are_rejected(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("graph", result.stderr.lower())

    def test_help_describes_the_catalog(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Create a catalog of byte ranges", result.stdout)


if __name__ == "__main__":
    unittest.main()
