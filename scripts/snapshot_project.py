#!/usr/bin/env python3
"""Capture small project and nf-core provenance files without reading raw data."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


SETUP_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("reports/project_snapshot.json")
TRACKED_PATTERNS = (
    "pipeline_info/params.json",
    "pipeline_info/software_versions.yml",
    "pipeline_info/software_versions.yaml",
    "pipeline_info/execution_trace*.txt",
    "pipeline_info/execution_report*.html",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command_version(command: list[str], project_root: Path) -> str | None:
    if shutil.which(command[0]) is None and not Path(command[0]).exists():
        return None
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            cwd=project_root,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    output = (result.stdout + result.stderr).strip().splitlines()
    return output[0] if output else None


def load_config(project_root: Path, config_path: Path) -> dict:
    path = config_path if config_path.is_absolute() else project_root / config_path
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def resolve_project_path(project_root: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else project_root / path


def small_project_files(project_root: Path, config: dict) -> list[Path]:
    paths = config["paths"]
    candidates = [
        project_root / "config" / "project.json",
        resolve_project_path(
            project_root,
            paths.get("resources_config", "config/resources.config"),
        ),
        resolve_project_path(project_root, paths["samples"]),
        resolve_project_path(project_root, paths["assemblies"]),
        resolve_project_path(project_root, paths["taxprofiler_databases"]),
    ]
    generated = sorted(
        resolve_project_path(project_root, paths["generated_inputs"]).glob("*.csv")
    )
    return [path for path in candidates + generated if path.is_file()]


def result_provenance_files(project_root: Path, config: dict) -> list[Path]:
    results = resolve_project_path(project_root, config["paths"]["results"])
    if not results.exists():
        return []
    found: set[Path] = set()
    for pattern in TRACKED_PATTERNS:
        found.update(results.rglob(pattern))
    return sorted(path for path in found if path.is_file())


def file_record(path: Path, project_root: Path) -> dict[str, str | int]:
    try:
        displayed_path = path.relative_to(project_root)
    except ValueError:
        displayed_path = path
    return {
        "path": str(displayed_path),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def build_snapshot(project_root: Path, config: dict) -> dict:
    local_nextflow = SETUP_ROOT / ".tools" / "nextflow"
    nextflow = str(local_nextflow) if local_nextflow.exists() else "nextflow"
    return {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope_note": "Raw sequence files and database contents are not read or hashed.",
        "project_root": str(project_root),
        "tools": {
            "python": command_version(["python3", "--version"], project_root),
            "java": command_version(["java", "--version"], project_root),
            "docker": command_version(["docker", "--version"], project_root),
            "nextflow": command_version([nextflow, "-version"], project_root),
        },
        "project_files": [
            file_record(path, project_root)
            for path in small_project_files(project_root, config)
        ],
        "nfcore_result_provenance": [
            file_record(path, project_root)
            for path in result_provenance_files(project_root, config)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path.cwd(),
        help="Research project root (default: current directory)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/project.json"),
        help="Project JSON, relative to --project-dir unless absolute",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    project_root = args.project_dir.expanduser().resolve()
    config = load_config(project_root, args.config.expanduser())
    output = (
        args.output
        if args.output.is_absolute()
        else project_root / args.output
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        json.dump(build_snapshot(project_root, config), handle, indent=2)
        handle.write("\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
