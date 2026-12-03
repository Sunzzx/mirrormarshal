import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from mirrormarshal.core import create_manifest, write_manifest


class CommandLineTests(unittest.TestCase):
    def test_compare_exit_codes_distinguish_match_and_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "original"
            restored = root / "restored"
            original.mkdir()
            restored.mkdir()
            (original / "data.txt").write_text("consistent")
            (restored / "data.txt").write_text("consistent")
            manifest = root / "baseline.json"
            write_manifest(create_manifest(original), manifest)
            command = ["mirrormarshal", "compare", str(manifest), str(restored)]
            self.assertEqual(subprocess.run(command, check=False).returncode, 0)
            (restored / "data.txt").write_text("corrupted")
            result = subprocess.run(command, text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("changed data.txt", result.stdout)

    def test_tampered_manifest_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            tree = root / "tree"
            tree.mkdir()
            (tree / "data.txt").write_text("trusted")
            manifest = create_manifest(tree)
            manifest["root_hash"] = "0" * 64
            path = root / "bad.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            result = subprocess.run(["mirrormarshal", "compare", str(path), str(tree)], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn("root hash does not match", result.stderr)


if __name__ == "__main__":
    unittest.main()
