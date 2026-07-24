#!/usr/bin/env python3
"""Validate project metadata and create nf-core-compatible sample sheets."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable


SETUP_ROOT = Path(__file__).resolve().parents[1]
PROJECT_TEMPLATE = SETUP_ROOT / "templates" / "project"
DEFAULT_CONFIG = Path("config/project.json")

SAMPLE_COLUMNS = [
    "sample",
    "run",
    "group",
    "short_reads_1",
    "short_reads_2",
    "long_reads",
    "short_reads_platform",
    "long_reads_platform",
    "subject",
    "condition",
    "batch",
    "biological_replicate",
    "technical_replicate",
]
ASSEMBLY_COLUMNS = ["sample", "fasta", "protein", "gbk", "gff", "sequence_level"]
DATABASE_COLUMNS = ["tool", "db_name", "db_params", "db_path"]
DATABASE_TYPES = {"short", "long", "short;long"}

SHORT_PLATFORMS = {
    "ILLUMINA",
    "BGISEQ",
    "LS454",
    "ION_TORRENT",
    "DNBSEQ",
    "ELEMENT",
    "ULTIMA",
    "VELA_DIAGNOSTICS",
    "GENAPSYS",
    "GENEMIND",
    "TAPESTRI",
}
LONG_PLATFORMS = {
    "OXFORD_NANOPORE",
    "OXFORD_NANOPORE_HQ",
    "PACBIO_CLR",
    "PACBIO_HIFI",
}
FASTQ_SUFFIXES = (".fastq.gz", ".fq.gz")
FASTA_SUFFIXES = (".fa", ".fasta", ".fna", ".fa.gz", ".fasta.gz", ".fna.gz")

DIRECTIONS = {
    "taxonomy-short": {
        "pipeline": "taxonomy",
        "input": "taxprofiler_short.csv",
        "description": "read-level taxonomic profiles from short reads",
    },
    "taxonomy-long": {
        "pipeline": "taxonomy",
        "input": "taxprofiler_long.csv",
        "description": "read-level taxonomic profiles from long reads",
    },
    "mag": {
        "pipeline": "mag",
        "input": "mag.csv",
        "description": "assembly, binning, MAG QC, taxonomy, and annotation",
    },
    "amr": {
        "pipeline": "function",
        "input": "funcscan.csv",
        "screen_flags": ["--run_arg_screening"],
        "description": "assembled antimicrobial-resistance gene screening",
    },
    "amp": {
        "pipeline": "function",
        "input": "funcscan.csv",
        "screen_flags": ["--run_amp_screening"],
        "description": "antimicrobial-peptide gene screening",
    },
    "bgc": {
        "pipeline": "function",
        "input": "funcscan.csv",
        "screen_flags": ["--run_bgc_screening"],
        "description": "biosynthetic gene-cluster screening",
    },
    "cazyme": {
        "pipeline": "function",
        "input": "funcscan.csv",
        "screen_flags": ["--run_cazyme_screening"],
        "description": "CAZyme and CAZyme-cluster screening",
    },
    "function-all": {
        "pipeline": "function",
        "input": "funcscan.csv",
        "screen_flags": [
            "--run_arg_screening",
            "--run_amp_screening",
            "--run_bgc_screening",
            "--run_cazyme_screening",
        ],
        "description": "all targeted nf-core/funcscan screens",
    },
    "virus": {
        "pipeline": "virus",
        "input": "viralmetagenome.csv",
        "description": "viral genome reconstruction and intra-sample variants",
    },
}


class ValidationError(Exception):
    """A user-correctable metadata or configuration error."""


def load_config(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            config = json.load(handle)
    except FileNotFoundError as exc:
        raise ValidationError(f"Configuration file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in {path}: {exc}") from exc

    required = {"schema_version", "runtime_profile", "paths", "pipelines"}
    missing = required - config.keys()
    if missing:
        raise ValidationError(
            f"{path} is missing required keys: {', '.join(sorted(missing))}"
        )
    return config


def project_path(value: str, project_root: Path) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else project_root / path


def display_project_path(path: Path, project_root: Path) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def read_csv(path: Path, required_columns: list[str]) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValidationError(f"{path} has no header")
            missing = [column for column in required_columns if column not in reader.fieldnames]
            if missing:
                raise ValidationError(
                    f"{path} is missing columns: {', '.join(missing)}"
                )
            return [
                {key: (value or "").strip() for key, value in row.items()}
                for row in reader
                if any((value or "").strip() for value in row.values())
            ]
    except FileNotFoundError as exc:
        raise ValidationError(f"CSV file not found: {path}") from exc


def check_suffix(value: str, suffixes: tuple[str, ...], label: str) -> None:
    if value and not value.lower().endswith(suffixes):
        raise ValidationError(f"{label} has an unsupported extension: {value}")


def check_path(
    value: str, label: str, check_files: bool, project_root: Path
) -> None:
    if not value or not check_files:
        return
    path = project_path(value, project_root)
    if not path.exists():
        raise ValidationError(f"{label} does not exist: {path}")


def validate_samples(
    rows: list[dict[str, str]], check_files: bool, project_root: Path = Path.cwd()
) -> None:
    seen_runs: set[tuple[str, str]] = set()

    for index, row in enumerate(rows, start=2):
        prefix = f"metadata/samples.csv row {index}"
        sample, run = row["sample"], row["run"]
        if not sample or not run:
            raise ValidationError(f"{prefix}: sample and run are required")
        run_key = (sample, run)
        if run_key in seen_runs:
            raise ValidationError(
                f"{prefix}: duplicate run '{run}' within sample '{sample}'"
            )
        seen_runs.add(run_key)

        short_1, short_2, long_reads = (
            row["short_reads_1"],
            row["short_reads_2"],
            row["long_reads"],
        )
        if not short_1 and not long_reads:
            raise ValidationError(
                f"{prefix}: provide short_reads_1, long_reads, or both"
            )
        if short_2 and not short_1:
            raise ValidationError(f"{prefix}: short_reads_2 requires short_reads_1")

        if short_1:
            platform = row["short_reads_platform"]
            if platform not in SHORT_PLATFORMS:
                raise ValidationError(
                    f"{prefix}: invalid or missing short_reads_platform '{platform}'"
                )
        if long_reads:
            platform = row["long_reads_platform"]
            if platform not in LONG_PLATFORMS:
                raise ValidationError(
                    f"{prefix}: invalid or missing long_reads_platform '{platform}'"
                )

        for column in ("short_reads_1", "short_reads_2", "long_reads"):
            value = row[column]
            check_suffix(value, FASTQ_SUFFIXES, f"{prefix} {column}")
            check_path(value, f"{prefix} {column}", check_files, project_root)



def validate_mag_compatibility(rows: list[dict[str, str]]) -> None:
    paired_states = {
        bool(row["short_reads_2"]) for row in rows if row["short_reads_1"]
    }
    if len(paired_states) > 1:
        raise ValidationError(
            "nf-core/mag requires one sample sheet to contain either paired-end "
            "or single-end short reads, not a mixture"
        )


def validate_assemblies(
    rows: list[dict[str, str]], check_files: bool, project_root: Path = Path.cwd()
) -> None:
    valid_levels = {"contig", "mag", "genome"}
    samples = Counter(row["sample"] for row in rows)
    duplicates = sorted(sample for sample, count in samples.items() if sample and count > 1)
    if duplicates:
        raise ValidationError(
            "metadata/assemblies.csv sample IDs must be unique; encode the sequence "
            f"level in the ID if needed. Duplicates: {', '.join(duplicates)}"
        )

    for index, row in enumerate(rows, start=2):
        prefix = f"metadata/assemblies.csv row {index}"
        if not row["sample"] or not row["fasta"]:
            raise ValidationError(f"{prefix}: sample and fasta are required")
        check_suffix(row["fasta"], FASTA_SUFFIXES, f"{prefix} fasta")
        check_path(row["fasta"], f"{prefix} fasta", check_files, project_root)
        for column in ("protein", "gbk", "gff"):
            check_path(row[column], f"{prefix} {column}", check_files, project_root)
        if row["sequence_level"] not in valid_levels:
            raise ValidationError(
                f"{prefix}: sequence_level must be contig, mag, or genome"
            )


def validate_databases(
    rows: list[dict[str, str]], check_files: bool, project_root: Path = Path.cwd()
) -> None:
    for index, row in enumerate(rows, start=2):
        prefix = f"metadata/taxprofiler_databases.csv row {index}"
        if not row["tool"] or not row["db_name"] or not row["db_path"]:
            raise ValidationError(f"{prefix}: tool, db_name, and db_path are required")
        db_type = row.get("db_type", "")
        if db_type and db_type not in DATABASE_TYPES:
            raise ValidationError(
                f"{prefix}: db_type must be short, long, short;long, or empty"
            )
        check_path(row["db_path"], f"{prefix} db_path", check_files, project_root)


def write_csv(path: Path, columns: list[str], rows: Iterable[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def taxprofiler_platform(platform: str) -> str:
    if platform.startswith("OXFORD_NANOPORE"):
        return "OXFORD_NANOPORE"
    if platform.startswith("PACBIO"):
        return "PACBIO_SMRT"
    return platform


def generate_sample_sheets(
    sample_rows: list[dict[str, str]],
    assembly_rows: list[dict[str, str]],
    output_dir: Path,
    project_root: Path = Path.cwd(),
) -> list[Path]:
    tax_columns = [
        "sample",
        "run_accession",
        "instrument_platform",
        "fastq_1",
        "fastq_2",
        "fasta",
    ]
    tax_short = []
    tax_long = []
    mag_rows = []
    virus_rows = []

    for row in sample_rows:
        group = row["group"] or row["sample"]
        if row["short_reads_1"]:
            tax_short.append(
                {
                    "sample": row["sample"],
                    "run_accession": row["run"],
                    "instrument_platform": row["short_reads_platform"],
                    "fastq_1": row["short_reads_1"],
                    "fastq_2": row["short_reads_2"],
                    "fasta": "",
                }
            )
            virus_rows.append(
                {
                    "sample": f"{row['sample']}__{row['run']}",
                    "group": row["sample"],
                    "fastq_1": str(
                        project_path(row["short_reads_1"], project_root).resolve()
                    ),
                    "fastq_2": (
                        str(
                            project_path(
                                row["short_reads_2"], project_root
                            ).resolve()
                        )
                        if row["short_reads_2"]
                        else ""
                    ),
                }
            )
        if row["long_reads"]:
            tax_long.append(
                {
                    "sample": row["sample"],
                    "run_accession": row["run"],
                    "instrument_platform": taxprofiler_platform(
                        row["long_reads_platform"]
                    ),
                    "fastq_1": row["long_reads"],
                    "fastq_2": "",
                    "fasta": "",
                }
            )

        mag_rows.append(
            {
                "sample": row["sample"],
                "run": row["run"],
                "group": group,
                "short_reads_1": row["short_reads_1"],
                "short_reads_2": row["short_reads_2"],
                "long_reads": row["long_reads"],
                "short_reads_platform": row["short_reads_platform"],
                "long_reads_platform": row["long_reads_platform"],
            }
        )

    func_columns = ["sample", "fasta", "protein", "gbk", "gff"]
    func_rows = [
        {column: row[column] for column in func_columns}
        for row in assembly_rows
    ]
    outputs = [
        output_dir / "taxprofiler_short.csv",
        output_dir / "taxprofiler_long.csv",
        output_dir / "mag.csv",
        output_dir / "funcscan.csv",
        output_dir / "viralmetagenome.csv",
    ]
    write_csv(outputs[0], tax_columns, tax_short)
    write_csv(outputs[1], tax_columns, tax_long)
    write_csv(
        outputs[2],
        [
            "sample",
            "run",
            "group",
            "short_reads_1",
            "short_reads_2",
            "long_reads",
            "short_reads_platform",
            "long_reads_platform",
        ],
        mag_rows,
    )
    write_csv(outputs[3], func_columns, func_rows)
    write_csv(
        outputs[4],
        ["sample", "group", "fastq_1", "fastq_2"],
        virus_rows,
    )
    return outputs


def load_project_tables(
    config: dict, project_root: Path
) -> tuple[list[dict[str, str]], ...]:
    paths = config["paths"]
    samples = read_csv(project_path(paths["samples"], project_root), SAMPLE_COLUMNS)
    assemblies = read_csv(
        project_path(paths["assemblies"], project_root), ASSEMBLY_COLUMNS
    )
    databases = read_csv(
        project_path(paths["taxprofiler_databases"], project_root), DATABASE_COLUMNS
    )
    return samples, assemblies, databases


def command_validate(
    args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    samples, assemblies, databases = load_project_tables(config, project_root)
    validate_samples(samples, args.check_files, project_root)
    validate_assemblies(assemblies, args.check_files, project_root)
    validate_databases(databases, args.check_files, project_root)
    print(
        f"Valid: {len(samples)} sequencing run(s), "
        f"{len(assemblies)} assembly input(s), "
        f"{len(databases)} taxonomic database(s)."
    )


def command_prepare(
    args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    samples, assemblies, databases = load_project_tables(config, project_root)
    validate_samples(samples, args.check_files, project_root)
    validate_assemblies(assemblies, args.check_files, project_root)
    validate_databases(databases, args.check_files, project_root)
    output_dir = project_path(config["paths"]["generated_inputs"], project_root)
    outputs = generate_sample_sheets(
        samples, assemblies, output_dir, project_root
    )
    for path in outputs:
        print(display_project_path(path, project_root))


def nextflow_executable() -> str:
    local_nextflow = SETUP_ROOT / ".tools" / "nextflow"
    if local_nextflow.is_file() and os.access(local_nextflow, os.X_OK):
        return str(local_nextflow)
    return shutil.which("nextflow") or "nextflow"


def require_direction_inputs(
    direction: str,
    sample_rows: list[dict[str, str]],
    assembly_rows: list[dict[str, str]],
    database_rows: list[dict[str, str]],
    config: dict,
) -> None:
    pipeline = DIRECTIONS[direction]["pipeline"]
    if pipeline in {"taxonomy", "mag", "virus"} and not sample_rows:
        raise ValidationError(
            f"{direction} requires rows in metadata/samples.csv"
        )
    if pipeline == "function" and not assembly_rows:
        raise ValidationError(
            f"{direction} requires contig, MAG, or genome rows in "
            "metadata/assemblies.csv"
        )
    if pipeline == "taxonomy":
        if direction == "taxonomy-short" and not any(
            row["short_reads_1"] for row in sample_rows
        ):
            raise ValidationError("taxonomy-short requires short-read FASTQ inputs")
        if direction == "taxonomy-long" and not any(
            row["long_reads"] for row in sample_rows
        ):
            raise ValidationError("taxonomy-long requires long-read FASTQ inputs")
        tools = config.get("analysis", {}).get("taxonomy", {}).get("tools", [])
        if not tools:
            raise ValidationError(
                "taxonomy requires at least one tool in "
                "config/project.json analysis.taxonomy.tools"
            )
        if not database_rows:
            raise ValidationError(
                "taxonomy requires database rows in "
                "metadata/taxprofiler_databases.csv"
            )
        database_tools = {row["tool"] for row in database_rows}
        required_database_tool = {
            "bracken": "kraken2",
        }
        missing = sorted(
            tool
            for tool in tools
            if required_database_tool.get(tool, tool) not in database_tools
        )
        if missing:
            raise ValidationError(
                "No taxprofiler database row is configured for: "
                + ", ".join(missing)
            )
    if pipeline == "virus" and not any(row["short_reads_1"] for row in sample_rows):
        raise ValidationError("virus requires short-read FASTQ inputs")


def pipeline_command(
    direction: str,
    config: dict,
    project_root: Path,
    extra_args: list[str] | None = None,
    resume: bool = False,
) -> list[str]:
    definition = DIRECTIONS[direction]
    pipeline_key = definition["pipeline"]
    pipeline = config["pipelines"][pipeline_key]
    generated = project_path(config["paths"]["generated_inputs"], project_root)
    input_path = generated / definition["input"]
    result_path = project_path(config["paths"]["results"], project_root) / direction
    work_path = project_path(config["paths"]["work"], project_root) / direction
    resource_config = project_path(
        config["paths"].get("resources_config", "config/resources.config"),
        project_root,
    )

    command = [
        nextflow_executable(),
        "run",
        pipeline["name"],
        "-r",
        pipeline["revision"],
        "-profile",
        config["runtime_profile"],
        "-c",
        str(resource_config),
        "-work-dir",
        str(work_path),
        "--input",
        str(input_path),
        "--outdir",
        str(result_path),
    ]

    analysis = config.get("analysis", {}).get(pipeline_key, {})
    if pipeline_key == "taxonomy":
        command.extend(
            [
                "--databases",
                str(
                    project_path(
                        config["paths"]["taxprofiler_databases"], project_root
                    )
                ),
            ]
        )
        command.extend(f"--run_{tool}" for tool in analysis.get("tools", []))
        if analysis.get("merge_technical_runs", True):
            command.append("--perform_runmerging")
    command.extend(definition.get("screen_flags", []))
    command.extend(str(value) for value in analysis.get("extra_args", []))
    if resume:
        command.append("-resume")
    if extra_args:
        command.extend(extra_args)
    return command


def smoke_test_command(
    pipeline_key: str, config: dict, project_root: Path, resume: bool
) -> list[str]:
    pipeline = config["pipelines"][pipeline_key]
    result_path = (
        project_path(config["paths"]["results"], project_root)
        / "smoke"
        / pipeline_key
    )
    work_path = (
        project_path(config["paths"]["work"], project_root)
        / "smoke"
        / pipeline_key
    )
    resource_config = project_path(
        config["paths"].get("resources_config", "config/resources.config"),
        project_root,
    )
    test_profile = f"test,{config['runtime_profile']}"
    command = [
        nextflow_executable(),
        "run",
        pipeline["name"],
        "-r",
        pipeline["revision"],
        "-profile",
        test_profile,
        "-c",
        str(resource_config),
        "-work-dir",
        str(work_path),
        "--outdir",
        str(result_path),
    ]
    if resume:
        command.append("-resume")
    return command


def print_command(command: list[str]) -> None:
    print(shlex.join(command))


def confirm_run(assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise ValidationError("Use --yes to execute non-interactively")
    answer = input("Run this command? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def execute(command: list[str], assume_yes: bool, project_root: Path) -> None:
    print_command(command)
    if not confirm_run(assume_yes):
        print("Cancelled.")
        return
    executable = Path(command[0])
    if not executable.exists() and shutil.which(command[0]) is None:
        raise ValidationError(
            "Nextflow is not installed. Run scripts/bootstrap_nextflow.sh first."
        )
    subprocess.run(command, cwd=project_root, check=True)


def prepare_for_direction(
    direction: str, config: dict, check_files: bool, project_root: Path
) -> tuple[list[dict[str, str]], ...]:
    samples, assemblies, databases = load_project_tables(config, project_root)
    validate_samples(samples, check_files, project_root)
    if direction == "mag":
        validate_mag_compatibility(samples)
    validate_assemblies(assemblies, check_files, project_root)
    validate_databases(databases, check_files, project_root)
    require_direction_inputs(direction, samples, assemblies, databases, config)
    generate_sample_sheets(
        samples,
        assemblies,
        project_path(config["paths"]["generated_inputs"], project_root),
        project_root,
    )
    return samples, assemblies, databases


def command_list(
    _args: argparse.Namespace, config: dict, _project_root: Path
) -> None:
    for name, definition in DIRECTIONS.items():
        pipeline = config["pipelines"][definition["pipeline"]]
        print(
            f"{name:16} {pipeline['name']}@{pipeline['revision']}  "
            f"{definition['description']}"
        )


def command_plan(
    args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    prepare_for_direction(
        args.direction, config, check_files=args.check_files, project_root=project_root
    )
    print_command(
        pipeline_command(
            args.direction,
            config,
            project_root,
            extra_args=args.extra_args,
            resume=args.resume,
        )
    )


def command_run(
    args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    prepare_for_direction(
        args.direction, config, check_files=True, project_root=project_root
    )
    command = pipeline_command(
        args.direction,
        config,
        project_root,
        extra_args=args.extra_args,
        resume=args.resume,
    )
    execute(command, args.yes, project_root)


def command_smoke_test(
    args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    execute(
        smoke_test_command(args.pipeline, config, project_root, args.resume),
        args.yes,
        project_root,
    )


def command_doctor(
    _args: argparse.Namespace, config: dict, project_root: Path
) -> None:
    java = shutil.which("java")
    docker = shutil.which("docker")
    nextflow = nextflow_executable()
    print(f"Java:     {java or 'NOT FOUND'}")
    print(f"Docker:   {docker or 'NOT FOUND'}")
    print(
        "Nextflow: "
        + (
            nextflow
            if Path(nextflow).exists() or shutil.which(nextflow)
            else "NOT FOUND (run scripts/bootstrap_nextflow.sh)"
        )
    )
    print(f"Runtime:  {config['runtime_profile']}")
    print(f"Project:  {project_root}")
    if not java:
        raise ValidationError("Java is required")
    if "docker" in config["runtime_profile"] and not docker:
        raise ValidationError("Docker is required by the selected runtime profile")


def command_init_project(args: argparse.Namespace) -> None:
    project_root = args.target.expanduser().resolve()
    if not PROJECT_TEMPLATE.is_dir():
        raise ValidationError(f"Project template not found: {PROJECT_TEMPLATE}")

    template_files = sorted(
        path for path in PROJECT_TEMPLATE.rglob("*") if path.is_file()
    )
    conflicts = [
        project_root / path.relative_to(PROJECT_TEMPLATE)
        for path in template_files
        if (project_root / path.relative_to(PROJECT_TEMPLATE)).exists()
    ]
    if conflicts:
        formatted = ", ".join(str(path) for path in conflicts)
        raise ValidationError(
            "Project initialization would overwrite existing files: " + formatted
        )

    for source in template_files:
        relative = source.relative_to(PROJECT_TEMPLATE)
        destination = project_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if relative == Path("config/project.json"):
            config = load_config(source)
            config["project_name"] = project_root.name
            with destination.open("w", encoding="utf-8") as handle:
                json.dump(config, handle, indent=2)
                handle.write("\n")
        else:
            shutil.copyfile(source, destination)

    for relative in ("inputs/generated", "results", "work", "reports"):
        (project_root / relative).mkdir(parents=True, exist_ok=True)

    print(f"Initialized project: {project_root}")
    print(
        "Raw data were not copied. Add paths to "
        f"{project_root / 'metadata' / 'samples.csv'}."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Prepare and launch pinned nf-core metagenomics analyses."
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path.cwd(),
        help="Research project root (default: current directory)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=(
            "Project configuration JSON, relative to --project-dir unless absolute "
            "(default: config/project.json)"
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init-project",
        help="Safely create project files in a separate directory",
    )
    init_parser.add_argument(
        "target",
        type=Path,
        help="New or existing project directory; existing template files are preserved",
    )
    init_parser.set_defaults(handler=command_init_project)

    validate_parser = subparsers.add_parser(
        "validate", help="Validate master metadata files"
    )
    validate_parser.add_argument(
        "--check-files",
        action="store_true",
        help="Also require all referenced local files and directories to exist",
    )
    validate_parser.set_defaults(handler=command_validate)

    prepare_parser = subparsers.add_parser(
        "prepare", help="Generate pipeline-specific sample sheets"
    )
    prepare_parser.add_argument(
        "--check-files",
        action="store_true",
        help="Also require all referenced local files and directories to exist",
    )
    prepare_parser.set_defaults(handler=command_prepare)

    subparsers.add_parser("list", help="List available research directions").set_defaults(
        handler=command_list
    )

    plan_parser = subparsers.add_parser(
        "plan", help="Validate inputs and print an exact Nextflow command"
    )
    plan_parser.add_argument("direction", choices=sorted(DIRECTIONS))
    plan_parser.add_argument("--resume", action="store_true")
    plan_parser.add_argument(
        "--check-files",
        action="store_true",
        help="Require all referenced inputs and databases to exist",
    )
    plan_parser.add_argument(
        "--extra-arg",
        dest="extra_args",
        action="append",
        default=[],
        help="Additional pipeline argument; repeat as needed (use = before --flags)",
    )
    plan_parser.set_defaults(handler=command_plan)

    run_parser = subparsers.add_parser(
        "run", help="Validate inputs, print the command, and run a direction"
    )
    run_parser.add_argument("direction", choices=sorted(DIRECTIONS))
    run_parser.add_argument("--resume", action="store_true")
    run_parser.add_argument(
        "--yes", action="store_true", help="Skip the execution confirmation prompt"
    )
    run_parser.add_argument(
        "--extra-arg",
        dest="extra_args",
        action="append",
        default=[],
        help="Additional pipeline argument; repeat as needed (use = before --flags)",
    )
    run_parser.set_defaults(handler=command_run)

    smoke_parser = subparsers.add_parser(
        "smoke-test", help="Run an nf-core pipeline's bundled test profile"
    )
    smoke_parser.add_argument(
        "pipeline", choices=sorted({"taxonomy", "mag", "function", "virus"})
    )
    smoke_parser.add_argument("--resume", action="store_true")
    smoke_parser.add_argument(
        "--yes", action="store_true", help="Skip the execution confirmation prompt"
    )
    smoke_parser.set_defaults(handler=command_smoke_test)

    subparsers.add_parser(
        "doctor", help="Check the local execution prerequisites"
    ).set_defaults(handler=command_doctor)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "init-project":
            args.handler(args)
            return 0
        project_root = args.project_dir.expanduser().resolve()
        config_path = args.config.expanduser()
        if not config_path.is_absolute():
            config_path = project_root / config_path
        config = load_config(config_path)
        args.handler(args, config, project_root)
    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"ERROR: command failed with exit code {exc.returncode}", file=sys.stderr)
        return exc.returncode or 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
