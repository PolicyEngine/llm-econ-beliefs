# Paper

Canonical manuscript: `paper.qmd`.

Supporting files:

- bibliography: `references.bib`
- Quarto project file: `_quarto.yml`
- build script for all data-derived tables: `build_tables.py`
- main-text tables: `tables/model-overview-labor-tax.md`, `tables/model-overview-macro-trade.md`, `tables/benchmark-comparison-labor-tax.md`, `tables/toy-top-rate-labor-tax.md`, `tables/income-signfix-delta.md`
- appendix tables: `tables/stability-appendix.md`, `tables/pooling-robustness-appendix.md`, `tables/leave-one-provider-out-appendix.md`, `tables/quantile-rule-appendix.md`, `tables/tool-use-appendix.md`, `tables/grok-failures-appendix.md`, `tables/quantity-disagreement.md`, `tables/armington-clarify-delta.md`, `tables/ies-clarify-delta.md`, `tables/flat-tax-demogrant-appendix.md`
- simulation-facing tables: `tables/model-overview-simulation.md`, `tables/quantity-disagreement-simulation.md`
- referee reports used during revision: `referee-reports/`

## Cached manuscript reproduction

Run these commands from the repository root with Python 3.12 or later. The
second command needs full Git history to verify the correction note.

```bash
python3 scripts/reproduce_cached.py --check
python3 scripts/verify_paper_prose.py
```

The dependency-free check rebuilds the analysis outputs in a temporary
source copy and compares them with the committed bytes. Use `--write`
to update outputs intentionally, then review and commit the diff before
running `--check`. To rebuild just the tables from existing results,
run `python3 paper/build_tables.py`.

Table 4 and Appendix Table A13 use the frozen `results/top-rate-calibration.json`.
Appendix Table A12 replays the rounded CSV in `results/frozen/`.
`results/calibration-provenance.json` records their SHA-256 hashes, the
July 7, 2026 run date and the Populace US 2024 build identified in the
correction note. The PolicyEngine-US version was not recorded.

The builder stops if the calibration is missing or changed. It never runs
PolicyEngine or substitutes a default Pareto parameter. The reserved
`--fresh-calibration` option exits before writing any files.

To recalculate the calibration and the flat-tax table from PolicyEngine-US
microdata, check out [commit `7998031`](https://github.com/PolicyEngine/llm-econ-beliefs/tree/7998031957d700135af5c2114886d971a229142b)
and follow the steps in its top-level README. The code is in `paper/build_tables.py`, in
`estimate_policyengine_top_tail_pareto_parameter` and
`estimate_policyengine_flat_tax_demogrant_frontier`.

## Render verification

Render from a checkout whose absolute path has no dot-directory. Quarto
skips project files under one (for example `.claude/worktrees/...`), so
`_quarto.yml` is ignored and the output loses its table of contents,
section numbers and bibliography. `scripts/sync_paper_embed.sh` refuses
such a render. The published files come from Quarto 1.9.36. Another version
can change how citations look throughout (1.7.23 does).

From the repository root, with Quarto and TeX on your `PATH`, run both
formats explicitly after changing the prose or tables.

```bash
quarto render paper/paper.qmd --to html
quarto render paper/paper.qmd --to pdf
bash scripts/sync_paper_embed.sh
```

Inspect the changed PDF pages and update `PAPER_VERSION` in
`dashboard/src/app/paper/page.tsx` when syncing the render. HTML and PDF
files are outside the cached build's byte comparison.

## Core question

If you ask a frontier LLM for a canonical economic parameter, what prompt-conditioned response distribution does it produce?

That distribution has at least four parts:

- a central estimate
- an uncertainty interval
- a choice of interpretation when the parameter name is ambiguous
- a set of literature anchors it claims to rely on

## Initial parameter families

- labor supply
- household preferences
- production
- taxation
- trade
- macro persistence and growth

## Calibration appendix

Calibration lives in the repo but is secondary to raw elicitation.

- main text: raw elicited distributions over economic quantities
- methods appendix or secondary section: post-hoc calibration on resolved numeric tasks

The default calibration object is the pooled predictive distribution, not the uncertainty around a latent consensus mean. Good default losses and diagnostics are pinball loss for elicited quantiles, weighted interval score for central intervals, and PIT diagnostics with empirical-PIT recalibration for full pooled CDFs.

Raw distributions stay primary; calibrated distributions are a secondary, externally corrected object.
