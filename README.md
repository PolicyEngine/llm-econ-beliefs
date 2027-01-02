# LLM Econ Beliefs

This repository studies what large language models say they believe about canonical economic quantities.

The target is not simulated policy behavior. The target is elicited beliefs: point estimates, uncertainty, interpretation, and literature anchors for parameters that economists actually use in calibration, estimation, and policy analysis.

That includes quantities that show up in model environments such as OG-USA and OG-Core:

- Frisch elasticity of labor supply
- coefficient of relative risk aversion
- annual discount factor
- capital share
- elasticity of substitution between capital and labor
- tax-function or tax-response parameters

It also includes adjacent public-finance and macro parameters:

- elasticity of taxable income
- income elasticity of labor supply
- Armington elasticities
- TFP persistence

## Repo Layout

```text
.
├── llm_econ_beliefs/
│   ├── aggregate.py
│   ├── calibration.py
│   ├── distributions.py
│   ├── models.py
│   ├── parse.py
│   ├── prompts.py
│   ├── registry.py
│   ├── runner.py
│   └── data/quantities.toml
├── paper/
│   └── README.md
└── tests/
```

## Initial Design

Each model run is one elicited posterior over a named quantity. The current default prompt is a memory-only elicitation prompt with a fixed target interpretation, and it returns structured JSON with:

- `interpretation`
- `point_estimate`
- `quantiles.p05`
- `quantiles.p25`
- `quantiles.p50`
- `quantiles.p75`
- `quantiles.p95`
- `citations`
- `reasoning_summary`

The committed panel uses prompt version `v4`, which is also the default of `create_belief_prompt`. The command-line runner still defaults to `v2`; pass `--prompt-version v4` to match the panel. Runs under different prompt versions should not be pooled without an explicit robustness check.

Repeated runs are then pooled using the law of total variance:

`Var(theta) = E[Var(theta | run)] + Var(E[theta | run])`

That cleanly separates:

- stated within-run uncertainty
- instability across runs
- total pooled uncertainty

When run-level quantiles are available, the code reconstructs an approximate within-run distribution from those quantiles instead of assuming a symmetric interval around the point estimate.

Calibration lives in a separate module so the repo can support a second object without conflating it with raw elicitation:

- raw belief distributions from the model
- post-hoc recalibrated predictive distributions on resolved numeric tasks

The intended workflow is:

1. reconstruct a run-level distribution from elicited quantiles
2. pool runs into a model-level mixture distribution
3. evaluate that pooled distribution on held-out resolved numeric targets
4. optionally fit a PIT-based recalibrator and report calibrated predictive performance as a secondary result

## Quick Start

```bash
uv venv .venv
uv pip install -p .venv/bin/python -e ".[dev,providers]"
.venv/bin/python -m pytest
```

The core package has no runtime dependencies; the `providers` extra pulls in
`anthropic` (native Claude path) and `litellm` (Gemini/Grok paths).

```python
from llm_econ_beliefs import aggregate_beliefs, create_belief_prompt, get_quantity

quantity = get_quantity("labor_supply.frisch_elasticity.prime_age")
prompt = create_belief_prompt(quantity)
print(prompt)
```

```bash
python3 -m llm_econ_beliefs \
  --model sonnet \
  --runs 2 \
  --quantity labor_supply.frisch_elasticity.prime_age \
  --quantity household.relative_risk_aversion.crra \
  --output-dir results/sonnet-poc
```

```bash
python3 -m llm_econ_beliefs \
  --provider openai \
  --model gpt-5.4-mini \
  --runs 5 \
  --samples-per-request 5 \
  --temperature 1.0 \
  --quantity labor_supply.frisch_elasticity.prime_age \
  --output-dir results/gpt-5.4-mini-frisch-batch5
```

For OpenAI Chat Completions, `--samples-per-request` maps to the API's `n` parameter so repeated draws can share the prompt cost within a single request.

```bash
.venv/bin/python -m llm_econ_beliefs \
  --provider anthropic \
  --model claude-fable-5 \
  --runs 5 \
  --max-workers 4 \
  --quantity labor_supply.frisch_elasticity.prime_age \
  --output-dir results/claude-fable-5-frisch-batch5
```

The `anthropic` provider serves Claude Fable 5, Claude Opus 5, Claude Opus
4.8, and Claude Sonnet 5 through the official Anthropic SDK with structured
outputs (`output_config.format`). Requests to these models set no sampling
parameters; each model keeps its default thinking behavior
(always-on for Fable 5, adaptive for Opus 5 and Sonnet 5, off for Opus 4.8), and
`--max-workers` parallelizes repeated draws. Older Claude models
(Opus 4.7 and earlier) continue to run through the LiteLLM path used for the
April 2026 panel.

```bash
python3 -m llm_econ_beliefs.compare \
  --quantity labor_supply.frisch_elasticity.prime_age \
  --result-dir results/gpt-5.4-mini-frisch-batch5 \
  --result-dir results/claude-fable-5-frisch-batch5 \
  --output results/frisch-model-comparison.csv
```

When provider metadata is available, the experiment runner also writes request-level usage logs:

- `requests.jsonl`
- `requests.csv`

and appends aggregated usage columns to `summary.csv`, including prompt tokens, completion tokens, total tokens, and average total tokens per successful run.

For supported OpenAI models, the runner also estimates USD cost from logged token usage and writes request-level and summary-level cost columns. The current local pricing table is sourced from [OpenAI API Pricing](https://openai.com/api/pricing/) as of July 7, 2026 (`llm_econ_beliefs/pricing.py`).

```python
from llm_econ_beliefs import (
    CalibrationExample,
    evaluate_calibration,
    fit_pit_calibrator,
    mixture_distribution,
    piecewise_distribution_from_quantiles,
)

distribution = piecewise_distribution_from_quantiles(
    {"p05": 0.2, "p25": 0.35, "p50": 0.5, "p75": 0.8, "p95": 1.5}
)
examples = [CalibrationExample(distribution=distribution, observed_value=0.7)]
metrics = evaluate_calibration(examples)
calibrator = fit_pit_calibrator(examples)
calibrated_distribution = calibrator.calibrate_distribution(distribution)
print(metrics)
print(calibrated_distribution.quantile(0.5))
```

## Reproducing the v4 panel

### (a) From cached results

From a clean Git checkout, including a shallow clone, run the following
with Python 3.12 or later. No provider credentials, PolicyEngine installation
or microdata download is needed.

```bash
python3 scripts/reproduce_cached.py --check
```

The check copies the committed files into a temporary directory without Git
history, deletes the declared outputs there and rebuilds them. It compares
the results byte for byte and checks that the commit and tracked files stayed
unchanged. It rejects staged and untracked changes and hidden index flags.
Each build step runs without network access or child processes.

The [archive manifest](results/archive-manifest.json) records input hashes,
the 12,090 retained main-panel runs and a hash of each prompt wording. It
counts follow-ups, pilots and archived failures separately. The build checks
every run table and summary against the run and request logs, then regenerates
the registries, comparisons, correlates, manuscript tables and
[release metadata](release-metadata.json). It adds up the costs logged at the
time and doesn't re-price them. The `archive/` directory supplies the
historical wording and tool-use comparisons.

Table 4 and Appendix Table A13 use the frozen `results/top-rate-calibration.json`.
Appendix Table A12 replays the rounded values in `results/frozen/`. These inputs
come from the July 7, 2026 run on Populace US 2024. The PolicyEngine-US version
was not recorded. See the [calibration provenance](results/calibration-provenance.json)
and [paper build instructions](paper/README.md).

The cached build doesn't recalculate those inputs. The code that does is in
`paper/build_tables.py` at [commit `7998031`](https://github.com/PolicyEngine/llm-econ-beliefs/tree/7998031957d700135af5c2114886d971a229142b),
and the README at that commit gives the steps. It needs a PolicyEngine-US
installation. Because the original version is unknown, expect small differences
in Tables 4, 5, 7, A12 and A13.

To update the outputs in place, run `python3 scripts/reproduce_cached.py --write`
and review the diff. This leaves the evidence manifest intact. Run the tests
with the development dependencies installed. The separate prose check uses
full Git history to verify the correction note against earlier revisions.

```bash
python3 -m pytest
python3 scripts/verify_paper_prose.py
```

### (b) Re-elicit from scratch

Run the April v4 panel from scratch. This calls out to every April
provider and takes roughly 1–2 hours of wall time. It writes into the
committed result directories, so work in a copy of the repository. The full committed panel is
31 models × 26 quantities × 15 runs (12,090 main-panel runs) elicited
in six waves: the 11-model April wave via this driver (~$25 including clarify
probes), the
6-model July frontier wave (~$38 including clarify probes), the
5-model Chinese-lab wave through OpenRouter (~$29 at the account
level, including recovered failures; ~$16 of it in the request logs),
the 3-model GPT-5.6 wave
(request-level costs untracked), the late Grok 4.5, Kimi K3,
Gemini 3.6 Flash, and Claude Opus 5 additions ($2.71, $10.26 and $2.99
tracked for the first three; ~$11.30 estimated from logged tokens for
Claude Opus 5), and the August Qwen 3.8 Max and Inkling additions
($10.61 and $7.97 tracked). OpenRouter returns a cost with each request,
and the logs of all eight OpenRouter models carry it. Set provider API keys in your
environment first (`OPENROUTER_API_KEY` for the Chinese-lab models).
If any runs fail on infrastructure errors,
`scripts/rerun_failed_runs.py` re-elicits the failed slots in place
and archives the failed records; `scripts/check_panel_grid.py` is the
authoritative completeness check, and
`scripts/supervise_openweights.sh` loops recovery passes to a full
grid under a single-instance lock.

```bash
for model in gpt-5.4 gpt-5.4-mini gpt-5.4-nano claude-haiku-4.5 \
  claude-sonnet-4.6 claude-opus-4.7 gemini-3.1-pro-preview \
  gemini-3-flash-preview gemini-3.1-flash-lite-preview \
  grok-4.1-fast grok-4.20; do
  python3 scripts/run_v4_full_panel.py --only-model "$model"
done
```

Without `--only-model` the driver runs 17 models: these 11 and the six
July frontier additions. The other 14 panel models run through path (c).

Four premium models (`claude-sonnet-4.6`, `claude-opus-4.7`,
`gemini-3.1-pro-preview`, and `grok-4.20`) may need the per-quantity
fallback when multi-quantity cells hang under the main driver. Re-run
those four explicitly with:

```bash
python3 scripts/run_v4_per_quantity.py --model claude-sonnet-4.6
python3 scripts/run_v4_per_quantity.py --model claude-opus-4.7
python3 scripts/run_v4_per_quantity.py --model gemini-3.1-pro-preview
python3 scripts/run_v4_per_quantity.py --model grok-4.20
```

See `results/README.md` for the result-directory naming convention and
a note on the per-quantity fallback.

### (c) July and August 2026 model additions

Twenty models released after the April rerun extend the panel under
the same v4 prompts, with the clarifier wording revised for three
quantities after seven April models had run: the frontier updates (`gpt-5.5`,
`claude-fable-5`, `claude-opus-4.8`, `claude-sonnet-5`,
`gemini-3.5-flash`, `grok-4.3`), the Chinese-lab wave
(`deepseek-v4-pro`, `qwen-3.7-max`, `kimi-k2.6`, `glm-5.2`,
`minimax-m3`, served through OpenRouter), the GPT-5.6 family
(`gpt-5.6-sol`, `gpt-5.6-luna`, `gpt-5.6-terra`), the late July additions
(`grok-4.5`, `kimi-k3`, `gemini-3.6-flash`, `claude-opus-5`), and the
August additions (`qwen3.8-max`, `inkling`). The driver accepts any
panel model. It skips a batch that already holds its full grid under the
batch's own prompt version. Every committed batch does except
`results/claude-opus-4.7-armington-clarify-batch15`, whose 15 runs repeated
the base `v4` prompt, so running the driver on `claude-opus-4.7` calls the
provider for that batch and, once the 15 new runs are complete, overwrites
it. Both follow-up batches of `gemini-3-flash-preview` and
`gemini-3.1-pro-preview` hold failed runs: the driver skips them too, but
marks them `unresolved` and exits with status 1. To re-elicit a model,
work in a disposable checkout and first delete its
`results/<model>-elasticities-batch15`,
`results/<model>-armington-clarify-batch15`, and
`results/<model>-ies-clarify-batch15` directories. Then run:

```bash
.venv/bin/python scripts/run_v4_new_models.py --models <comma-separated-ids>
```

The driver uses the per-quantity fallback path for every cell (results
persist incrementally; completed cells are skipped on rerun) and
validates model ids against its provider table
(`PROVIDER_FOR_MODEL` in `scripts/run_v4_per_quantity.py`). The July Claude models run
through the native Anthropic SDK provider; the Chinese-lab models run
through OpenRouter in JSON mode, and the parser checks that each answer
holds an estimate and usable quantiles.

## Initial Quantity Set

The first registry is intentionally broad enough to support a paper that starts with labor-supply review parameters but can expand to model-calibration inputs used in OG-USA-style work.

Official OG-USA and OG-Core documentation that informed the initial quantity list:

- [Calibration of Macroeconomic Parameters — OG-USA](https://pslmodels.github.io/OG-USA/content/calibration/macro.html)
- [Exogenous Parameters — OG-USA](https://pslmodels.github.io/OG-USA/content/calibration/exogenous_parameters.html)
- [Model Parameters — OG-Core](https://pslmodels.github.io/OG-Core/content/intro/parameters.html)

## Dashboard

A small Next.js + Tailwind inspection app now lives in [dashboard/README.md](dashboard/README.md).

It reads the existing `results/` artifacts and lets you:

- switch among elasticity quantities
- compare model centers and intervals under pooled, REML, and Bayesian methods
- inspect run-level raw responses, quantiles, and citation anchors

Run it with:

```bash
cd dashboard
PATH=/opt/homebrew/bin:$PATH npm run dev
```
