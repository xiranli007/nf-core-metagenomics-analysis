#!/usr/bin/env bash
#SBATCH --job-name=nf-metagenome
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=7-00:00:00
#SBATCH --output=logs/nextflow-%j.out
#SBATCH --error=logs/nextflow-%j.err

set -euo pipefail

# Required analysis locations and direction.
pipeline_dir="${PIPELINE_DIR:?Set PIPELINE_DIR to the reusable setup repository}"
project_dir="${PROJECT_DIR:?Set PROJECT_DIR to the research project directory}"
direction="${DIRECTION:?Submit with DIRECTION set to a launcher direction}"
cache_root="${CACHE_ROOT:-${SCRATCH_ROOT:-}}"
: "${cache_root:?Set CACHE_ROOT to shared, compute-visible cache storage}"

# Module names are site-specific. Leave either variable empty when the
# executable is already available in the submitted environment.
java_module="${JAVA_MODULE:-}"
container_module="${CONTAINER_MODULE:-}"
container_command="${CONTAINER_COMMAND:-apptainer}"

if [[ -n "${java_module}" || -n "${container_module}" || "${PURGE_MODULES:-0}" == "1" ]]; then
  type module >/dev/null 2>&1 || {
    echo "ERROR: module command is unavailable in this job" >&2
    exit 2
  }
fi
if [[ "${PURGE_MODULES:-0}" == "1" ]]; then
  module purge
fi
if [[ -n "${java_module}" ]]; then
  module load "${java_module}"
fi
if [[ -n "${container_module}" ]]; then
  module load "${container_module}"
fi

command -v java >/dev/null 2>&1 || {
  echo "ERROR: Java is not available" >&2
  exit 2
}
command -v "${container_command}" >/dev/null 2>&1 || {
  echo "ERROR: ${container_command} is not available" >&2
  exit 2
}

java -version
"${container_command}" --version
if [[ -x "${pipeline_dir}/.tools/nextflow" ]]; then
  "${pipeline_dir}/.tools/nextflow" -version
elif command -v nextflow >/dev/null 2>&1; then
  nextflow -version
else
  echo "ERROR: Nextflow is not available" >&2
  exit 2
fi

export NXF_HOME="${cache_root}/nextflow-home"
export NXF_APPTAINER_CACHEDIR="${cache_root}/nextflow-apptainer-cache"
export NXF_SINGULARITY_CACHEDIR="${cache_root}/nextflow-apptainer-cache"
export APPTAINER_CACHEDIR="${cache_root}/apptainer-cache"
export APPTAINER_TMPDIR="${cache_root}/apptainer-tmp"
export SINGULARITY_CACHEDIR="${cache_root}/apptainer-cache"
export SINGULARITY_TMPDIR="${cache_root}/apptainer-tmp"

mkdir -p "${project_dir}/logs"
mkdir -p \
  "${NXF_HOME}" \
  "${NXF_APPTAINER_CACHEDIR}" \
  "${APPTAINER_CACHEDIR}" \
  "${APPTAINER_TMPDIR}"
cd "${project_dir}"

python3 "${pipeline_dir}/bin/metagenome.py" \
  --project-dir "${project_dir}" \
  run "${direction}" --yes --resume
