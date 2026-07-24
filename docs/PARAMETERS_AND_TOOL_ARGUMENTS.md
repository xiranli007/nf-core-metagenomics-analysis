# Changing pipeline parameters and embedded-tool arguments

This guide explains where to configure a scientific option, how the launcher
embeds it in the final Nextflow command, and where to find the valid options for
the pinned pipeline release.

Examples assume:

```bash
export PIPELINE_DIR=/path/to/nf-microbiome-analysis
export PROJECT_DIR=/path/to/studies/study-alpha
```

## 1. Identify which kind of setting is being changed

Different settings belong in different files:

| Setting | Where to configure it |
|---|---|
| Read, assembly, or annotation file | `metadata/samples.csv` or `metadata/assemblies.csv` |
| Taxprofiler database and per-database tool options | `metadata/taxprofiler_databases.csv` |
| Taxprofiler tool selection | `config/project.json` → `analysis.taxonomy.tools` |
| Persistent nf-core pipeline parameter | The relevant `analysis.<pipeline>.extra_args` array in `config/project.json` |
| Temporary parameter for one planned run | Repeatable launcher option `--extra-arg` |
| Executor, partition, account, CPU, memory, or time | `config/resources.config` |
| Nextflow, Apptainer, and cache environment | Shell modules and exported environment variables |

Do not put biological pipeline parameters in `config/resources.config`.
The launcher supplies that file with Nextflow's `-c` option for execution
resources. It appends `extra_args` directly to the nf-core command.

Do not edit files under `inputs/generated/`. They are recreated from the
project metadata.

## 2. Use documentation for the pinned release

First inspect `pipelines` in `$PROJECT_DIR/config/project.json`. This repository
currently initializes projects with:

- [taxprofiler 2.0.1 parameters](https://nf-co.re/taxprofiler/2.0.1/parameters/)
- [mag 5.4.2 parameters](https://nf-co.re/mag/5.4.2/parameters/)
- [funcscan 4.0.0 parameters](https://nf-co.re/funcscan/4.0.0/parameters/)

Use the page for the exact revision in the project, not the `dev` or latest
page. Parameter names, defaults, and supported tools can change between
releases.

The pinned pipeline can also print its full help:

```bash
nextflow run nf-core/taxprofiler -r 2.0.1 --help_full
nextflow run nf-core/mag -r 5.4.2 --help_full
nextflow run nf-core/funcscan -r 4.0.0 --help_full
```

On this HPC setup, load the Nextflow and container modules and restore the
cache environment before these commands. The first command for a release may
download its pipeline source.

The pipeline's `nextflow_schema.json` is the machine-readable authority for
parameter names and types. After Nextflow has pulled a pipeline, its checked-out
source is normally under `$NXF_HOME/assets/nf-core/<pipeline>/`. Search it when
the rendered help is not sufficiently detailed:

```bash
rg -n '"megahit_options"|"gtdbtk_min_completeness"' \
  "$NXF_HOME/assets/nf-core/mag/nextflow_schema.json"
```

If `rg` is unavailable on the HPC, use `grep -nE`.

## 3. Distinguish pipeline parameters from tool-native options

An embedded program such as MEGAHIT, Kraken2, or antiSMASH has its own command
line. Those flags cannot automatically be placed at the top level of an
nf-core command. They work only if that pipeline release provides one of these:

- a dedicated pipeline parameter, such as MAG's
  `--fastp_qualified_quality`;
- a pass-through string, such as MAG's `--megahit_options`; or
- a database-sheet field, such as taxprofiler's `db_params`.

Use the nf-core parameter page to find the wrapper parameter first. Then use
the embedded tool's official manual to determine what can go inside a
documented pass-through string. If the nf-core schema exposes no pass-through,
do not assume that an arbitrary tool flag will work.

To see exactly where a wrapper parameter is embedded, search the source of the
pinned pipeline after Nextflow pulls it:

```bash
rg -n 'megahit_options|ext\.args' \
  "$NXF_HOME/assets/nf-core/mag"
```

The pipeline configuration usually maps the nf-core parameter to a module's
`ext.args`, and the module process shows where that string appears in the tool
command. The nf-core pipeline page also lists its included modules; those
module pages link to the underlying program and source. This source inspection
is useful when the parameter description says only “additional options.”

For example, this is a MAG pipeline parameter:

```text
--megahit_options
```

Its value is one string containing MEGAHIT-native options:

```json
"extra_args": [
  "--megahit_options",
  "--min-contig-len 1500"
]
```

Passing `--min-contig-len 1500` directly as top-level nf-core parameters would
be incorrect.

## 4. Encode persistent arguments in project JSON

Edit the appropriate block in `$PROJECT_DIR/config/project.json`.

### Boolean flag

A switch with no value is one array item:

```json
"mag": {
  "extra_args": [
    "--skip_spades"
  ]
}
```

### Parameter and value

The parameter and its value are adjacent array items:

```json
"mag": {
  "extra_args": [
    "--gtdbtk_min_completeness",
    "60",
    "--gtdbtk_max_contamination",
    "5"
  ]
}
```

Numbers are written as strings because the launcher appends every item as one
command-line token.

### File or database path

```json
"mag": {
  "extra_args": [
    "--gtdb_db",
    "/group/example/databases/gtdb/r226/gtdbtk_r226_data.tar.gz"
  ]
}
```

Paths can be outside the project, but they must be readable from every compute
node. `plan --check-files` does not inspect arbitrary paths stored in
`extra_args`, so check them separately:

```bash
test -r /group/example/databases/gtdb/r226/gtdbtk_r226_data.tar.gz
```

Use double quotes, include commas between items, and do not put comments in
JSON. Preserve existing entries when adding another option.

Validate JSON syntax after editing:

```bash
python3 -m json.tool "$PROJECT_DIR/config/project.json" >/dev/null
```

## 5. Understand the scope of each `extra_args` array

The launcher has one persistent array per underlying pipeline:

```text
analysis.taxonomy.extra_args
  -> taxonomy-short and taxonomy-long

analysis.mag.extra_args
  -> mag

analysis.function.extra_args
  -> amr, amp, bgc, cazyme, and function-all
```

This means an item in `analysis.function.extra_args` is appended to every
funcscan direction. Keep shared settings there, such as annotation tool and
local database locations. For a parameter intended for only one experimental
run, use a one-time override or maintain a separate project configuration.

The launcher itself supplies each direction's activation flags:

```text
amr          -> --run_arg_screening
amp          -> --run_amp_screening
bgc          -> --run_bgc_screening
cazyme       -> --run_cazyme_screening
function-all -> all four screening flags
```

These activation flags normally should not be duplicated in `extra_args`.

## 6. Use one-time arguments carefully

`--extra-arg` is repeatable. Use `=` when its value starts with `--`, so the
launcher does not interpret it as one of its own options.

One boolean parameter:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  plan mag \
  --extra-arg=--skip_gtdbtk
```

A parameter with a value:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  plan mag \
  --extra-arg=--gtdbtk_min_completeness \
  --extra-arg=60
```

One-time arguments used with `plan` are not saved. Repeat the exact same
arguments with `run`:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  run mag \
  --extra-arg=--gtdbtk_min_completeness \
  --extra-arg=60
```

Persistent JSON is preferable for production parameters because it leaves a
clear project record and reduces the chance that `plan` and `run` differ.

## 7. Configure taxprofiler tools and their arguments

### Select the profilers

Use `analysis.taxonomy.tools`, not `extra_args`:

```json
"taxonomy": {
  "tools": ["kraken2", "bracken", "metaphlan"],
  "merge_technical_runs": true,
  "extra_args": []
}
```

The launcher converts these entries to `--run_kraken2`, `--run_bracken`, and
`--run_metaphlan`.

### Configure each database and tool invocation

Use `$PROJECT_DIR/metadata/taxprofiler_databases.csv`:

```csv
tool,db_name,db_params,db_type,db_path
kraken2,k2_standard,--confidence 0.10,short,/shared/db/kraken2/standard/
bracken,bracken_species,--confidence 0.10;-r 150 -l S,short,/shared/db/kraken2/standard/
metaphlan,mpa_jun23,,short;long,/shared/db/metaphlan/
```

`db_params` is the place for supported tool-native options that apply to that
database row. For the Bracken row, text before `;` configures its Kraken2 step
and text after `;` configures Bracken. Confirm the syntax in the
[taxprofiler 2.0.1 usage and parameter documentation](https://nf-co.re/taxprofiler/2.0.1/docs/usage/).

Workflow-wide options, such as host removal, still belong in
`analysis.taxonomy.extra_args`:

```json
"extra_args": [
  "--perform_shortread_hostremoval",
  "--hostremoval_reference",
  "/shared/references/host.fa.gz"
]
```

## 8. Configure MAG parameters and embedded tools

MAG exposes pipeline-level choices for read QC, assemblers, binning, quality
control, taxonomy, and annotation. Find the accepted names and defaults in the
[MAG 5.4.2 parameter page](https://nf-co.re/mag/5.4.2/parameters/).

Example:

```json
"mag": {
  "extra_args": [
    "--skip_spades",
    "--megahit_options",
    "--min-contig-len 1500",
    "--gtdb_db",
    "/shared/db/gtdb/r226/gtdbtk_r226_data.tar.gz",
    "--gtdbtk_min_completeness",
    "60",
    "--gtdbtk_max_contamination",
    "5"
  ]
}
```

Here, `--skip_spades`, `--gtdb_db`, and the GTDB-Tk thresholds are nf-core/mag
parameters. `--min-contig-len 1500` is a MEGAHIT-native string passed through
`--megahit_options`.

Do not infer a parameter from a warning or from another pipeline. For example,
`--skip_tiara` is not in the MAG 5.4.2 schema; see the
[MAG guide](pipelines/MAG.md#tiara-domain-classification) for the supported
control.

## 9. Configure funcscan parameters and embedded tools

Funcscan parameters are grouped by purpose. Useful prefixes include:

- `--annotation_...` for gene prediction and annotation;
- `--arg_...` for antimicrobial-resistance screening;
- `--amp_...` for antimicrobial-peptide screening;
- `--bgc_...` for biosynthetic-gene-cluster screening;
- `--cazyme_...` and `--dbcan_...` for CAZyme analysis; and
- `--taxa_classification_...` for optional taxonomy.

Find the complete, version-specific names in the
[funcscan 4.0.0 parameter page](https://nf-co.re/funcscan/4.0.0/parameters/).
Do not assume every native option of AMRFinderPlus, RGI, antiSMASH, or another
embedded program is exposed.

Shared configuration example:

```json
"function": {
  "extra_args": [
    "--annotation_tool",
    "pyrodigal",
    "--save_annotations",
    "--arg_amrfinderplus_db",
    "/shared/db/amrfinder/latest/",
    "--bgc_antismash_db",
    "/shared/db/antismash/"
  ]
}
```

Remember that this array is appended to every funcscan direction. The selected
direction determines which screening stage is activated.

When synchronized protein and GenBank annotations already exist, enter them in
`metadata/assemblies.csv` instead of selecting another annotation run. See
[Reuse MAG annotations in funcscan](pipelines/FUNCSCAN.md#reuse-mag-annotations-instead-of-rerunning-annotation).

## 10. Verify before running

Use this sequence after changing parameters:

```bash
python3 -m json.tool "$PROJECT_DIR/config/project.json" >/dev/null

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  validate --check-files

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  prepare --check-files

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  plan mag --check-files
```

Replace `mag` with the intended direction. Inspect the printed command and
confirm:

1. The expected pipeline revision is present after `-r`.
2. Each parameter occurs once.
3. Each parameter has the intended value.
4. Database and input paths point to compute-visible locations.
5. The runtime profiles, resources config, work directory, and output
   directory are correct.

Changing a parameter may invalidate that task and downstream cached work.
`--resume` reuses only tasks whose code, inputs, and relevant settings still
match; it does not force reuse of biologically incompatible outputs.
