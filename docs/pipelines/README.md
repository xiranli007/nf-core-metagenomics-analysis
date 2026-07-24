# Pipeline instruction index

These guides describe exactly where each pipeline is configured in an
independent research project, how metadata are transformed, what command the
reusable launcher constructs, and where results are written.

- [Taxonomic profiling: nf-core/taxprofiler](TAXPROFILER.md)
- [Assembly and MAG recovery: nf-core/mag](MAG.md)
- [AMR and targeted functional screening: nf-core/funcscan](FUNCSCAN.md)
- [Changing pipeline parameters and embedded-tool arguments](../PARAMETERS_AND_TOOL_ARGUMENTS.md)
- [Smoke tests, containers, and HPC operation](../RUNNING_ENVIRONMENTS.md)

All examples assume:

```bash
export PIPELINE_DIR=/path/to/nf-microbiome-analysis
export PROJECT_DIR=/path/to/studies/study-alpha
```

Unqualified project paths such as `config/project.json`, `metadata/`, and
`results/` are under `PROJECT_DIR`. Launcher code, example CSVs, and the local
Nextflow executable are under `PIPELINE_DIR`. Initialize each project once:

```bash
python3 "$PIPELINE_DIR/bin/metagenome.py" init-project "$PROJECT_DIR"
```

All examples use the pinned pipeline versions in
`$PROJECT_DIR/config/project.json`.
Persistent parameters belong in the appropriate `analysis.<pipeline>.extra_args`
array. Use `plan` to print the final command before using `run`.

The viralmetagenome direction remains available in the launcher, but a detailed
pipeline chapter is intentionally omitted.
