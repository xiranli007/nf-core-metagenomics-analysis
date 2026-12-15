# nf-core metagenomics analysis setup

This repository is a reusable launcher for reproducible shotgun metagenomics.
It is intentionally separate from individual research projects. Each project
owns its metadata, configuration, generated sample sheets, results, and
Nextflow work directory; this setup owns the validator, templates, pinned
nf-core interfaces, and optional local Nextflow installation.

## Workflow architecture

```mermaid
flowchart TD
    A[Study metadata and sequencing inputs] --> B[Project configuration]
    B --> C[Python launcher: validate and prepare]
    C --> D[Inspect execution plan]
    D --> E[Nextflow and pinned nf-core pipelines]
    E --> F[Taxonomic profiling]
    E --> G[Genome-resolved metagenomics]
    E --> H[Functional screening]
    E --> I[Viral metagenomics]
    F --> J[Project-specific results]
    G --> J
    H --> J
    I --> J
```

This repository provides the project initialization, validation, sample-sheet
generation and execution interface. The underlying bioinformatics pipelines
are developed and maintained by the [nf-core community](https://nf-co.re/).
The analytical branches are selected according to study requirements; they are
not all executed as one mandatory sequence.

## Research directions

| Direction | nf-core pipeline | Primary question |
|---|---|---|
| `taxonomy-short` / `taxonomy-long` | `taxprofiler` 2.0.1 | Which taxa are present, and at what read-level abundance? |
| `mag` | `mag` 5.4.2 | What can be assembled, binned, quality-checked, and classified as MAGs? |
| `amr` | `funcscan` 4.0.0 | Which antimicrobial-resistance genes occur on assembled sequences? |
| `amp`, `bgc`, `cazyme`, `function-all` | `funcscan` 4.0.0 | Which targeted peptide, natural-product, or CAZyme features occur? |
| `virus` | `viralmetagenome` 1.1.3 | Which viral genomes and intra-sample variants can be reconstructed? |

Pipeline revisions are pinned so reruns do not silently change behavior. The
official pipeline documentation is linked in
[docs/ANALYSIS_GUIDE.md](docs/ANALYSIS_GUIDE.md).

## Start here

1. Read [docs/ANALYSIS_GUIDE.md](docs/ANALYSIS_GUIDE.md).
2. Open the [pipeline-specific instruction index](docs/pipelines/README.md).
3. For parameter selection and embedded-tool options, read
   [docs/PARAMETERS_AND_TOOL_ARGUMENTS.md](docs/PARAMETERS_AND_TOOL_ARGUMENTS.md).
4. For containers, smoke tests, or clusters, read
   [docs/RUNNING_ENVIRONMENTS.md](docs/RUNNING_ENVIRONMENTS.md).
5. Define two independent locations and initialize a study:

   ```bash
   export PIPELINE_DIR=/path/to/nf-microbiome-analysis
   export PROJECT_DIR=/path/to/studies/study-alpha
   python3 "$PIPELINE_DIR/bin/metagenome.py" init-project "$PROJECT_DIR"
   ```

6. Fill `$PROJECT_DIR/metadata/samples.csv`. Raw FASTQ files may remain in any
   readable data folder; reference them with absolute paths when practical.
7. Install Nextflow in the reusable setup if needed:

   ```bash
   "$PIPELINE_DIR/scripts/bootstrap_nextflow.sh"
   ```

8. Validate and generate pipeline inputs:

   ```bash
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" doctor
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
   ```

9. Inspect, then run, a selected direction:

   ```bash
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan taxonomy-short --check-files
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run taxonomy-short
   ```

The launcher always prints the complete command before executing it. Relative
paths in project JSON and CSV files resolve from `PROJECT_DIR`, regardless of
the current shell directory. Raw data and databases are only referenced and
are never copied, rewritten, or deleted.

## Separated layout

```text
nf-microbiome-analysis/           reusable setup; shared by many studies
├── bin/metagenome.py             validator, sheet builder, launcher
├── templates/project/            files copied by init-project
├── scripts/                      Nextflow bootstrap and snapshot utility
├── hpc/                          generic scheduler wrapper
└── tests/                        dependency-free unit tests

study-alpha/                      one independently movable research project
├── config/project.json           versions, tools, parameters, path choices
├── config/resources.config       workstation/HPC execution limits
├── metadata/                     reads, assemblies, and database inventories
├── inputs/generated/             generated nf-core sample sheets
├── results/                      durable pipeline outputs
├── work/                         resumable Nextflow task state
└── reports/                      provenance snapshot

/data/sequencing/...              raw reads; outside both directories
/shared/databases/...             reference databases; outside both directories
```

Run `init-project` once for every study. It can initialize an existing
data-containing folder, but it refuses to overwrite any project file it would
create.

## Verification

Run all local checks with:

```bash
make test
make PROJECT_DIR="$PROJECT_DIR" validate
```

The nf-core test profiles download pipeline code and containers, so run them
separately after Nextflow is installed and Docker is running:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" smoke-test mag
```
