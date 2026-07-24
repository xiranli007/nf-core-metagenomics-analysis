# nf-core/taxprofiler instructions

## Purpose

This direction performs read-level taxonomic classification or abundance
profiling. It is appropriate when the main question is which organisms are
detectable in each metagenomic specimen. The project runs short and long reads
separately:

- `taxonomy-short`: Illumina-like short reads
- `taxonomy-long`: Oxford Nanopore or PacBio long reads

The pinned pipeline is `nf-core/taxprofiler` 2.0.1.

This chapter assumes `PIPELINE_DIR` points to the reusable setup and
`PROJECT_DIR` points to one initialized research project. Every unqualified
configuration, metadata, input, work, or result path is inside `PROJECT_DIR`.
FASTQ and database paths in CSV files may point anywhere visible to the compute
host.

## Configuration map

| Information | Edit this file | Consumed as |
|---|---|---|
| Pipeline name and version | `config/project.json` → `pipelines.taxonomy` | `nextflow run ... -r ...` |
| Selected profiling tools | `config/project.json` → `analysis.taxonomy.tools` | `--run_<tool>` |
| Persistent optional parameters | `config/project.json` → `analysis.taxonomy.extra_args` | Additional CLI arguments |
| Database names and paths | `metadata/taxprofiler_databases.csv` | `--databases` |
| FASTQ paths and study metadata | `metadata/samples.csv` | Generated `--input` sheet |
| CPU, memory, and executor limits | `config/resources.config` | Nextflow `-c` configuration |

Do not edit `inputs/generated/taxprofiler_short.csv` or
`inputs/generated/taxprofiler_long.csv`; they are regenerated from the master
sample metadata.

For how to find version-specific pipeline parameters and distinguish them from
the tool-native options stored in `db_params`, see
[Changing pipeline parameters and embedded-tool arguments](../PARAMETERS_AND_TOOL_ARGUMENTS.md).

## Step 1: enter sequencing reads

Edit `metadata/samples.csv`:

```csv
sample,run,group,short_reads_1,short_reads_2,long_reads,short_reads_platform,long_reads_platform,subject,condition,batch,biological_replicate,technical_replicate
control_01,lane_1,,data/control_01_R1.fastq.gz,data/control_01_R2.fastq.gz,,ILLUMINA,,subject_01,control,batch_1,1,1
treated_01,lane_1,,data/treated_01_R1.fastq.gz,data/treated_01_R2.fastq.gz,,ILLUMINA,,subject_02,treated,batch_1,1,1
```

For resequencing or multiple lanes, repeat the biological `sample` but give
each technical run a unique `run`:

```csv
control_01,lane_2,,data/control_01_L002_R1.fastq.gz,data/control_01_L002_R2.fastq.gz,,ILLUMINA,,subject_01,control,batch_1,1,2
```

The biological sample remains the experimental unit. Lanes are technical
replicates and are merged; they do not increase biological sample size.

For a long-read-only run:

```csv
sample,run,group,short_reads_1,short_reads_2,long_reads,short_reads_platform,long_reads_platform,subject,condition,batch,biological_replicate,technical_replicate
sample_ont,run_1,,,,data/sample_ont.fastq.gz,,OXFORD_NANOPORE_HQ,subject_03,control,batch_2,1,1
```

## Step 2: select profiling tools

Edit `analysis.taxonomy` in `config/project.json`:

```json
"taxonomy": {
  "tools": ["kraken2", "metaphlan"],
  "merge_technical_runs": true,
  "extra_args": []
}
```

The launcher translates tool names into nf-core flags:

| Configuration value | Generated flag |
|---|---|
| `kraken2` | `--run_kraken2` |
| `bracken` | `--run_bracken` |
| `metaphlan` | `--run_metaphlan` |
| `motus` | `--run_motus` |
| `kaiju` | `--run_kaiju` |
| `centrifuge` | `--run_centrifuge` |
| `krakenuniq` | `--run_krakenuniq` |
| `diamond` | `--run_diamond` |
| `kmcp` | `--run_kmcp` |
| `ganon` | `--run_ganon` |
| `sylph` | `--run_sylph` |
| `melon` | `--run_melon` |
| `metacache` | `--run_metacache` |

Only select tools for which compatible databases are available. Kraken2 and
Bracken share a Kraken-style database, while MetaPhlAn uses its own marker-gene
database. Results from different profilers should be treated as sensitivity
analyses, not automatically averaged together.

## Step 3: specify databases

Edit `metadata/taxprofiler_databases.csv`:

```csv
tool,db_name,db_params,db_type,db_path
kraken2,standard_db,--quick,short,/absolute/path/to/kraken2-db.tar.gz
metaphlan,metaphlan_db,,short;long,/absolute/path/to/metaphlan-db/
```

Column meanings:

- `tool`: taxprofiler tool identifier.
- `db_name`: unique label recorded in outputs.
- `db_params`: arguments applied to this database/tool combination; leave empty
  when none are needed.
- `db_type`: `short`, `long`, or `short;long`; leave empty to allow both.
- `db_path`: existing database directory or supported archive.

New projects include `db_type` by default. Existing four-column sheets remain
valid because taxprofiler treats the column as optional.

Use absolute database paths where practical. Record the database release,
download date, source URL, and checksum separately for reproducibility.

For Kraken2 plus Bracken:

```json
"tools": ["kraken2", "bracken"]
```

Provide both tool rows with names that are unique across Kraken2 and Bracken:

```csv
tool,db_name,db_params,db_type,db_path
kraken2,k2_standard,--confidence 0.10,short,/absolute/path/to/bracken-ready-db/
bracken,bracken_species,--confidence 0.10;-r 150 -l S,short,/absolute/path/to/bracken-ready-db/
```

For the Bracken row, parameters before `;` apply to its Kraken2 step and
parameters after `;` apply to Bracken. The database must contain Bracken files
for the selected `-r` read length. Confirm that `plan taxonomy-short` prints
both `--run_kraken2` and `--run_bracken`.

## Step 4: optional preprocessing and host removal

Persistent pipeline parameters go into `analysis.taxonomy.extra_args`. For
short-read host removal:

```json
"extra_args": [
  "--perform_shortread_hostremoval",
  "--hostremoval_reference",
  "/absolute/path/to/host_reference.fa.gz",
  "--save_hostremoval_unmapped"
]
```

For long reads, use `--perform_longread_hostremoval`. A prebuilt Bowtie2 or
Minimap2 index can be supplied using the appropriate taxprofiler parameter.

Host removal is strongly recommended for human-associated material but is not
a guarantee that all identifiable host sequence has been eliminated.

## Step 5: validate and generate the sample sheet

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
```

Generated files:

```text
inputs/generated/taxprofiler_short.csv
inputs/generated/taxprofiler_long.csv
```

Short and long reads are separated so platform-specific preprocessing and
reports remain interpretable.

## Step 6: inspect the exact command

For short reads:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan taxonomy-short --check-files
```

For long reads:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan taxonomy-long --check-files
```

With Kraken2 and MetaPhlAn selected, the short-read command is constructed as:

```bash
"$PIPELINE_DIR/.tools/nextflow" run nf-core/taxprofiler \
  -r 2.0.1 \
  -profile docker,workstation \
  -c "$PROJECT_DIR/config/resources.config" \
  -work-dir "$PROJECT_DIR/work/taxonomy-short" \
  --input "$PROJECT_DIR/inputs/generated/taxprofiler_short.csv" \
  --outdir "$PROJECT_DIR/results/taxonomy-short" \
  --databases "$PROJECT_DIR/metadata/taxprofiler_databases.csv" \
  --run_kraken2 \
  --run_metaphlan \
  --perform_runmerging
```

The printed paths are absolute when produced by the launcher.

## Step 7: run and resume

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run taxonomy-short
```

The launcher regenerates inputs, verifies referenced files, prints the command,
and asks for confirmation.

Resume after fixing an interrupted run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run taxonomy-short --resume
```

## Results and review

Primary location:

```text
results/taxonomy-short/
```

Review:

1. MultiQC read quality and read-retention metrics.
2. Host-removal fraction, when enabled.
3. Per-tool reports and standardized Taxpasta tables.
4. Unclassified fractions and negative-control profiles.
5. Database/version differences between tools.
6. Technical-run merging and sample naming.

Do not treat reads as statistical replicates. Downstream community comparisons
must use biological samples, retain subject pairing, consider batch, and use
methods appropriate for compositional abundance data.
