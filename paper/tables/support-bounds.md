Note: Registry support bounds used for quantile-bin reconstruction, tail extrapolation, and the transforms behind the REML and Bayesian estimators. Unbounded sides use a tail-extrapolation rule that extends 0.25 x the adjacent inter-quantile gap beyond the elicited p05/p95. A bound is not a hard limit: when a run states a p05 or p95 outside it, the reconstruction keeps the stated value.

| Quantity | Quantity id | Lower support | Upper support |
| --- | --- | --- | --- |
| Annual discount factor | household.annual_discount_factor | 0 | 1 |
| Intertemporal elasticity of substitution | household.intertemporal_elasticity_of_substitution | 0 | 5 |
| Coefficient of relative risk aversion | household.relative_risk_aversion.crra | 0 | 50 |
| Employment participation elasticity of single mothers | labor_supply.extensive_margin.single_mothers | -1 | 5 |
| Frisch elasticity of labor supply | labor_supply.frisch_elasticity.prime_age | 0 | 10 |
| Income elasticity of labor supply | labor_supply.income_elasticity.prime_age | -2 | 1 |
| Uncompensated wage elasticity of labor supply | labor_supply.marshallian_wage_elasticity.prime_age | -2 | 4 |
| Substitution elasticity of labor supply in a tax-benefit simulation | labor_supply.policy_response.substitution_elasticity.all | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 1 | labor_supply.policy_response.substitution_elasticity.primary.decile_1 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 10 | labor_supply.policy_response.substitution_elasticity.primary.decile_10 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 2 | labor_supply.policy_response.substitution_elasticity.primary.decile_2 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 3 | labor_supply.policy_response.substitution_elasticity.primary.decile_3 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 4 | labor_supply.policy_response.substitution_elasticity.primary.decile_4 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 5 | labor_supply.policy_response.substitution_elasticity.primary.decile_5 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 6 | labor_supply.policy_response.substitution_elasticity.primary.decile_6 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 7 | labor_supply.policy_response.substitution_elasticity.primary.decile_7 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 8 | labor_supply.policy_response.substitution_elasticity.primary.decile_8 | 0 | 5 |
| Primary-earner substitution elasticity in a tax-benefit simulation, decile 9 | labor_supply.policy_response.substitution_elasticity.primary.decile_9 | 0 | 5 |
| Secondary-earner substitution elasticity in a tax-benefit simulation | labor_supply.policy_response.substitution_elasticity.secondary | 0 | 5 |
| TFP persistence | macro.tfp_persistence.ar1 | 0 | 1 |
| Elasticity of substitution between capital and labor | production.capital_labor_substitution | 0 | 10 |
| Capital share in production | production.capital_share | 0 | 1 |
| Capital gains realizations elasticity | tax.capital_gains_realizations.elasticity | -10 | 2 |
| Capital gains realizations elasticity (net-of-tax-rate convention) | tax.capital_gains_realizations.elasticity.net_of_tax_rate | -2 | 10 |
| Elasticity of taxable income | tax.elasticity_of_taxable_income.top_earners | -1 | 5 |
| Armington elasticity | trade.armington_elasticity.import_domestic | 0 | 20 |
