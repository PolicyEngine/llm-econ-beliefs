Note: Spearman rank correlations between the PolicyBench within-$1 rate (PolicyEngine/policybench dashboard-data-20260805, US, no-tools) and per-model elicitation outcomes, with raw two-sided permutation p-values (20,000 draws, fixed seed; exact when n <= 8) plus Holm and Benjamini-Hochberg adjustments across the eight non-derived tests spanning both predictors. The top-rate row is the same ETI hypothesis under a monotone transformation, not an additional test. Descriptive: models differ in organization, training and serving path together, so these are cross-family associations, not causal effects.

| Predictor | Outcome | Models | Spearman rho | Raw permutation p | Holm-adjusted p | BH-adjusted p | Family size | Derived |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tax within-$1 (domain-matched) | Mean \|center\|, labor-and-tax | 28 | 0.074 | 0.704 | 1.000 | 0.805 | 8 | no |
| Tax within-$1 (domain-matched) | Mean \|center\|, macro-and-trade | 28 | 0.237 | 0.223 | 1.000 | 0.446 | 8 | no |
| Tax within-$1 (domain-matched) | Avg interval-width rank (1 = tightest) | 28 | -0.254 | 0.193 | 1.000 | 0.446 | 8 | no |
| Tax within-$1 (domain-matched) | ETI pooled median | 28 | -0.420 | 0.026 | 0.189 | 0.105 | 8 | no |
| Tax within-$1 (domain-matched) | Implied optimal top rate (%) — derived, monotone transform of ETI — not an additional test | 28 | 0.420 | 0.026 | 0.189 | 0.105 | 8 | yes |
| Overall within-$1 (leaderboard headline) | Mean \|center\|, labor-and-tax | 28 | 0.014 | 0.942 | 1.000 | 0.942 | 8 | no |
| Overall within-$1 (leaderboard headline) | Mean \|center\|, macro-and-trade | 28 | 0.118 | 0.546 | 1.000 | 0.728 | 8 | no |
| Overall within-$1 (leaderboard headline) | Avg interval-width rank (1 = tightest) | 28 | -0.167 | 0.394 | 1.000 | 0.630 | 8 | no |
| Overall within-$1 (leaderboard headline) | ETI pooled median | 28 | -0.427 | 0.024 | 0.189 | 0.105 | 8 | no |
| Overall within-$1 (leaderboard headline) | Implied optimal top rate (%) — derived, monotone transform of ETI — not an additional test | 28 | 0.427 | 0.024 | 0.189 | 0.105 | 8 | yes |
