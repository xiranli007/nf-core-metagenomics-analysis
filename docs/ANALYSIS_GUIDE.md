# End-to-end analysis guide

The setup assumes shotgun metagenomic reads. It supports Illumina-like short
reads, long reads, and hybrid short/long-read MAG assembly. Amplicon data such
as 16S rRNA sequencing require a different workflow and should not be entered
in this project.

The pipeline interfaces and pinned releases were checked on 2026-07-23:

- [nf-core/taxprofiler 2.0.1](https://nf-co.re/taxprofiler/2.0.1/)
- [nf-core/mag 5.4.2](https://nf-co.re/mag/5.4.2/)
- [nf-core/funcscan 4.0.0](https://nf-co.re/funcscan/4.0.0/)
- [nf-core/viralmetagenome 1.1.3](https://nf-co.re/viralmetagenome/1.1.3/)

Detailed repository-specific instructions:

- [nf-core/taxprofiler](pipelines/TAXPROFILER.md)
- [nf-core/mag](pipelines/MAG.md)
- [nf-core/funcscan](pipelines/FUNCSCAN.md)
- [Changing pipeline parameters and embedded-tool arguments](PARAMETERS_AND_TOOL_ARGUMENTS.md)
- [Smoke tests, containers, and HPC operation](RUNNING_ENVIRONMENTS.md)

## 1. Separate the reusable setup from the research project

Use one setup installation for any number of independent projects:

```bash
export PIPELINE_DIR=/path/to/nf-microbiome-analysis
export PROJECT_DIR=/path/to/studies/study-alpha
python3 "$PIPELINE_DIR/bin/metagenome.py" init-project "$PROJECT_DIR"
```

`init-project` creates only configuration, empty metadata tables, and output
directories. It does not search for, copy, or modify raw data. If a file such
as `$PROJECT_DIR/config/project.json` already exists, initialization stops
instead of overwriting it.

All commands below use these two variables. Paths in
`$PROJECT_DIR/config/project.json` and the project CSV files may be absolute or
relative to `PROJECT_DIR`. Raw reads and shared databases can therefore stay
in different folders.

## 2. Prepare the environment

Requirements:

- Java
- Nextflow
- Docker on a workstation, or Apptainer/Singularity on most HPC systems
- enough storage for raw reads, the Nextflow work directory, results, reference
  databases, and container images

Check the current machine:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" doctor
```

Nextflow is not bundled. To download the pinned Nextflow launcher into
`$PIPELINE_DIR/.tools/nextflow`:

```bash
"$PIPELINE_DIR/scripts/bootstrap_nextflow.sh"
```

That command requires network access. Start Docker before running a smoke test:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" smoke-test taxonomy
```

The smoke test prints its command and asks for confirmation. It uses the
pipeline's small official test data, but still downloads code and containers.

For an HPC, edit `$PROJECT_DIR/config/project.json` and its matching
`$PROJECT_DIR/config/resources.config`. A typical Apptainer/Slurm combination
is `apptainer,slurm`. Confirm the profile names supported at your institution
before submitting a large run. Module names are site-specific and
case-sensitive; do not copy generic `Java/21` or `Apptainer` names without
checking `module avail`. Complete the
[HPC preflight](RUNNING_ENVIRONMENTS.md#hpc-preflight-do-this-before-run)
before executing a direction.

### HPC cache setup

Set the Nextflow and Apptainer caches before `plan`, `smoke-test`, or `run`.
Replace the example `CACHE_ROOT` with a real PI/group or scratch path that is
writable and visible from every compute node:

```bash
export CACHE_ROOT=/path/to/shared/quobyte/xiran007/nf-cache

export NXF_HOME="$CACHE_ROOT/nextflow-home"
export NXF_APPTAINER_CACHEDIR="$CACHE_ROOT/nextflow-apptainer-cache"
export APPTAINER_CACHEDIR="$CACHE_ROOT/apptainer-cache"
export APPTAINER_TMPDIR="$CACHE_ROOT/apptainer-tmp"

mkdir -p \
  "$NXF_HOME" \
  "$NXF_APPTAINER_CACHEDIR" \
  "$APPTAINER_CACHEDIR" \
  "$APPTAINER_TMPDIR"

test -w "$CACHE_ROOT" &&
  echo "Cache is writable: $CACHE_ROOT"
df -h "$CACHE_ROOT"
```

These variables have separate purposes:

- `NXF_HOME` stores Nextflow pipeline code, plugins, and related metadata.
- `NXF_APPTAINER_CACHEDIR` tells Nextflow where to keep downloaded task
  images. Setting it prevents Nextflow from defaulting to
  `$PROJECT_DIR/work/<direction>/singularity`.
- `APPTAINER_CACHEDIR` is Apptainer's own image and layer cache.
- `APPTAINER_TMPDIR` is temporary space used while images are downloaded or
  converted and can briefly require substantial free space.

Set the variables again in every new login shell, interactive allocation, or
batch script. Keep the same cache location between runs so containers are
reused. Do not use node-local `/tmp` or `/scratch` when tasks may run on
different nodes.

The container cache is not the Nextflow resume cache. `--resume` also requires
the direction's `work` directory, configured by `paths.work` in
`$PROJECT_DIR/config/project.json`, to remain unchanged and available. The
container cache can eventually be cleaned and images downloaded again; deleting
`work` prevents Nextflow from reusing completed tasks.

Before using the `slurm` runtime profile, also verify that the submission
command is available:

```bash
command -v sbatch
sbatch --version
```

If it is missing, inspect and load the site's Slurm module:

```bash
module avail slurm 2>&1
module load slurm
command -v sbatch
```

Avoid `module purge` unless the exact Slurm module is loaded again afterward.
Otherwise Nextflow can start normally but fail when it tries to submit its
first task with `sbatch`.

### Configure the Slurm account and partition

An interactive `srun` allocation does not automatically provide its account
and partition as defaults for the separate `sbatch` jobs submitted by
Nextflow. Record the settings of the current allocation:

```bash
echo "$SLURM_JOB_ID"
scontrol show job "$SLURM_JOB_ID" |
  tr ' ' '\n' |
  grep -E '^(Account|Partition|TimeLimit|NumCPUs|MinMemory)'
```

If there is no active allocation, list the account and partition combinations
available to the user:

```bash
sacctmgr show assoc user="$USER" \
  format="account%20,partition%20,qos%40"
```

Add the chosen values to the `slurm` profile in
`$PROJECT_DIR/config/resources.config`. For example, an interactive allocation
started with:

```bash
srun \
  --partition=bmh \
  --account=ctbrowngrp \
  --time=12:00:00 \
  --mem=100G \
  --nodes=1 \
  --ntasks=1 \
  --cpus-per-task=4 \
  --pty /bin/bash -il
```

Treat the resulting compute-node prompt as a new software environment. Module
loads are shell/session-specific, and the `-il` login shell may not retain the
same module state as the shell that launched `srun`. Load the required modules
after every new interactive allocation:

```bash
module load slurm
module load openjdk/17.0.11_9
module load apptainer

module list
command -v sbatch
command -v apptainer
java -version
apptainer --version
```

The names above are the UC Davis Farm example. On another HPC, use the exact
names reported by `module avail`. If `command -v apptainer` prints nothing, do
not start the pipeline; run `module load apptainer` in that current `srun`
shell first.

Environment variables are also session-specific. After loading the modules,
re-export `PIPELINE_DIR`, `PROJECT_DIR`, `CACHE_ROOT`, `NXF_HOME`,
`NXF_APPTAINER_CACHEDIR`, `APPTAINER_CACHEDIR`, and `APPTAINER_TMPDIR` using
the values from the [HPC cache setup](#hpc-cache-setup) above. Verify them
before running:

```bash
printf 'PIPELINE_DIR=%s\nPROJECT_DIR=%s\nCACHE_ROOT=%s\n' \
  "$PIPELINE_DIR" "$PROJECT_DIR" "$CACHE_ROOT"
"$PIPELINE_DIR/.tools/nextflow" -version
```

Before each `run`, make the cache check fail explicitly if the variables were
not restored in the new session:

```bash
: "${NXF_APPTAINER_CACHEDIR:?Re-export the HPC cache variables before running}"
: "${APPTAINER_CACHEDIR:?Re-export the HPC cache variables before running}"
: "${APPTAINER_TMPDIR:?Re-export the HPC cache variables before running}"

mkdir -p \
  "$NXF_APPTAINER_CACHEDIR" \
  "$APPTAINER_CACHEDIR" \
  "$APPTAINER_TMPDIR"

test -w "$NXF_APPTAINER_CACHEDIR"
printf 'Nextflow Apptainer cache: %s\n' "$NXF_APPTAINER_CACHEDIR"
```

If Nextflow prints:

```text
WARN: Apptainer cache directory has not been defined
```

then `NXF_APPTAINER_CACHEDIR` was not exported in the shell that launched
Nextflow. Exporting it in a different terminal does not modify an already
running Nextflow process. The warning is not a container failure, but images
will instead be stored under the direction's `work/.../singularity` directory.
Set the variable before the next launch or resume. Prefer a shared group path,
such as `/group/ctbrowngrp/xiran007/nf-cache`, when it is authorized and has
sufficient quota.

Separately, configure the account and partition for the child task submissions
in `$PROJECT_DIR/config/resources.config`:

```groovy
profiles {
    slurm {
        process.executor = 'slurm'
        process.queue = 'bmh'
        process.clusterOptions = '--account=ctbrowngrp'
        executor.queueSize = 50
    }
}
```

Here, `process.queue` becomes the partition for each child `sbatch` job, while
`process.clusterOptions` supplies the account. Preserve any other profiles
already present in the file; replace only the existing `slurm` block. The
account and partition above are specific to this example and must not be
copied by users who do not have access to them.

The CPUs and memory requested by `srun` belong to the Nextflow driver session.
FASTQC, Kraken2, Bracken, and other pipeline tasks are separate Slurm jobs and
receive their resource requests from nf-core plus
`config/resources.config`. The interactive allocation must remain alive for
the entire workflow, so use a sufficiently long allocation or submit the
Nextflow driver with the
[generic Slurm wrapper](RUNNING_ENVIRONMENTS.md#step-8-submit-the-generic-slurm-wrapper).

After correcting a missing partition or account, preserve the existing
direction-specific `work` directory and resume:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  run taxonomy-short --resume
```

The included `workstation` profile is deliberately capped at 8 CPUs, 14 GB
memory, and two concurrent tasks for the machine on which this scaffold was
created. Raise these limits only when the execution host has the corresponding
resources. MAG recovery and `function-all` will usually be better suited to an
HPC.

## 3. Enter sample metadata

Copy rows—not the file itself—from
`$PIPELINE_DIR/examples/samples.example.csv` into
`$PROJECT_DIR/metadata/samples.csv`.

Important columns:

- `sample`: biological specimen and default experimental unit.
- `run`: unique sequencing run or lane within a sample.
- `group`: MAG co-binning group. Leave blank to use the sample itself, which is
  the safe default.
- `short_reads_1`, `short_reads_2`, `long_reads`: paths to compressed FASTQ
  files. Paths may be relative to `PROJECT_DIR` or absolute.
- platform columns: controlled platform names required by nf-core/mag.
- `subject`, `condition`, `batch`, and replicate columns: retained as study
  design metadata even though nf-core sample sheets do not consume all of them.

Rows with the same `sample` and different `run` values are technical sequencing
replicates and are merged by the relevant workflow. They are not independent
biological replicates.

Validate structure first, then file existence:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
```

The generator separates short and long reads for taxonomic profiling because
nf-core recommends analyzing them in separate runs. It keeps them together for
hybrid MAG assembly.

## 4. Choose a research direction

List all choices:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" list
```

### A. Community composition and taxonomic profiling

Use `taxonomy-short` for short reads and `taxonomy-long` for long reads.
Taxprofiler requires both a database sheet and an explicit tool flag.

1. Add one row per database to
   `$PROJECT_DIR/metadata/taxprofiler_databases.csv`. Start from
   `$PIPELINE_DIR/examples/taxprofiler_databases.example.csv`, replacing every
   placeholder with a real path.
2. Add matching tool names to `analysis.taxonomy.tools` in
   `config/project.json`, for example:

   ```json
   "tools": ["kraken2", "metaphlan"]
   ```

3. Validate and inspect:

   ```bash
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan taxonomy-short --check-files
   ```

4. On a workstation, execute only after reviewing the command:

   ```bash
   python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run taxonomy-short
   ```

   On an HPC, first confirm the runtime is `apptainer,slurm` or
   `singularity,slurm`, the selected Nextflow version is compatible, the
   container command exists, work/cache paths are shared and have sufficient
   quota, and the Nextflow driver is inside an approved allocation. Then run
   interactively or submit the
   [generic Slurm wrapper](RUNNING_ENVIRONMENTS.md#step-8-submit-the-generic-slurm-wrapper).

Kraken2/Bracken and marker-gene profilers answer related but non-identical
questions. Treat agreement across profilers as a sensitivity analysis rather
than merging their abundance values into one table.

For human- or animal-associated data, configure host removal before taxonomic
analysis. For example, add pipeline arguments to
`analysis.taxonomy.extra_args`:

```json
"extra_args": [
  "--perform_shortread_hostremoval",
  "--hostremoval_reference",
  "/absolute/path/to/host.fa.gz"
]
```

Confirm that the reference and consent/privacy procedures are appropriate for
the study. Host removal reduces, but does not guarantee elimination of,
identifiable host sequence.

### B. Assembly and MAG recovery

Use `mag` when the question requires contigs, genome bins, genome-resolved
taxonomy, or downstream gene context.

Before planning a production MAG run, download the GTDB-Tk database separately
or use a centrally maintained copy. This is more reliable than asking
Nextflow to download the large archive while the workflow is running. Store it
on shared, compute-visible storage rather than a quota-limited home directory.

For example, this project's GTDB release 226 archive is located at:

```text
/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz
```

Add that path to `analysis.mag.extra_args` in
`$PROJECT_DIR/config/project.json` before running `plan`:

```json
"mag": {
  "extra_args": [
    "--gtdb_db",
    "/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz"
  ]
}
```

Preserve any other entries already present in `extra_args`. Paths under
`/group/ctbrowngrp` are specific to authorized members of that group; other
users must substitute their own shared database path.

Verify that the archive is readable from the compute allocation:

```bash
export GTDB_ARCHIVE=/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz
test -r "$GTDB_ARCHIVE" &&
  echo "GTDB archive is readable: $GTDB_ARCHIVE"
ls -lh "$GTDB_ARCHIVE"
df -h "$(dirname "$GTDB_ARCHIVE")"
df -i "$(dirname "$GTDB_ARCHIVE")"
```

The archive is extracted into the Nextflow work area, so `paths.work` must also
have sufficient space and inode capacity. `plan --check-files` validates the
project metadata files, but it does not guarantee that arbitrary paths written
inside `extra_args` are readable; perform the check above separately.

Only after configuring and checking the database should the MAG command be
planned and run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan mag --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run mag
```

Confirm that the planned command contains both `--gtdb_db` and the expected
archive path. If a transient database download previously stopped the
pipeline, use `run mag --resume` after adding the local path; do not delete the
existing MAG work directory.

#### Use one assembler and one binner for a faster MAG run

By default, nf-core/mag 5.4.2 can run both MEGAHIT and metaSPAdes for
Illumina-only samples and can apply several binning methods to every assembly.
This improves method coverage but multiplies assembly, read-mapping, binning,
quality-control, taxonomy, and annotation work.

For a fast short-read baseline, use MEGAHIT with MetaBAT2 by skipping
metaSPAdes and every other binner. Merge the following entries into the
existing `analysis.mag.extra_args` list; preserve the GTDB-Tk path,
parameters-file settings, and any other deliberate arguments already present:

```json
"mag": {
  "extra_args": [
    "--gtdb_db",
    "/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz",
    "--skip_spades",
    "--skip_maxbin2",
    "--skip_concoct",
    "--skip_comebin",
    "--skip_metabinner",
    "--skip_semibin"
  ]
}
```

MetaBAT2 remains enabled because `--skip_metabat2` is intentionally absent.
This is a speed-oriented starting point, not a claim that one assembler or
binner is universally best. If sensitivity is more important than runtime,
compare methods on a representative subset and retain the choice that produces
the most defensible MAGs under the study's predefined quality criteria.

An empty GTDB-Tk classification is not necessarily a database error. Version
5.4.2 submits a bin to GTDB-Tk only when bin QC estimates at least 50%
completeness and at most 10% contamination by default. Check
`GenomeBinning/QC/busco_summary.tsv`, the CheckM/CheckM2 results when enabled,
and `GenomeBinning/bin_summary.tsv` before troubleshooting the database. Do not
lower the completeness threshold solely to force taxonomy for highly
incomplete bins. If the scientific question is community composition from
reads rather than taxonomy of recovered bacterial or archaeal MAGs, use the
`taxonomy-short` or `taxonomy-long` direction instead.

During assembly troubleshooting, `--skip_gtdbtk` can avoid database preparation
and classification time. Remove that flag before the production run that is
expected to classify quality-filtered MAGs. Run `plan mag --check-files` after
changing the options and confirm that the printed command contains the intended
skip flags.

nf-core/mag 5.4.2 may also print:

```text
WARN: Access to undefined parameter `skip_tiara`
```

This warning comes from stale Tiara references in the pipeline's generated
methods/citation code. Version 5.4.2 does not define `skip_tiara`; Tiara
execution is controlled by `--bin_domain_classification`, whose default is
false. Do not add `--skip_tiara` to `extra_args`: it is not a supported 5.4.2
parameter. The warning is non-fatal and does not itself mean that Tiara ran.
If domain classification is scientifically intended, add
`--bin_domain_classification`; otherwise leave it disabled and record the
warning as an upstream pipeline issue.

Prokka can fail while annotating a metaSPAdes bin with:

```text
Contig ID must <= 37 chars long
Please rename your contigs OR try '--centre X --compliant'
```

The long contig identifier is the fatal error. Messages such as `You are not
telling me who you are!` and a BioPerl version comparison warning are not the
cause. Do not manually rename the assembly or bin FASTA files.

Nextflow 26.04 uses syntax parser v2, which represents command-line parameter
values as strings. Because nf-core/mag 5.4.2 pins nf-schema 2.5.1, passing the
Boolean `--prokka_with_compliance` on the command line fails validation with
`Value is [string] but should be [boolean]`. Store this option in a typed
parameters file instead. Create `config/mag-prokka-params.json` inside the
research project:

```json
{
  "prokka_with_compliance": true,
  "prokka_compliance_centre": "LAB"
}
```

`LAB` is a short metadata label required by Prokka; it does not change gene
calling. It is sufficient for internal analysis. For records intended for
NCBI or ENA submission, replace it with the sequencing provider's official
centre identifier, found in the facility delivery report or obtained from the
facility. FASTQ headers are not a reliable source for this identifier.

In `config/project.json`, remove any direct
`--prokka_with_compliance`/`--prokka_compliance_centre` entries and append the
following two values to the existing `analysis.mag.extra_args` list. Preserve
all database paths and other arguments already present:

```json
"mag": {
  "extra_args": [
    "-params-file",
    "config/mag-prokka-params.json"
  ]
}
```

The launcher runs Nextflow from the research project root, so the relative
parameters-file path resolves consistently. Confirm that `plan mag --resume`
prints `-params-file config/mag-prokka-params.json`, then run
`run mag --resume`. See the
[nf-core explanation of Nextflow 26.04 parameter types](https://nf-co.re/blog/2026/parameter-types/)
for the upstream compatibility details.

Compliance mode truncates or replaces long contig identifiers in Prokka's
annotation outputs. Retain the original bin FASTA files so annotations can be
traced back to the pipeline inputs. With `--resume`, Nextflow reuses completed
assembly and binning tasks; Prokka tasks may rerun because their command has
changed. Do not delete `work/mag`.

MAG assembly and GTDB classification can require hundreds of gigabytes of disk
and substantial RAM. Test a small subset first. nf-core/mag uses `group` for
co-abundance binning by default; enabling `--coassemble_group` additionally
pools assembly and changes the biological interpretation. Do not group samples
by treatment merely because they share a condition. Only pool specimens when
the scientific design justifies treating the pooled material as the assembly
unit.

#### Mandatory handoff from MAG to funcscan

Completing `run mag` does not populate `metadata/assemblies.csv`. That file is
a user-owned selection manifest, and the launcher never replaces or appends to
it automatically. This prevents a run containing several assemblers, binners,
unbinned sequences, discarded bins, and refined bins from silently choosing
the wrong unit for functional analysis.

Before running `amr`, `amp`, `bgc`, `cazyme`, or `function-all`, decide which
sequence level answers the research question:

- Use a whole assembly with `sequence_level` set to `contig` for
  community-level discovery, including genes on unbinned contigs.
- Use one row per quality-reviewed bin with `sequence_level` set to `mag` when
  genes need to be assigned to a recovered genome.
- Do not import every bin automatically. Review completeness, contamination,
  chimerism, and taxonomy first; bins that fail the study's MAG criteria must
  not be labeled as valid MAGs.

List the available nucleotide FASTA files before editing the manifest:

```bash
find "$PROJECT_DIR/results/mag/Assembly" \
  -type f -name '*.contigs.fa.gz' -print

find "$PROJECT_DIR/results/mag/GenomeBinning" \
  -type f -path '*/bins/*.fa.gz' -print
```

For example, to screen the two MEGAHIT whole assemblies produced for
`FA_A_248NO` and `FA_A_248PMA`, edit
`$PROJECT_DIR/metadata/assemblies.csv` to contain:

```csv
sample,fasta,protein,gbk,gff,sequence_level
FA_A_248NO_MEGAHIT_contigs,results/mag/Assembly/MEGAHIT/MEGAHIT-FA_A_248NO.contigs.fa.gz,,,,contig
FA_A_248PMA_MEGAHIT_contigs,results/mag/Assembly/MEGAHIT/MEGAHIT-FA_A_248PMA.contigs.fa.gz,,,,contig
```

Paths are resolved relative to `PROJECT_DIR`. Each `sample` value in this file
must be unique. Empty annotation columns tell funcscan to perform its own gene
prediction. To reuse existing annotation, provide a synchronized nucleotide
FASTA, protein FASTA, GenBank file, and optional GFF as described in
[Reuse MAG annotations instead of rerunning annotation](pipelines/FUNCSCAN.md#reuse-mag-annotations-instead-of-rerunning-annotation).

Validate the selected files, generate the strict funcscan input sheet, and
inspect it before starting a functional direction:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  validate --check-files

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  prepare --check-files

sed -n '1,5p' "$PROJECT_DIR/inputs/generated/funcscan.csv"
```

Do not edit `inputs/generated/funcscan.csv`; `prepare` recreates it from
`metadata/assemblies.csv`. A functional direction will stop with
`requires contig, MAG, or genome rows in metadata/assemblies.csv` until this
handoff is complete.

### C. AMR/resistome screening

nf-core/funcscan screens assembled nucleotide sequences, not raw metagenomic
reads. First complete the
[mandatory MAG-to-funcscan handoff](#mandatory-handoff-from-mag-to-funcscan)
above or provide independently assembled contigs, MAGs, or genomes. Then plan
and run AMR screening:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan amr --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run amr
```

The default screen can integrate several ARG callers. Results are gene
detections on assemblies; they are not automatically quantitative resistome
abundances and do not establish phenotypic resistance. Quantitative comparisons
need read mapping or another defensible abundance method, consistent length and
depth normalization, negative controls, and database-version reporting.

### D. Other targeted functional questions

Use the same assembly metadata for:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan amp
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan bgc
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan cazyme
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan function-all
```

`function-all` is convenient but expensive. Separate screens are usually easier
to troubleshoot. nf-core/funcscan is for targeted feature discovery; it is not
a general pathway-abundance workflow equivalent to read-based metabolic
profiling.

## 5. Resume, customize, and preserve provenance

Resume an interrupted run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run mag --resume
```

Persistent pipeline arguments belong in `config/project.json` under the
relevant `extra_args` array. For a one-off boolean flag:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan mag --extra-arg=--skip_gtdbtk
```

Use the
[parameter and embedded-tool argument guide](PARAMETERS_AND_TOOL_ARGUMENTS.md)
to decide whether a setting belongs in project JSON, a taxprofiler database
row, the resource configuration, or a one-time launcher option. It also shows
how to find valid arguments in the documentation and parameter schema for the
exact pinned pipeline release.

After a run, capture the project configuration and small nf-core provenance
files:

```bash
python3 "$PIPELINE_DIR/scripts/snapshot_project.py" \
  --project-dir "$PROJECT_DIR"
```

The snapshot hashes metadata, generated sample sheets, parameters, software
versions, and execution traces. It does not inspect or hash raw FASTQ files.

## 6. Review outputs before statistics

For every direction:

1. Review MultiQC and pipeline execution reports.
2. Check negative controls, host-removal rates, read retention, and batch
   effects.
3. Record database release dates and paths.
4. Define the analysis table and denominators before testing hypotheses.
5. Use biological samples—not sequencing lanes—as replicate counts.
6. Keep repeated samples from the same subject correlated in the model.

Detailed assumptions are in
[DESIGN_AND_STATISTICS.md](DESIGN_AND_STATISTICS.md).
