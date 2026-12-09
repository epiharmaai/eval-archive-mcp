import json
from pathlib import Path
import shutil
import tempfile
import unittest

from eval_archive import Archive, ArchiveError, MAX_BYTES

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures"


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(FIXTURE, self.root, dirs_exist_ok=True)

    def test_compare_refuses_mismatched_counts_and_classifies_both_directions(self):
        view = Archive(self.root).compare("baseline", "narrow-candidate")
        changes = {r.metric:r for r in view.changes}
        self.assertEqual(view.regression_count, 2)
        self.assertEqual(changes["guard.false_accept"].status, "regressed")
        self.assertEqual(changes["guard.false_accept"].delta, .25)
        self.assertEqual(changes["multi.exact"].status, "regressed")
        self.assertEqual(changes["work.mean_search_calls"].status, "improved")
        self.assertEqual(changes["direct.exact"].status, "sample-size-changed")
        self.assertIsNone(changes["direct.exact"].delta)
        self.assertEqual(changes["work.experimental_replay"].status, "missing-baseline")
        self.assertEqual(view.noncomparable_count, 2)

    def test_dataset_mismatch_does_not_invent_deltas(self):
        view = Archive(self.root).compare("baseline", "different-suite")
        self.assertEqual(view.status, "dataset-mismatch")
        self.assertEqual(view.changes, ())

    def test_pagination_is_stable_inside_filter(self):
        archive = Archive(self.root)
        visible = archive.list(1, dataset="demo-qa-v1")
        self.assertEqual(visible.next_after, "baseline")
        rest = archive.list(1, after=visible.next_after, dataset="demo-qa-v1")
        self.assertEqual([r.run_id for r in rest.runs], ["narrow-candidate"])
        self.assertIsNone(rest.next_after)
        with self.assertRaises(ArchiveError):
            archive.list(after="different-suite", dataset="demo-qa-v1")

    def test_startup_snapshot_is_independent_of_later_disk_changes(self):
        original = Archive(self.root)
        (self.root / "baseline.json").unlink()
        self.assertEqual(original.get("baseline").run.metric_count, 4)
        with self.assertRaises(ArchiveError):
            Archive(self.root)

    def test_decoy_json_is_not_discovered_or_addressable(self):
        (self.root / "not-listed.json").write_text("never returned", encoding="utf-8")
        archive = Archive(self.root)
        self.assertEqual(len(archive.list().runs), 3)
        for run in ("not-listed", "../baseline.json", "/tmp/baseline.json"):
            with self.subTest(run=run), self.assertRaises(ArchiveError):
                archive.get(run)

    def test_manifest_rejects_parent_paths_and_symlinks(self):
        manifest = self.root / "index.json"
        payload = json.loads(manifest.read_text())
        previous = payload["runs"]["baseline"]
        payload["runs"]["baseline"] = "../outside.json"
        manifest.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ArchiveError, "basenames"):
            Archive(self.root)
        payload["runs"]["baseline"] = previous
        manifest.write_text(json.dumps(payload))
        base = self.root / previous
        base.unlink()
        try:
            base.symlink_to(FIXTURE / "baseline.json")
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaisesRegex(ArchiveError, "regular files"):
            Archive(self.root)

    def test_rejects_oversize_duplicate_nonfinite_or_zero_samples(self):
        base = self.root / "baseline.json"
        cases = [
            b" " * (MAX_BYTES + 1),
            b'{"a":1,"a":2}',
            b'{"n": NaN}',
            b'{"schema_version":1,"dataset":"x","metrics":{"x":{"value":1,"n":0}}}',
        ]
        for data in cases:
            with self.subTest(prefix=data[:60]), self.assertRaises(ArchiveError):
                base.write_bytes(data)
                Archive(self.root)


if __name__ == "__main__":
    unittest.main()
