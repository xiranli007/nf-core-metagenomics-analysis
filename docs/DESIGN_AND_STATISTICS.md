# Experimental design and statistical assumptions

## Experimental unit

The default experimental unit is one biological specimen identified by
`sample`. Multiple lanes, flow cells, or resequencing runs with the same sample
are technical replicates. They are merged for sequence processing and must not
increase the statistical sample size.

If several specimens come from the same `subject`, observations are repeated
measures rather than independent replicates. A downstream model should block on
subject or include an appropriate random effect. Paired or longitudinal designs
must retain the pairing and time ordering.

The `group` column is computational metadata for nf-core/mag co-binning. It is
not the treatment group and should not be used as a shortcut for the
experimental condition.

## Core assumptions to decide before inference

- The biological specimens, not reads or contigs, are the units sampled from
  the target population.
- Treatment allocation, sampling, extraction, library preparation, and
  sequencing batch are not perfectly confounded.
- Negative and positive controls are processed consistently with study samples.
- Filtering thresholds and excluded samples are defined without using the
  desired outcome.
- Database and pipeline versions are fixed within an analysis.

## Abundance data

Microbial relative abundances are compositional: increasing one feature can
make another feature's proportion decrease without an absolute biological
change. Avoid applying ordinary t-tests independently to raw proportions.
Choose a method appropriate to the question, depth, zero structure, repeated
measures, and availability of absolute-load measurements.

Taxonomic classifiers and profilers can disagree because their databases,
reference targets, and assignment strategies differ. Analyze each tool's
profile as a separate sensitivity analysis unless a prespecified harmonization
method is justified.

## MAGs and assembly

Assembly success depends strongly on sequencing depth, community complexity,
strain heterogeneity, and co-assembly choices. A recovered MAG is not an
independent biological replicate. Completeness, contamination, redundancy, and
read coverage should be reviewed before presence/absence or abundance analyses.

Co-assembly changes the assembly unit. Pooling by condition can entangle group
membership with assembly success and should not be enabled automatically.

## AMR and functional genes

Funcscan calls on assembled sequences measure detectable gene presence under
specific database and threshold choices. They do not by themselves measure:

- phenotypic antimicrobial resistance;
- transcription or activity;
- host organism with certainty when a gene is on an unbinned contig;
- comparable abundance across samples with different sequencing depth.

For quantitative resistome analysis, define how reads are mapped to genes,
handled for multi-mapping, normalized for gene length and library size, and
filtered for coverage. Report database versions and screen thresholds.

## What this scaffold intentionally does not automate

It does not choose a hypothesis test, covariates, significance threshold, or
multiple-testing strategy. Those choices depend on the study design and
scientific endpoint. Add a version-controlled Python analysis script after the
design, contrasts, and primary outcome are known; add an R equivalent when a
specialized ecological or mixed-model package is scientifically useful.
