# Results

This directory contains the elicited belief artifacts for the paper.

## Naming convention

Model × prompt-family output directories are named:

    <model>-<prompt-family>-batch15

Despite the `batch15` suffix being historical (it refers to the R = 15
repeated-runs design), the current v4 panel also lives in directories
matching `*-elasticities-batch15`. The canonical marker of which
prompt-version a result set belongs to is the `prompt_version` field
inside each `runs.jsonl` record, **not** the directory name. Concretely:

- `*-elasticities-batch15/` → `prompt_version = "v4"` (main panel, 26 quantities)
- `*-armington-clarify-batch15/` → `prompt_version = "armington-clarify"` (Armington robustness probe),
  except `claude-opus-4.7-armington-clarify-batch15/`, whose 15 runs repeated the `v4` base prompt
  and are left out of Appendix Table A7
- `*-ies-clarify-batch15/` → `prompt_version = "ies-clarify"` (IES robustness probe)

Always read `runs.jsonl` if you need to be sure which prompt family a
directory came from.

## Generation scripts

- `scripts/run_v4_full_panel.py` — the main driver for the April models and the six
  July frontier additions (17 of the 31). Runs every (model, prompt-family) cell in an isolated subprocess so a hung
  provider call can be SIGKILLed without taking down the rest of the
  panel. `scripts/run_v4_new_models.py --models` covers the other 14.
- `scripts/run_v4_per_quantity.py` — the per-quantity fallback. For
  models where multi-quantity cells hang under the main driver, this
  script runs one subprocess per quantity and then merges the
  per-quantity outputs into the canonical `*-elasticities-batch15/`
  directory shape via `merge_per_quantity(...)`.

## Per-quantity fallback models

Four models went through the per-quantity fallback during the v4 panel
rerun because their multi-quantity cells hung under the main driver:

- `claude-sonnet-4.6`
- `claude-opus-4.7`
- `gemini-3.1-pro-preview`
- `grok-4.20`

Their merged directories have the same shape and the same cost columns
as the other models'.

Transient per-quantity staging dirs live at
`results/_perquantity_<model>_<batch>/` during a run and are consumed
by the merge step.

## July 2026 model additions

Six models released after the April rerun were elicited under the v4
prompts, with the revised clarifier wording on three quantities, in July 2026 via `scripts/run_v4_new_models.py`:

- `gpt-5.5` (OpenAI Chat Completions path)
- `claude-fable-5`, `claude-opus-4.8`, `claude-sonnet-5` (native
  Anthropic SDK path — structured outputs, no sampling parameters set,
  model-default thinking)
- `gemini-3.5-flash`, `grok-4.3` (LiteLLM path)

All six ran through the per-quantity fallback. Their `summary.csv` cost
columns sum the logged costs, but the 40 replacement requests for
`gpt-5.5` logged no cost; at list prices they would add about $1.39. The
Anthropic-path runs used four concurrent workers per quantity, one
request per run.

## Failed-run re-elicitation manifest

`failure-manifest.csv` records every run slot in the first six-model
July 2026 wave whose first attempt failed on an infrastructure error and was re-elicited as a
fresh draw: 58 runs across 15 (model, batch, quantity) cells, with the
error class and the replacement request IDs (traceable in each
directory's `requests.jsonl`). The 40 gpt-5.5 replacements ran at a
raised completion cap (1200 -> 8000 tokens), one run per request instead
of five: both capital-gains cells in full, after every first-attempt run
returned empty text, and 5 of 15 runs in two other cells. The other
models' cells replaced at most 4 of 15 runs under identical settings.
Failures in later waves are archived in each directory, not listed here.
`scripts/rerun_failed_runs.py` now also archives the failed records to
`failed-runs-archive.jsonl` inside the affected directory before
replacing them (the July round predates this and is reconstructed in
the manifest from appended request logs).
