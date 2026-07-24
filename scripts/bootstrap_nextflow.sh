#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tool_dir="${project_dir}/.tools"
nextflow_version="${NXF_VERSION:-26.04.2}"
nextflow_path="${tool_dir}/nextflow"
download_url="https://github.com/nextflow-io/nextflow/releases/download/v${nextflow_version}/nextflow"

mkdir -p "${tool_dir}"
if [[ -e "${nextflow_path}" ]]; then
    echo "Nextflow already exists at ${nextflow_path}"
    "${nextflow_path}" -version
    exit 0
fi

echo "Downloading Nextflow ${nextflow_version} to ${nextflow_path}"
curl --fail --location --show-error --silent \
    --output "${nextflow_path}" "${download_url}"
chmod 0755 "${nextflow_path}"
"${nextflow_path}" -version
