# nf-core/mag instructions

## Purpose

This direction performs metagenome read QC, assembly, contig evaluation,
binning, MAG quality assessment, taxonomy, and annotation. Use it when the
research question needs genome-resolved information, assembled gene context, or
FASTA inputs for downstream funcscan analysis.

The pinned pipeline is `nf-core/mag` 5.4.2.

This chapter assumes `PIPELINE_DIR` points to the reusable setup and
`PROJECT_DIR` points to one initialized research project. Every unqualified
configuration, metadata, input, work, or result path is inside `PROJECT_DIR`.
FASTQ paths may point to a separate read-only data tree.

## Configuration map

| Information | Edit this file | Consumed as |
|---|---|---|
| Pipeline name and version | `config/project.json` → `pipelines.mag` | `nextflow run ... -r ...` |
| Persistent MAG parameters and database paths | `config/project.json` → `analysis.mag.extra_args` | Additional CLI arguments |
| Short/long FASTQ paths, run IDs, and binning groups | `metadata/samples.csv` | Generated `--input` sheet |
| CPU, memory, executor, and queue limits | `config/resources.config` | Nextflow `-c` configuration |

The generated pipeline sheet is `inputs/generated/mag.csv`. Do not edit it
directly.

For how to find version-specific pipeline parameters and pass tool-native
options through settings such as `--megahit_options`, see
[Changing pipeline parameters and embedded-tool arguments](../PARAMETERS_AND_TOOL_ARGUMENTS.md).

## Step 1: choose the sequencing layout

### Paired-end short reads

```csv
sample,run,group,short_reads_1,short_reads_2,long_reads,short_reads_platform,long_reads_platform,subject,condition,batch,biological_replicate,technical_replicate
sample_01,lane_1,,data/sample_01_R1.fastq.gz,data/sample_01_R2.fastq.gz,,ILLUMINA,,subject_01,control,batch_1,1,1
```

### Hybrid short and long reads

```csv
sample,run,group,short_reads_1,short_reads_2,long_reads,short_reads_platform,long_reads_platform,subject,condition,batch,biological_replicate,technical_replicate
sample_01,run_1,,data/sample_01_R1.fastq.gz,data/sample_01_R2.fastq.gz,data/sample_01_ont.fastq.gz,ILLUMINA,OXFORD_NANOPORE_HQ,subject_01,control,batch_1,1,1
```

### Long reads only

```csv
sample,run,group,short_reads_1,short_reads_2,long_reads,short_reads_platform,long_reads_platform,subject,condition,batch,biological_replicate,technical_replicate
sample_ont,run_1,,,,data/sample_ont.fastq.gz,,OXFORD_NANOPORE_HQ,subject_02,control,batch_2,1,1
```

Supported long-read platform labels in this scaffold are:

- `OXFORD_NANOPORE`
- `OXFORD_NANOPORE_HQ`
- `PACBIO_CLR`
- `PACBIO_HIFI`

All FASTQ inputs must be gzip-compressed. Do not mix single-end and paired-end
short reads in the same MAG run; the validator rejects that layout.

## Step 2: define the MAG group deliberately

If `group` is blank, the generator sets `group` equal to `sample`. This is the
safe default:

```csv
sample_01,run_1,,...
sample_02,run_1,,...
```

becomes:

```csv
sample,run,group,...
sample_01,run_1,sample_01,...
sample_02,run_1,sample_02,...
```

By default, nf-core/mag uses `group` when estimating co-abundances for binning.
It still assembles samples separately unless `--coassemble_group` is enabled.

Only assign several biological samples to one group when cross-sample mapping
for binning is scientifically justified. Do not set `group` equal to treatment
condition merely because samples share a treatment.

To force each sample to map only to its own assembly:

```json
"mag": {
  "extra_args": [
    "--binning_map_mode",
    "own"
  ]
}
```

To intentionally co-assemble samples within each group:

```json
"mag": {
  "extra_args": [
    "--coassemble_group",
    "--binning_map_mode",
    "group"
  ]
}
```

Co-assembly changes the assembly unit and can change which genomes are
recoverable. Record and justify this decision before running.

## Step 3: configure host removal

For a local host FASTA:

```json
"mag": {
  "extra_args": [
    "--host_fasta",
    "/absolute/path/to/host_reference.fa.gz",
    "--save_hostremoved_reads"
  ]
}
```

A prebuilt Bowtie2 index can be supplied with
`--host_fasta_bowtie2index`. Host removal is important for privacy and for
reducing wasted assembly effort, but it does not guarantee that every host read
is removed.

## Step 4: choose assembly behavior

nf-core/mag selects compatible assemblers based on the input layout. Common
controls include:

- `--skip_spades`: do not run short-read SPAdes.
- `--skip_megahit`: do not run MEGAHIT.
- `--skip_spadeshybrid`: do not run hybrid SPAdes.
- `--skip_flye`: do not run Flye for long reads.
- `--skip_metamdbg`: do not run MetaMDBG.
- `--megahit_options`: additional MEGAHIT arguments.
- `--spades_options`: additional SPAdes arguments.

For a short-read project that intentionally uses only MEGAHIT:

```json
"mag": {
  "extra_args": [
    "--skip_spades"
  ]
}
```

Do not add `--meta` to `--spades_options`; nf-core/mag supplies the metagenome
mode itself.

## Step 5: configure binning

Common parameters:

- `--binning_map_mode own|group|all`
- `--min_contig_size 1500` by default
- `--skip_metabat2`
- `--skip_maxbin2`
- `--skip_concoct`
- `--skip_comebin`
- `--skip_metabinner`
- `--skip_semibin`
- `--refine_bins_dastool`
- `--skip_binning` when only assemblies are required

Example: MetaBAT2 plus SemiBin2, with other binners disabled:

```json
"mag": {
  "extra_args": [
    "--skip_maxbin2",
    "--skip_concoct",
    "--skip_comebin",
    "--skip_metabinner"
  ]
}
```

The choice of binners is a computational and scientific sensitivity decision.
More binners increase runtime and can produce overlapping candidate MAG sets.

### Tiara domain classification

In nf-core/mag 5.4.2, Tiara is disabled by default and is enabled with:

```json
"mag": {
  "extra_args": [
    "--bin_domain_classification"
  ]
}
```

Version 5.4.2 can emit an undefined-parameter warning for `skip_tiara` while
generating its methods and citation text. This is an upstream naming mismatch:
the supported switch is `--bin_domain_classification`, and `--skip_tiara` is
not present in the 5.4.2 parameter schema or defaults. Do not add
`--skip_tiara` merely to silence the warning. The warning is non-fatal and does
not show that Tiara was executed; determine that from the configured
`--bin_domain_classification` value and execution trace.

## Step 6: configure taxonomy and quality databases

### GTDB-Tk

If `--skip_gtdbtk` is not supplied, nf-core/mag can download its default GTDB
release. For controlled, repeatable HPC runs, the recommended practice is to
download the matching release separately—or use a centrally maintained
copy—and configure its known local path before running `plan mag
--check-files`. This avoids making a large, failure-prone network transfer part
of the scientific workflow.

The pinned nf-core/mag 5.4.2 release defaults to GTDB release 226. A
project-specific example is:

```json
"mag": {
  "extra_args": [
    "--gtdb_db",
    "/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz"
  ]
}
```

The `/group/ctbrowngrp` path is only an example for users authorized to access
that filesystem. Substitute the shared, compute-visible database location for
the current project. Do not replace other existing MAG arguments when adding
`--gtdb_db`.

Check the path from the same compute environment that will run Nextflow:

```bash
export GTDB_ARCHIVE=/group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz
test -r "$GTDB_ARCHIVE" &&
  echo "GTDB archive is readable: $GTDB_ARCHIVE"
ls -lh "$GTDB_ARCHIVE"
df -h "$(dirname "$GTDB_ARCHIVE")"
df -i "$(dirname "$GTDB_ARCHIVE")"
```

GTDB is very large, and an extracted copy uses many files. Check both the
database filesystem and the Nextflow `paths.work` filesystem for sufficient
byte and inode capacity. The launcher does not interpret arbitrary paths in
`analysis.mag.extra_args`, so `plan --check-files` is not a substitute for the
explicit readability check above.

Relevant filtering parameters include:

```json
"extra_args": [
  "--gtdb_db",
  "/absolute/path/to/gtdbtk_r226_data.tar.gz",
  "--gtdbtk_min_completeness",
  "50",
  "--gtdbtk_max_contamination",
  "10"
]
```

These thresholds determine which bins are submitted to GTDB-Tk; they are not a
substitute for reviewing all MAG quality metrics.

To omit GTDB-Tk during a development run:

```json
"extra_args": ["--skip_gtdbtk"]
```

### CheckM2, CheckM, BUSCO, and GUNC

Optional local database parameters include:

- `--checkm2_db /path/to/checkm2_database.dmnd`
- `--checkm_db /path/to/uncompressed_checkm_database/`
- `--busco_db /path/to/lineage_dataset/`
- `--gunc_db /path/to/gunc_database.dmnd`

Activate the corresponding checks with `--run_checkm2`, `--run_checkm`,
`--run_busco`, or `--run_gunc` as required. Record database versions and
checksums.

## Step 7: configure annotation or viral identification

MAG annotation controls include `--skip_prodigal`, `--skip_prokka`, and
`--skip_metaeuk`. Keep the defaults unless the target domain or downstream
analysis requires a deliberate change.

nf-core/mag can also identify viral sequences using geNomad:

```json
"mag": {
  "extra_args": [
    "--run_virus_identification",
    "--genomad_db",
    "/absolute/path/to/genomad_db/"
  ]
}
```

This is a MAG/contig-level viral screen. It is not equivalent to the
viralmetagenome direction, which reconstructs viral consensus sequences and
intra-sample variants from reads.

## Step 8: validate and inspect the command

Complete the GTDB setup in Step 6 before these commands. In particular, make
sure `analysis.mag.extra_args` contains the intended `--gtdb_db` path and that
the archive is readable from the compute node.

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan mag --check-files
```

With default project settings, the launcher constructs:

```bash
"$PIPELINE_DIR/.tools/nextflow" run nf-core/mag \
  -r 5.4.2 \
  -profile docker,workstation \
  -c "$PROJECT_DIR/config/resources.config" \
  -work-dir "$PROJECT_DIR/work/mag" \
  --input "$PROJECT_DIR/inputs/generated/mag.csv" \
  --outdir "$PROJECT_DIR/results/mag"
```

Everything in `analysis.mag.extra_args` is appended to this command.
Before running, confirm that the printed command contains:

```text
--gtdb_db /group/ctbrowngrp/xiran007/databases/gtdb/r226/gtdbtk_r226_data.tar.gz
```

For a one-time option without changing `project.json`:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan mag --extra-arg=--skip_gtdbtk
```

## Step 9: run and resume

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run mag
```

Resume after correcting an interruption:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run mag --resume
```

The included workstation profile is capped at 8 CPUs, 14 GB RAM, and two
concurrent tasks. Real MAG recovery commonly needs an HPC with more RAM and
storage.

## Results and handoff to funcscan

Primary location:

```text
results/mag/
```

Review:

1. MultiQC and read-retention results.
2. Host/PhiX removal.
3. Assembly length, N50, mapping rate, and coverage.
4. Binner-specific and refined bin sets.
5. Completeness, contamination, and chimerism metrics.
6. GTDB assignments and unclassified bins.
7. Annotation completeness and potential domain mismatches.

To screen assemblies or MAGs for AMR and other functions, add the intended
sequence units to `metadata/assemblies.csv`, using a unique ID for every FASTA.
If only a nucleotide FASTA is supplied, funcscan performs its own annotation:

```csv
sample,fasta,protein,gbk,gff,sequence_level
sample_01_contigs,results/mag/path/to/sample_01.contigs.fa.gz,,,,contig
sample_01_MAG001,results/mag/path/to/sample_01_MAG001.fa.gz,,,,mag
```

If the selected MAG output includes synchronized amino-acid FASTA, GenBank,
and GFF annotations, supply the complete bundle to reuse it:

```csv
sample,fasta,protein,gbk,gff,sequence_level
sample_01_MAG001,/path/MAG001.fna,/path/MAG001.faa,/path/MAG001.gbk,/path/MAG001.gff,mag
```

Both `protein` and `gbk` are required for funcscan to skip pipeline annotation;
the matching `gff` is optional but enables additional dbCAN functions. Follow
[Reuse MAG annotations instead of rerunning annotation](FUNCSCAN.md#reuse-mag-annotations-instead-of-rerunning-annotation)
and verify that every file describes the same MAG sequence and annotation
version.

Do not add every intermediate FASTA automatically. Decide whether the
experimental question concerns whole assemblies, individual MAGs, or both.
