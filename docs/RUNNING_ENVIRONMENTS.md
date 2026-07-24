# Smoke tests, containers, and HPC operation

Commands in this chapter assume:

```bash
export PIPELINE_DIR=/path/to/nf-microbiome-analysis
export PROJECT_DIR=/path/to/studies/study-alpha
```

`PIPELINE_DIR` contains the reusable launcher and Nextflow installation.
`PROJECT_DIR` contains one study's config, metadata, generated inputs, results,
and work. Initialize a new study with:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" init-project "$PROJECT_DIR"
```

## What a smoke test does

A smoke test runs a pipeline's small bundled nf-core test dataset. Its purpose
is to answer whether the execution stack works before spending time and
compute on real data.

It checks that:

1. Java can start Nextflow.
2. Nextflow can fetch the pinned nf-core pipeline.
3. The selected nf-core test profile is recognized.
4. Test inputs and required plugins can be downloaded.
5. Docker or Apptainer can obtain and start tool containers.
6. The work and results directories are writable.
7. The executor can launch tasks.
8. Pipeline reports can be published.

A smoke test does not establish that:

- real sample metadata are correct;
- databases are scientifically appropriate;
- the full dataset fits available memory or storage;
- the experimental design is valid;
- the selected tools answer the biological question.

Run one smoke test after initial setup, after changing cluster profiles, or
after major runtime upgrades. It is not necessary before every ordinary resume.

## Running a smoke test

List the pipeline keys accepted by the smoke command:

```text
taxonomy
mag
function
virus
```

On the workstation:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" smoke-test mag
```

The command prints the exact Nextflow invocation and asks for confirmation.
Use `--yes` only for a non-interactive environment:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" smoke-test mag --yes
```

Resume after a transient download failure:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" smoke-test mag --resume
```

The smoke-test profile is constructed as:

```text
test,<runtime_profile from config/project.json>
```

Therefore:

- `runtime_profile: "docker,workstation"` produces
  `-profile test,docker,workstation`.
- `runtime_profile: "apptainer,slurm"` produces
  `-profile test,apptainer,slurm`.

An nf-core test can occasionally fail because its current remote test data no
longer match the pinned pipeline schema. Inspect `.nextflow.log` and the
pipeline execution report before assuming a local installation problem.

## Why containers are used

Each nf-core pipeline invokes many bioinformatics programs with specific
versions and dependencies. Installing all of them directly into one operating
system often produces version conflicts and irreproducible environments.

A container packages the program and its user-space dependencies. Nextflow
starts the container for each process while mounting the required inputs, work
directory, and outputs.

Containers provide:

- consistent tool versions between users and machines;
- isolation between conflicting dependencies;
- fewer manual installations;
- recorded container identifiers in execution provenance;
- easier reruns of pinned pipeline releases.

Containers do not package large biological reference databases automatically.
Database paths still need to be supplied or the pipeline must download them.

## Docker versus Apptainer

### Docker

Docker uses a long-running privileged daemon. It is convenient on a local
workstation and is selected by:

```json
"runtime_profile": "docker,workstation"
```

Docker Desktop must be running before a pipeline starts:

```bash
docker info
```

Use Docker for local development and small analyses when institutional data
policies permit it.

### Apptainer/Singularity

Most HPC centers do not allow Docker's privileged daemon. Apptainer, formerly
closely associated with Singularity, is designed for shared HPC systems and can
execute containers without a root-owned Docker daemon.

Select it with:

```json
"runtime_profile": "apptainer,slurm"
```

Check the cluster installation:

```bash
module avail apptainer 2>&1
module load apptainer
apptainer --version
```

Module names are case-sensitive: `Apptainer` and `apptainer` may not refer to
the same module. Some clusters use a module named `singularity`; in that case,
load its exact advertised name and select `singularity,slurm` instead of
`apptainer,slurm`. If `command -v apptainer` or
`command -v singularity` already succeeds, a separate container module may not
be necessary.

## HPC prerequisites

Before submitting, confirm with the HPC documentation or administrators:

- scheduler type, such as Slurm, PBS Pro, LSF, or SGE;
- permitted Java and Apptainer modules;
- whether Nextflow may run on a login node or must run inside a scheduler job;
- compute nodes' outbound network access;
- project, scratch, and quota locations;
- maximum job count and recommended `executor.queueSize`;
- required partition/account/QOS flags;
- whether Apptainer cache images may be shared between jobs;
- data-governance requirements for host-associated sequencing.

The included example assumes Slurm. The same pipeline can use another scheduler
by replacing the executor profile and submission wrapper.

## HPC preflight: do this before `run`

Run these read-only checks in the same environment that will host the Nextflow
driver:

```bash
command -v java
java -version

command -v apptainer
command -v singularity

command -v nextflow
nextflow -version

test -x "$PIPELINE_DIR/.tools/nextflow" \
  && "$PIPELINE_DIR/.tools/nextflow" -version

echo "${SLURM_JOB_ID:-not-in-a-slurm-allocation}"
quota -s
df -h "$PROJECT_DIR"
```

The launcher prefers executable
`$PIPELINE_DIR/.tools/nextflow` over a module-provided `nextflow` in `PATH`.
Loading a Nextflow module can therefore supply Java while the launcher still
uses the setup-local Nextflow. The first executable printed by `plan` is the
one that will actually run.

Do not assume a module-provided Nextflow is new enough. Compare its version
with the minimum required by the pinned nf-core release. For example,
taxprofiler 2.0.1 requires Nextflow `>=25.10.4`; the setup-local version is
pinned in `config/project.json`.

Before proceeding, all of the following must be true:

- Java is compatible with the selected Nextflow.
- The chosen `apptainer` or `singularity` command exists.
- `runtime_profile` matches the container command and includes `slurm`.
- raw reads, databases, work, results, and caches are visible from every
  compute node that may execute a task.
- work and cache storage have sufficient byte and inode quotas.
- the driver is allowed on the current host and has enough wall time to remain
  alive for the complete workflow.

## Step 1: place the setup, project, and data

The reusable setup, research project, FASTQ files, databases, work directory,
and results must all be visible from compute nodes. They do not need to share
one parent directory.

A typical layout is:

```text
/project/lab/software/nf-microbiome-analysis/ reusable setup
/project/lab/studies/study-alpha/              config, metadata, durable results
/project/lab/raw-sequencing/study-alpha/       read-only FASTQ files
/project/lab/databases/                        shared reference databases
/shared/scratch/user/study-alpha/              Nextflow work and container caches
```

Do not use a small home directory for the Nextflow work directory, GTDB, or
container cache. The work directory and Nextflow container cache must be on a
filesystem visible from every possible Slurm execution node. Node-local
`/scratch` is unsuitable for shared Nextflow work unless the site configuration
explicitly stages every task's inputs and cache.

Raw data remain read-only. Use absolute paths in `metadata/samples.csv` when
the cluster mount layout differs from the workstation.

## Step 2: configure project paths

Edit `config/project.json`:

```json
"runtime_profile": "apptainer,slurm",
"paths": {
  "resources_config": "config/resources.config",
  "samples": "metadata/samples.csv",
  "assemblies": "metadata/assemblies.csv",
  "taxprofiler_databases": "metadata/taxprofiler_databases.csv",
  "generated_inputs": "inputs/generated",
  "results": "/project/lab/studies/study-alpha/results",
  "work": "/shared/scratch/user/study-alpha/work"
}
```

Use real paths for the cluster. Results should be on durable backed-up storage;
`work` can be on high-capacity scratch but must persist if `-resume` is needed.

## Step 3: configure Slurm execution

The included `slurm` profile in `config/resources.config` sets:

```groovy
slurm {
    process.executor = 'slurm'
    executor.queueSize = 50
}
```

Fifty concurrent submissions may be too high or too low for a particular
center. Follow site policy.

If every task needs an account and partition, extend the profile:

```groovy
slurm {
    process.executor = 'slurm'
    process.queue = 'compute'
    process.clusterOptions = '--account=my_account'
    executor.queueSize = 25
}
```

Do not put pipeline parameters such as `--gtdb_db` in
`config/resources.config`; those belong in `config/project.json`
`analysis.<pipeline>.extra_args`.

## Step 4: set cache locations

Nextflow stores pipeline code, plugins, and Apptainer images. Set caches to
large, compute-visible storage:

```bash
export CACHE_ROOT=/shared/scratch/user/study-alpha/cache
export NXF_HOME="$CACHE_ROOT/nextflow-home"
export NXF_APPTAINER_CACHEDIR="$CACHE_ROOT/nextflow-apptainer-cache"
export NXF_SINGULARITY_CACHEDIR="$NXF_APPTAINER_CACHEDIR"
export APPTAINER_CACHEDIR="$CACHE_ROOT/apptainer-cache"
export APPTAINER_TMPDIR="$CACHE_ROOT/apptainer-tmp"
export SINGULARITY_CACHEDIR="$APPTAINER_CACHEDIR"
export SINGULARITY_TMPDIR="$APPTAINER_TMPDIR"
mkdir -p \
  "$NXF_HOME" \
  "$NXF_APPTAINER_CACHEDIR" \
  "$APPTAINER_CACHEDIR" \
  "$APPTAINER_TMPDIR"

test -w "$CACHE_ROOT" &&
  echo "Cache is writable: $CACHE_ROOT"
df -h "$CACHE_ROOT"
```

Keep the Apptainer cache stable between runs so images are reused. Do not
periodically delete the Nextflow work directory while an analysis may need
`-resume`. `NXF_APPTAINER_CACHEDIR` controls the image location used by
Nextflow, while `APPTAINER_CACHEDIR` and `APPTAINER_TMPDIR` control
Apptainer's own cache and temporary conversion space. The Singularity aliases
make the same environment block usable when the site exposes `singularity`
instead.

The container cache and Nextflow `work` directory are different. Container
images can be downloaded again if their cache is cleaned, but `--resume`
requires the unchanged work directory configured by `paths.work`. Export these
cache variables in every new shell or batch job.

## Step 5: load software

Module names vary by institution. Discover and load their exact names:

```bash
module avail java 2>&1
module avail openjdk 2>&1
module avail apptainer 2>&1
module avail singularity 2>&1
module avail slurm 2>&1

module load <exact-java-module>
module load <exact-container-module>
module load <exact-slurm-module>

java -version
apptainer --version
command -v sbatch
sbatch --version
"$PIPELINE_DIR/.tools/nextflow" -version
```

Some clusters load Slurm by default, in which case a separate
`module load <exact-slurm-module>` is unnecessary. Do not continue with a
runtime profile containing `slurm` unless `command -v sbatch` prints a path.
If `module purge` is used, it may remove the default Slurm module and must be
followed by loading Slurm again.

If the setup-local Nextflow launcher has not been installed on the HPC:

```bash
"$PIPELINE_DIR/scripts/bootstrap_nextflow.sh"
```

Alternatively, use a centrally installed `nextflow` module only when its
version satisfies the pinned pipeline's minimum. Inspect it with:

```bash
module show nextflow
module load nextflow
nextflow -version
```

A Nextflow module may load Java as a dependency. If the setup-local executable
exists and is executable, the launcher still selects it before the module
version. Confirm selection by inspecting the first token printed by `plan`.

## Step 6: validate without launching compute

These commands work from any directory because `--project-dir` is explicit:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" doctor
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" validate --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" prepare --check-files
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" plan taxonomy-short --check-files
```

`doctor` detects executables but does not prove compute-node access. The smoke
test is the execution check. Inspect the planned command before continuing:

- the executable is the intended Nextflow version;
- `-profile` is `apptainer,slurm` or `singularity,slurm`;
- `-c`, `-work-dir`, inputs, database sheet, and output paths are correct;
- expected opt-in flags such as `--run_kraken2` and `--run_bracken` appear;
- every selected profiler has a corresponding compatible database row.

## Step 7: choose how the Nextflow driver runs

Nextflow is the lightweight orchestration process that submits individual tool
tasks to Slurm.

Two common institutional patterns are:

1. Run the Nextflow driver on a permitted login/service node; processes are
   submitted to Slurm.
2. Submit the Nextflow driver itself as one long-lived Slurm job; it then
   submits pipeline process jobs to Slurm.

Follow local policy. Do not run bioinformatics process tasks directly on the
login node.

The reusable setup includes the second pattern in
`$PIPELINE_DIR/hpc/slurm_direction.sbatch`.

### Direct run inside an interactive allocation

If cluster policy permits an interactive driver, first confirm that the shell
is already inside Slurm:

```bash
echo "${SLURM_JOB_ID:-not-in-a-slurm-allocation}"
squeue -j "$SLURM_JOB_ID"
```

When `SLURM_JOB_ID` is nonempty and the allocation has sufficient remaining
time, run:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  run taxonomy-short
```

This command validates files, regenerates the pipeline input sheet, prints the
command, asks for confirmation, and starts the Nextflow driver. With the Slurm
profile, individual bioinformatics processes are submitted as separate Slurm
jobs; the driver itself remains in the interactive allocation. Keep the
terminal connected. If the allocation or connection ends, obtain a new
allocation and use:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  run taxonomy-short --resume
```

For a long production analysis, prefer the batch driver below so an SSH
disconnect cannot terminate the orchestration process.

## Step 8: submit the generic Slurm wrapper

Inspect and edit the template first:

```bash
sed -n '1,200p' "$PIPELINE_DIR/hpc/slurm_direction.sbatch"
```

Change:

- `#SBATCH` account, partition, QOS, time, memory, and log settings;
- module names supplied as `JAVA_MODULE` and `CONTAINER_MODULE`;
- `CONTAINER_COMMAND` when using `singularity` instead of `apptainer`;
- project and shared cache paths supplied at submission.

The wrapper does not contain hardcoded module names. It loads nonempty module
variables, checks Java, the container runtime, and Nextflow, then prints their
versions before starting the driver.

Create the log directory before `sbatch`, because Slurm opens log files before
the script executes:

```bash
mkdir -p "$PROJECT_DIR/logs"
cd "$PROJECT_DIR"
```

Submit taxprofiler:

```bash
sbatch \
  --export=ALL,DIRECTION=taxonomy-short,PIPELINE_DIR=/project/lab/software/nf-microbiome-analysis,PROJECT_DIR=/project/lab/studies/study-alpha,CACHE_ROOT=/shared/scratch/user/study-alpha/cache,JAVA_MODULE=exact-java-module,CONTAINER_MODULE=exact-apptainer-module,CONTAINER_COMMAND=apptainer \
  "$PIPELINE_DIR/hpc/slurm_direction.sbatch"
```

Submit MAG recovery:

```bash
sbatch \
  --export=ALL,DIRECTION=mag,PIPELINE_DIR=/project/lab/software/nf-microbiome-analysis,PROJECT_DIR=/project/lab/studies/study-alpha,CACHE_ROOT=/shared/scratch/user/study-alpha/cache,JAVA_MODULE=exact-java-module,CONTAINER_MODULE=exact-apptainer-module,CONTAINER_COMMAND=apptainer \
  "$PIPELINE_DIR/hpc/slurm_direction.sbatch"
```

Submit AMR screening:

```bash
sbatch \
  --export=ALL,DIRECTION=amr,PIPELINE_DIR=/project/lab/software/nf-microbiome-analysis,PROJECT_DIR=/project/lab/studies/study-alpha,CACHE_ROOT=/shared/scratch/user/study-alpha/cache,JAVA_MODULE=exact-java-module,CONTAINER_MODULE=exact-apptainer-module,CONTAINER_COMMAND=apptainer \
  "$PIPELINE_DIR/hpc/slurm_direction.sbatch"
```

The wrapper uses `--yes --resume`. On a new analysis, `-resume` simply has no
matching completed tasks; on a restarted analysis, unchanged successful tasks
are reused from `work`.

## Step 9: run a smoke test through Slurm

The generic direction wrapper runs real project directions, not smoke tests.
For the initial cluster test, make a copy or request an interactive allocation:

```bash
salloc --cpus-per-task=2 --mem=8G --time=02:00:00
module load <exact-java-module>
module load <exact-apptainer-module>
export CACHE_ROOT=/shared/scratch/user/study-alpha/cache
export NXF_HOME="$CACHE_ROOT/nextflow-home"
export NXF_APPTAINER_CACHEDIR="$CACHE_ROOT/nextflow-apptainer-cache"
export APPTAINER_CACHEDIR="$CACHE_ROOT/apptainer-cache"
export APPTAINER_TMPDIR="$CACHE_ROOT/apptainer-tmp"
mkdir -p \
  "$NXF_HOME" \
  "$NXF_APPTAINER_CACHEDIR" \
  "$APPTAINER_CACHEDIR" \
  "$APPTAINER_TMPDIR"
cd "$PROJECT_DIR"
python3 "$PIPELINE_DIR/bin/metagenome.py" --project-dir "$PROJECT_DIR" smoke-test mag
```

If interactive allocations are unavailable, create a small Slurm script using
the same modules and environment variables, replacing the final launcher line
with:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" smoke-test mag --yes --resume
```

## Worked example: UC Davis Farm

This example was verified against the Farm module information available on
2026-07-23. Recheck module versions because the cluster software stack can
change.

Farm's `nextflow/23.10.1` module loads `openjdk/17.0.11_9`, but that Nextflow
release is too old for taxprofiler 2.0.1, which requires Nextflow `>=25.10.4`.
Use the setup-local Nextflow 26.04.2 while loading Java directly:

```bash
module avail slurm 2>&1
module load slurm
module load openjdk/17.0.11_9
module load apptainer

command -v sbatch
sbatch --version
java -version
apptainer --version
"$PIPELINE_DIR/.tools/nextflow" -version
```

Set a shared cache before planning or running. Replace the example with the
actual Quobyte or PI/group filesystem path assigned to the project:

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
```

Farm publishes the container module as lowercase `apptainer`. The setup
launcher prefers its executable local Nextflow, so a planned command should
begin with:

```text
/home/<user>/nf-microbiome-analysis/.tools/nextflow run ...
```

and include:

```text
-profile apptainer,slurm
```

For Kraken2 plus Bracken, it should additionally include both:

```text
--run_kraken2 --run_bracken
```

Confirm the environment and planned command:

```bash
echo "${SLURM_JOB_ID:-not-in-a-slurm-allocation}"
squeue -j "$SLURM_JOB_ID"

python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  plan taxonomy-short --check-files
```

A prompt such as `bm21` normally indicates a compute host, but the nonempty
`SLURM_JOB_ID` and `squeue` output are the authoritative checks that the shell
belongs to a live allocation.

Farm free-tier home storage may be limited to 20 GB. Before running, check:

```bash
quota -s
df -h "$PROJECT_DIR"
du -sh "$PROJECT_DIR"
```

Do not place a large Nextflow work directory or container cache in a
quota-limited home directory. Use PI/group Quobyte or another shared,
compute-visible filesystem for `paths.work`, `paths.results`, `CACHE_ROOT`, and
large reference databases as appropriate. Do not use node-local `/scratch` for
a multi-node Nextflow work directory or shared container cache.

For an interactive test inside a sufficiently long allocation:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" \
  --project-dir "$PROJECT_DIR" \
  run taxonomy-short
```

For a production batch driver, first set the project-specific account,
partition, and log directives in the wrapper, then submit from `PROJECT_DIR`:

```bash
cd "$PROJECT_DIR"
mkdir -p logs

sbatch \
  --export=ALL,DIRECTION=taxonomy-short,PIPELINE_DIR="$PIPELINE_DIR",PROJECT_DIR="$PROJECT_DIR",CACHE_ROOT=/path/to/shared/quobyte/cache,JAVA_MODULE=openjdk/17.0.11_9,CONTAINER_MODULE=apptainer,CONTAINER_COMMAND=apptainer \
  "$PIPELINE_DIR/hpc/slurm_direction.sbatch"
```

References:

- [HPC@UCD Apptainer module and Slurm examples](https://docs.hpc.ucdavis.edu/software/apptainer/)
- [Farm resources and storage limits](https://docs.hpc.ucdavis.edu/farm/resources/)
- [nf-core pipeline/Nextflow version requirements](https://nf-co.re/pipeline_versions)

## Step 10: monitor and diagnose

Monitor the driver:

```bash
squeue -u "$USER"
tail -f logs/nextflow-<job-id>.out
tail -f logs/nextflow-<job-id>.err
```

Inspect Nextflow task history:

```bash
"$PIPELINE_DIR/.tools/nextflow" log
```

Important diagnostic files:

```text
.nextflow.log
results/<direction>/pipeline_info/execution_trace*.txt
results/<direction>/pipeline_info/execution_report*.html
results/<direction>/pipeline_info/execution_timeline*.html
work/<task-hash>/.command.sh
work/<task-hash>/.command.out
work/<task-hash>/.command.err
work/<task-hash>/.command.log
```

Common HPC failures:

- compute nodes cannot download containers or remote databases;
- Apptainer cache is not writable or not visible to compute nodes;
- `Cannot run program "sbatch"` because Slurm is absent from `PATH`, often
  after `module purge`; load the site's Slurm module and verify
  `command -v sbatch` before resuming;
- scratch quota or inode limit is exhausted;
- GTDB extraction creates too many files;
- a Slurm account/partition is missing;
- task memory requests exceed partition limits;
- the driver job ends before child jobs finish;
- raw-data paths exist on the login node but not compute nodes.

Fix the underlying issue, preserve `work`, then submit again with `--resume`.

## Step 11: finish and preserve provenance

After completion:

```bash
python3 "$PIPELINE_DIR/scripts/snapshot_project.py" \
  --project-dir "$PROJECT_DIR"
```

Retain:

- `config/project.json`;
- `config/resources.config`;
- input metadata and database inventories;
- nf-core `pipeline_info`;
- MultiQC reports;
- the provenance snapshot;
- Slurm driver logs;
- database release identifiers and checksums.

The `work` directory can be removed only after results have been checked and
the analysis no longer needs to be resumed. Follow the HPC's cleanup policy
rather than deleting active work.
