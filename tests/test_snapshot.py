import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "snapshot_project.py"
SPEC = importlib.util.spec_from_file_location("snapshot_project", MODULE_PATH)
snapshot_project = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(snapshot_project)


class SnapshotTests(unittest.TestCase):
    def test_sha256_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "small.txt"
            path.write_bytes(b"metagenome\n")
            expected = hashlib.sha256(b"metagenome\n").hexdigest()
            self.assertEqual(snapshot_project.sha256_file(path), expected)

    def test_snapshot_explicitly_excludes_raw_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            project_root = Path(temporary)
            (project_root / "config").mkdir()
            (project_root / "metadata").mkdir()
            config = {
                "paths": {
                    "resources_config": "config/resources.config",
                    "samples": "metadata/samples.csv",
                    "assemblies": "metadata/assemblies.csv",
                    "taxprofiler_databases": "metadata/databases.csv",
                    "generated_inputs": "inputs/generated",
                    "results": "results",
                }
            }
            (project_root / "config" / "project.json").write_text(
                json.dumps(config), encoding="utf-8"
            )
            snapshot = snapshot_project.build_snapshot(project_root, config)
            self.assertIn("Raw sequence files", snapshot["scope_note"])
            self.assertIn("project_files", snapshot)
            self.assertIn("nfcore_result_provenance", snapshot)
            self.assertEqual(snapshot["project_root"], str(project_root))


if __name__ == "__main__":
    unittest.main()
