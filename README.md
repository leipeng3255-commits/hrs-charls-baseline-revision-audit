# Retrospective revision of baseline chronic disease histories

This repository accompanies a cross-national audit of RAND HRS and Harmonized CHARLS. The analysis compares the disease history available at the baseline interview with the history subsequently released for that same interview. It estimates how changes in both directions affect mortality and nonfatal outcomes.

## Ethics

The original Health and Retirement Study was approved by the Institutional Review Board at the University of Michigan, and the China Health and Retirement Longitudinal Study was approved by the Biomedical Ethics Review Committee of Peking University. Participants provided informed consent in each parent study. Because this secondary methodological analysis used only publicly available, de-identified data, it was granted an exemption from institutional ethics review by Suzhou University (Suzhou, Anhui, China).

## Data-source acknowledgments

The University of Michigan conducts the Health and Retirement Study (HRS) with funding from the National Institute on Aging (NIA) under grants U01AG009740 and R01AG073289. The RAND Center for the Study of Aging developed the RAND HRS Longitudinal File 2022 (V1) with funding from the NIA and the Social Security Administration. At Peking University, the National School of Development directed the baseline China Health and Retirement Longitudinal Study (CHARLS), and the Institute for Social Science Survey ran it. Peking University, the National Natural Science Foundation of China, the NIA, and the World Bank supported CHARLS. We used the Harmonized CHARLS dataset, codebook, and creation code (Version D, June 2021) from the Gateway to Global Aging Data (https://g2aging.org/). NIA grants R01 AG030153, RC2 AG036619, and R03 AG043052 supported this work by the Gateway. We thank the participants, interviewers, and data curation teams of both studies.

## Quick start with synthetic data

1. Extract the release and enter the directory containing `run_all.sh`. Use Python 3.11 or newer, R, a C++ toolchain for Rcpp and Bash on a Unix-like system. The smoke test uses only Python's standard library and the R packages listed below.
2. Install the R dependencies in your own R library: `Rscript -e 'install.packages(c("survival","data.table","Rcpp","jsonlite"), repos="https://cloud.r-project.org")'`.
3. Run `bash run_all.sh --smoke-test`. It verifies the distributed checksums, generates synthetic families in a temporary directory, fits piecewise exponential and competing-risk models, checks the paired household variance and reconciles both components of the change. A successful run prints PASS. To keep your own JSON log, set `SYNTHETIC_AUDIT_LOG` to a new path outside the repository.

## Reproduce the study with authorized data

Obtain the releases and original survey modules through the respective HRS, RAND, Gateway to Global Aging Data and CHARLS access processes. Use the release identifiers, relative filenames and SHA-256 values in `config/source_layout.json`. Place the listed files under one read-only input directory, using the paths shown after `00_isolated_raw/`. The listed wave-prefixed filenames identify the corresponding original modules. Keep raw data, private caches and generated study outputs on storage approved for the data.

Use R 4.6.1 for full reproduction, including mice, survival, data.table, Rcpp and jsonlite. Install Python packages with `python3 -m pip install numpy pandas scipy pyarrow pyreadstat statsmodels matplotlib openpyxl python-docx lxml pillow pymupdf pypdf pdfplumber rarfile xlsxwriter`. Install LibreOffice and make `soffice` and `Rscript` available on PATH. Set `ANALYSIS_PYTHON` if your interpreter is not named python3. Use an external writable work directory with space for derived data, temporary files and model fits. Each invocation creates a new private subdirectory and prints its location.

Copy `config/paths.example.json` to `config/paths.json` and replace the example directories, or set `HRS_CHARLS_RAW`, `HRS_CHARLS_CACHE` and `HRS_CHARLS_WORKDIR`. Relative paths in the configuration resolve from the repository root. Only the input used by the selected mode is required.

- `bash run_all.sh --full` verifies the raw release fingerprints, reconstructs baseline histories, builds cohorts, fits the original models and renders the tables, figures and manuscripts. The private workspace receives the outputs. The original files must be read-only.
- `bash run_all.sh --from-cache` accepts a private, matching Gate 1–4 project cache containing the manifests, audited inputs, derived cohort files and aggregate tables. It verifies the scientific input digests and renders the publication files in a fresh workspace. Distributed code uses its own release checksums. OS sidecar files are excluded from the portable cache check.
- `audit_summary/` contains the synthetic test record, editorial and numerical audits, and the SHA-256 inventory of this distribution. The inventory excludes itself. The real-data full pipeline requires separate data access. The validation shipped here used cached manuscript outputs and a new synthetic test.

## Extract prospective baselines independently

In R, source `tools/extract_prospective_baseline/hrs_reconstruct_prospective_baseline.R` and call `hrs_prospective(ever, flag)` with the same disease and wave, for example the numeric fields `r10hibpe` and `r10hibpf`. Preserve unknown values. With the original CHARLS wave 1 health module, source `charls_extract_raw_baseline_and_fix_dyslip.R` and call `charls_w1(health$ID, health$da007_2_)`. Keep IDs as strings. The same file contains a release-specific correction for a copy of the Version D syntax. Record the source hash before applying it.

The two matching Stata do-files operate on investigator-supplied data already in memory. Open a working copy of the corresponding wave, check the release and variable labels, and run the example do-file from `tools/extract_prospective_baseline/`. The HRS example reconstructs hypertension. The CHARLS example extracts wave 1 dyslipidemia. Inspect the resulting field before saving to a new private dataset.

## Archiving and citation

Use the MIT license for software and CC BY 4.0 for documentation and aggregate tables. CITATION.cff and .zenodo.json list the authors, affiliations and funding.

Software release v1.0.0: https://github.com/leipeng3255-commits/hrs-charls-baseline-revision-audit/releases/tag/v1.0.0 — https://doi.org/10.5281/zenodo.25084884
