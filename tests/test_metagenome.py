import csv
import importlib.util
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "bin" / "metagenome.py"
SPEC = importlib.util.spec_from_file_location("metagenome", MODULE_PATH)
metagenome = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(metagenome)


class MetadataTests(unittest.TestCase):
    def sample_row(self):
        return {
            "sample": "sample_1",
            "run": "lane_1",
            "group": "",
            "short_reads_1": "data/sample_1_R1.fastq.gz",
            "short_reads_2": "data/sample_1_R2.fastq.gz",
            "long_reads": "",
            "short_reads_platform": "ILLUMINA",
            "long_reads_platform": "",
            "subject": "subject_1",
            "condition": "control",
            "batch": "batch_1",
            "biological_replicate": "1",
            "technical_replicate": "1",
        }

    def test_duplicate_technical_runs_are_rejected(self):
        row = self.sample_row()
        with self.assertRaisesRegex(metagenome.ValidationError, "duplicate run"):
            metagenome.validate_samples([row, row.copy()], check_files=False)

    def test_mixed_single_and_paired_reads_are_rejected_for_mag(self):
        paired = self.sample_row()
        single = self.sample_row()
        single["sample"] = "sample_2"
        single["short_reads_2"] = ""
        with self.assertRaisesRegex(metagenome.ValidationError, "either paired-end"):
            metagenome.validate_mag_compatibility([paired, single])

    def test_mixed_single_and_paired_reads_are_valid_for_other_directions(self):
        paired = self.sample_row()
        single = self.sample_row()
        single["sample"] = "sample_2"
        single["short_reads_2"] = ""
        metagenome.validate_samples([paired, single], check_files=False)

    def test_prepare_separates_short_and_long_taxprofiler_inputs(self):
        hybrid = self.sample_row()
        hybrid["long_reads"] = "data/sample_1.fastq.gz"
        hybrid["long_reads_platform"] = "OXFORD_NANOPORE_HQ"
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            paths = metagenome.generate_sample_sheets([hybrid], [], output)

            with paths[0].open(newline="", encoding="utf-8") as handle:
                short_rows = list(csv.DictReader(handle))
            with paths[1].open(newline="", encoding="utf-8") as handle:
                long_rows = list(csv.DictReader(handle))

            self.assertEqual(short_rows[0]["instrument_platform"], "ILLUMINA")
            self.assertEqual(
                long_rows[0]["instrument_platform"], "OXFORD_NANOPORE"
            )
            self.assertEqual(long_rows[0]["fastq_1"], hybrid["long_reads"])

    def test_blank_group_defaults_to_sample_for_mag(self):
        row = self.sample_row()
        with tempfile.TemporaryDirectory() as temporary:
            paths = metagenome.generate_sample_sheets([row], [], Path(temporary))
            with paths[2].open(newline="", encoding="utf-8") as handle:
                mag_rows = list(csv.DictReader(handle))
            self.assertEqual(mag_rows[0]["group"], row["sample"])

    def test_amr_command_is_pinned_and_activates_arg_screening(self):
        config = {
            "runtime_profile": "docker,workstation",
            "paths": {
                "generated_inputs": "inputs/generated",
                "results": "results",
                "work": "work",
                "taxprofiler_databases": "metadata/taxprofiler_databases.csv",
            },
            "analysis": {"function": {"extra_args": []}},
            "pipelines": {
                "function": {"name": "nf-core/funcscan", "revision": "4.0.0"}
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            project_root = Path(temporary)
            command = metagenome.pipeline_command("amr", config, project_root)
        self.assertIn("nf-core/funcscan", command)
        self.assertIn("4.0.0", command)
        self.assertIn("--run_arg_screening", command)
        self.assertIn(str(project_root / "results" / "amr"), command)

    def test_taxonomy_requires_explicit_tool_selection(self):
        config = {"analysis": {"taxonomy": {"tools": []}}}
        with self.assertRaisesRegex(metagenome.ValidationError, "at least one tool"):
            metagenome.require_direction_inputs(
                "taxonomy-short",
                [self.sample_row()],
                [],
                [{"tool": "kraken2"}],
                config,
            )

    def test_long_read_taxonomy_requires_long_reads(self):
        config = {"analysis": {"taxonomy": {"tools": ["kraken2"]}}}
        with self.assertRaisesRegex(metagenome.ValidationError, "long-read"):
            metagenome.require_direction_inputs(
                "taxonomy-long",
                [self.sample_row()],
                [],
                [{"tool": "kraken2"}],
                config,
            )

    def test_smoke_test_uses_configured_runtime(self):
        config = {
            "runtime_profile": "apptainer,slurm",
            "paths": {"results": "results", "work": "work"},
            "pipelines": {
                "mag": {"name": "nf-core/mag", "revision": "5.4.2"}
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            command = metagenome.smoke_test_command(
                "mag", config, Path(temporary), resume=False
            )
        profile_index = command.index("-profile") + 1
        self.assertEqual(command[profile_index], "test,apptainer,slurm")

    def test_init_project_creates_only_project_scaffolding(self):
        with tempfile.TemporaryDirectory() as temporary:
            project_root = Path(temporary) / "study-alpha"
            metagenome.command_init_project(Namespace(target=project_root))

            config_path = project_root / "config" / "project.json"
            self.assertTrue(config_path.is_file())
            with config_path.open(encoding="utf-8") as handle:
                config = json.load(handle)
            self.assertEqual(config["project_name"], "study-alpha")
            samples_path = project_root / "metadata" / "samples.csv"
            databases_path = (
                project_root / "metadata" / "taxprofiler_databases.csv"
            )
            self.assertTrue(samples_path.is_file())
            with databases_path.open(newline="", encoding="utf-8") as handle:
                database_header = next(csv.reader(handle))
            self.assertIn("db_type", database_header)
            self.assertFalse((project_root / "data").exists())

    def test_init_project_preserves_existing_template_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            project_root = Path(temporary)
            config_dir = project_root / "config"
            config_dir.mkdir()
            existing = config_dir / "project.json"
            existing.write_text("keep me\n", encoding="utf-8")

            with self.assertRaisesRegex(
                metagenome.ValidationError, "would overwrite"
            ):
                metagenome.command_init_project(Namespace(target=project_root))
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep me\n")

    def test_database_type_is_optional_for_existing_projects(self):
        row = {
            "tool": "kraken2",
            "db_name": "standard",
            "db_params": "",
            "db_path": "/database/kraken2",
        }
        metagenome.validate_databases([row], check_files=False)

    def test_invalid_database_type_is_rejected(self):
        row = {
            "tool": "kraken2",
            "db_name": "standard",
            "db_params": "",
            "db_type": "paired",
            "db_path": "/database/kraken2",
        }
        with self.assertRaisesRegex(metagenome.ValidationError, "db_type"):
            metagenome.validate_databases([row], check_files=False)


if __name__ == "__main__":
    unittest.main()
