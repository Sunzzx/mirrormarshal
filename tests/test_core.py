import json
import tempfile
import unittest
from pathlib import Path

from mirrormarshal.core import compare_manifest, create_manifest, load_manifest, write_manifest


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_manifest_round_trip_and_stable_root_hash(self):
        tree = self.root / "source"
        tree.mkdir()
        (tree / "alpha.txt").write_text("alpha", encoding="utf-8")
        (tree / "nested").mkdir()
        (tree / "nested" / "beta.bin").write_bytes(b"\x00\xff")
        manifest = create_manifest(tree)
        output = self.root / "source.marshal.json"
        write_manifest(manifest, output)
        loaded = load_manifest(output)
        self.assertEqual(loaded["root_hash"], manifest["root_hash"])
        self.assertEqual(loaded["entries"], manifest["entries"])

    def test_compare_reports_missing_extra_and_content_changes(self):
        source = self.root / "source"
        target = self.root / "restored"
        source.mkdir()
        target.mkdir()
        (source / "kept.txt").write_text("same")
        (source / "lost.txt").write_text("must exist")
        (source / "changed.txt").write_text("original")
        (target / "kept.txt").write_text("same")
        (target / "changed.txt").write_text("modified")
        (target / "unexpected.txt").write_text("extra")
        report = compare_manifest(create_manifest(source), target)
        self.assertEqual(report["summary"], {"matched": 1, "missing": 1, "extra": 1, "changed": 1, "errors": 0})
        statuses = {item["path"]: item["status"] for item in report["differences"]}
        self.assertEqual(statuses, {"changed.txt": "changed", "lost.txt": "missing", "unexpected.txt": "extra"})

    def test_symlinks_are_compared_without_following_them(self):
        source = self.root / "source"
        target = self.root / "target"
        source.mkdir()
        target.mkdir()
        (source / "link").symlink_to("missing-target")
        (target / "link").symlink_to("missing-target")
        self.assertEqual(compare_manifest(create_manifest(source), target)["summary"]["matched"], 1)

    def test_invalid_manifest_is_rejected(self):
        path = self.root / "bad.json"
        path.write_text(json.dumps({"version": 999, "entries": {}}))
        with self.assertRaises(ValueError):
            load_manifest(path)


if __name__ == "__main__":
    unittest.main()
