# nf-core/funcscan instructions

## Purpose

This pipeline screens assembled nucleotide sequences for targeted functional
features. This repository exposes five directions:

| Direction | Generated activation flags | Question |
|---|---|---|
| `amr` | `--run_arg_screening` | Which antimicrobial-resistance genes are detected? |
| `amp` | `--run_amp_screening` | Which antimicrobial-peptide genes are detected? |
| `bgc` | `--run_bgc_screening` | Which biosynthetic gene clusters are detected? |
| `cazyme` | `--run_cazyme_screening` | Which CAZymes and CAZyme clusters are detected? |
| `function-all` | all four flags | Run every targeted screen |

The pinned pipeline is `nf-core/funcscan` 4.0.0.

Funcscan takes contigs, MAGs, or genomes—not raw FASTQ files. Run nf-core/mag
first or provide independently assembled sequences.

This chapter assumes `PIPELINE_DIR` points to the reusable setup and
`PROJECT_DIR` points to one initialized research project. Every unqualified
configuration, metadata, input, work, or result path is inside `PROJECT_DIR`.
FASTA and database paths may point to other compute-visible folders.

## Configuration map

| Information | Edit this file | Consumed as |
|---|---|---|
| Pipeline name and version | `config/project.json` → `pipelines.function` | `nextflow run ... -r ...` |
| Database paths, tool choices, and thresholds | `config/project.json` → `analysis.function.extra_args` | Additional CLI arguments |
| FASTA and optional annotation paths | `metadata/assemblies.csv` | Generated `--input` sheet |
| Chosen research direction | `plan/run amr`, `amp`, `bgc`, `cazyme`, or `function-all` | Screening activation flags |
| Resources and executor | `config/resources.config` | Nextflow `-c` configuration |

The generated input is `inputs/generated/funcscan.csv`. Do not edit it
directly.

## Step 1: choose the sequence level

Decide before populating metadata:

- `contig`: whole metagenome assembly. Useful for community-wide feature
  discovery, including features on unbinned contigs.
- `mag`: one recovered metagenome-assembled genome. Useful for assigning
  features to a candidate genome.
- `genome`: isolate or reference genome.

Whole assemblies and MAGs answer different questions. Do not mix their rows in
one downstream summary without retaining `sequence_level`.

## Step 2: enter unannotated FASTA inputs

Edit `metadata/assemblies.csv`:

```csv
sample,fasta,protein,gbk,gff,sequence_level
sample_01_contigs,results/mag/path/to/sample_01.contigs.fa.gz,,,,contig
sample_01_MAG001,results/mag/path/to/sample_01_MAG001.fa.gz,,,,mag
reference_01,data/reference_01.fna,,,,genome
```

Requirements:

- Every `sample` identifier must be unique.
- `fasta` must point to a nucleotide FASTA.
- Compressed and uncompressed FASTA extensions supported by the scaffold are
  `.fa`, `.fasta`, `.fna`, and their `.gz` forms.
- `sequence_level` must be `contig`, `mag`, or `genome`.

`sequence_level` is project metadata; the generator omits it from the strict
nf-core/funcscan input sheet.

## Step 3: reuse annotations when available

### Reuse MAG annotations instead of rerunning annotation

This is the overlap between MAG and funcscan that can be avoided most cleanly.
If `metadata/assemblies.csv` contains only a nucleotide FASTA:

```csv
sample,fasta,protein,gbk,gff,sequence_level
MAG001,/path/MAG001.fna,,,,mag
```

funcscan runs its own gene-prediction and annotation stage.

If synchronized annotation outputs already exist—for example, from the MAG
analysis or another controlled annotation workflow—supply them with the FASTA:

```csv
sample,fasta,protein,gbk,gff,sequence_level
MAG001,/path/MAG001.fna,/path/MAG001.faa,/path/MAG001.gbk,/path/MAG001.gff,mag
```

When both `protein` and `gbk` are supplied, funcscan skips its pipeline
annotation and uses those files. `gff` is optional for this skip, but providing
it alongside `protein` and `gbk` enables dbCAN CGC and substrate prediction.
This is the supported way to reuse MAG annotations rather than asking a
separate funcscan direction to predict the same genes again.

Keep all files synchronized: the nucleotide FASTA, amino-acid FASTA, GenBank,
and optional GFF must describe the same sequences, identifiers, coordinates,
and annotation version. Do not combine the FASTA from one MAG release with
annotations from another.

The project table always has all six columns even though funcscan itself
accepts two-, four-, or five-column input sheets. The launcher removes
`sequence_level` and creates the strict five-column
`inputs/generated/funcscan.csv`.

Before planning the run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  validate --check-files

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  prepare --check-files
```

Inspect the generated row and confirm that `protein`, `gbk`, and, when used,
`gff` are populated:

```bash
sed -n '1,5p' "$PROJECT_DIR/inputs/generated/funcscan.csv"
```

See the official
[funcscan 4.0.0 input documentation](https://nf-co.re/funcscan/4.0.0/docs/usage/)
for the annotation-reuse contract and accepted file formats. The same
documentation notes that Prokka-generated GenBank files can be unsuitable for
some antiSMASH runs because of translation-location handling. If BGC screening
is planned, verify compatibility on a small input; reannotation with
Pyrodigal, Prodigal, or Bakta may be safer than reusing an incompatible Prokka
GenBank file.

### Let funcscan perform annotation

If annotations are not supplied, funcscan supports:

- `pyrodigal` (pipeline default)
- `prodigal`
- `prokka`
- `bakta`

Select an annotation tool persistently:

```json
"function": {
  "extra_args": [
    "--annotation_tool",
    "pyrodigal",
    "--save_annotations"
  ]
}
```

For a local Bakta database:

```json
"extra_args": [
  "--annotation_tool",
  "bakta",
  "--annotation_bakta_db",
  "/absolute/path/to/bakta_db/",
  "--save_annotations"
]
```

For a systematic explanation of persistent parameters, one-time overrides,
and embedded-tool pass-through options, see
[Changing pipeline parameters and embedded-tool arguments](../PARAMETERS_AND_TOOL_ARGUMENTS.md).

## Step 4A: configure AMR screening

The `amr` direction adds:

```text
--run_arg_screening
```

The workflow can use multiple callers, including AMRFinderPlus, DeepARG,
fARGene, RGI/CARD, and ABRicate, then harmonize results.

### Local AMR databases

Common persistent database parameters:

```json
"function": {
  "extra_args": [
    "--arg_amrfinderplus_db",
    "/absolute/path/to/amrfinder/latest/",
    "--arg_deeparg_db",
    "/absolute/path/to/deeparg_db/",
    "--arg_deeparg_db_version",
    "2",
    "--arg_rgi_db",
    "/absolute/path/to/card_db/"
  ]
}
```

Expected forms:

- AMRFinderPlus: the database's `latest` directory containing files such as
  `versions.txt` and BLAST database files.
- DeepARG: the DeepARG data directory; record its version explicitly because
  the tool does not reliably report it.
- RGI: a prepared CARD directory containing files such as `card.json`.
- ABRicate custom database: use `--arg_abricate_db` plus
  `--arg_abricate_db_id`.

If local databases are omitted, some tools download defaults. Local,
version-controlled database installations are preferable for repeated studies.

### Caller selection

Disable an unwanted caller with:

- `--arg_skip_amrfinderplus`
- `--arg_skip_deeparg`
- `--arg_skip_fargene`
- `--arg_skip_rgi`
- `--arg_skip_abricate`

Example: curated AMRFinderPlus and CARD/RGI only:

```json
"function": {
  "extra_args": [
    "--arg_amrfinderplus_db",
    "/db/amrfinder/latest/",
    "--arg_rgi_db",
    "/db/card/",
    "--arg_skip_deeparg",
    "--arg_skip_fargene",
    "--arg_skip_abricate"
  ]
}
```

Threshold examples:

```json
"extra_args": [
  "--arg_abricate_minid",
  "80",
  "--arg_abricate_mincov",
  "80",
  "--arg_deeparg_minprob",
  "0.8"
]
```

Use thresholds defined before examining treatment differences. Report them with
database releases.

### AMR command

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan amr --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run amr
```

Constructed command:

```bash
"$PIPELINE_DIR/.tools/nextflow" run nf-core/funcscan \
  -r 4.0.0 \
  -profile docker,workstation \
  -c "$PROJECT_DIR/config/resources.config" \
  -work-dir "$PROJECT_DIR/work/amr" \
  --input "$PROJECT_DIR/inputs/generated/funcscan.csv" \
  --outdir "$PROJECT_DIR/results/amr" \
  --run_arg_screening
```

Persistent `analysis.function.extra_args` are appended.

AMR detections do not establish phenotypic resistance, activity, or comparable
abundance. Quantitative resistome comparisons require a separately defined
read-mapping and normalization strategy.

## Step 4B: configure AMP screening

The `amp` direction adds:

```text
--run_amp_screening
```

Funcscan can combine AMP prediction tools and summarize/cluster their hits.
When a custom AMPcombi database is required, use:

```json
"function": {
  "extra_args": [
    "--amp_ampcombi_db",
    "/absolute/path/to/amp_database.tsv",
    "--amp_ampcombi_db_id",
    "custom_amp_db"
  ]
}
```

Run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan amp --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run amp
```

The output and work locations are `results/amp` and `work/amp`.

## Step 4C: configure BGC screening

The `bgc` direction adds:

```text
--run_bgc_screening
```

Major BGC callers include antiSMASH, DeepBGC, and GECCO. Database downloads can
be large; reuse local databases:

```json
"function": {
  "extra_args": [
    "--bgc_antismash_db",
    "/absolute/path/to/antismash_db/",
    "--bgc_deepbgc_db",
    "/absolute/path/to/deepbgc_db/"
  ]
}
```

Tool controls include:

- `--bgc_skip_antismash`
- `--bgc_skip_deepbgc`
- `--bgc_skip_gecco`
- `--bgc_antismash_contigminlength`
- `--bgc_antismash_taxon bacteria|fungi`

Example for bacterial MAGs and longer contigs:

```json
"extra_args": [
  "--bgc_antismash_db",
  "/db/antismash/",
  "--bgc_antismash_taxon",
  "bacteria",
  "--bgc_antismash_contigminlength",
  "5000"
]
```

Run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan bgc --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run bgc
```

BGC calls on fragmented metagenomic contigs may be incomplete. Preserve contig
length and assembly-quality context when comparing samples.

## Step 4D: configure CAZyme screening

The `cazyme` direction adds:

```text
--run_cazyme_screening
```

For a local dbCAN database:

```json
"function": {
  "extra_args": [
    "--cazyme_dbcan_db",
    "/absolute/path/to/dbcan/"
  ]
}
```

Optional controls include:

- `--cazyme_skip_dbcan`
- `--dbcan_skip_cgc`
- `--dbcan_skip_substrate`

Run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan cazyme --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run cazyme
```

Interpret CAZyme counts in the context of gene length, assembly recovery,
sequencing depth, and the chosen sequence level.

## Step 4E: run every functional screen

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan function-all --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run function-all
```

Constructed activation flags:

```text
--run_arg_screening
--run_amp_screening
--run_bgc_screening
--run_cazyme_screening
```

This direction downloads and executes many tools and databases. It is normally
an HPC workload. Separate directions are easier to troubleshoot and produce
clearer resource provenance.

## Step 5: validate and generate the input

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
```

Generated file:

```text
inputs/generated/funcscan.csv
```

It contains:

```csv
sample,fasta,protein,gbk,gff
```

## Step 6: resume and use one-time flags

Resume AMR:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" run amr --resume
```

Inspect a one-time caller change:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan amr \
  --extra-arg=--arg_skip_deeparg
```

For arguments with values, persistent JSON configuration is clearer and less
error-prone.

## Results and review

Result roots:

```text
results/amr/
results/amp/
results/bgc/
results/cazyme/
results/function-all/
```

Review:

1. MultiQC and pipeline execution reports.
2. Annotation success and excluded/too-short sequences.
3. Per-caller raw tables before relying on combined summaries.
4. Harmonized identifiers and database versions.
5. Conflicting callers and threshold sensitivity.
6. Whether hits occur on whole assemblies, MAGs, or isolate genomes.
7. Potential duplicate counting when whole assemblies and their derived MAGs
   are both included.

Each input FASTA is a sequence unit, not automatically a biological replicate.
Statistical comparisons must map results back to the biological `sample` and
study design.
