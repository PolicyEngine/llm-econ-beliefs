Note: The Appendix A9 implied-tau bootstrap (1,000 draws, fixed seed, tau = -rho / (1 - rho) with rho = epsilon_taxrate / epsilon_netoftax) applied separately to each wording's 15 tax-rate and 15 net-of-tax-rate runs for the four models elicited under both v4 clarifier wordings. Bands as in Appendix Table A9: LTCG-rate [0.15, 0.37], ordinary-income-rate (0.37, 0.55]. All eight model-wording cells are sign-consistent (tax-rate median < 0 < net-of-tax median), so the identity's premise holds throughout. Each share is taken over the draws that give a finite tau; Gemini 3.1 Pro's original wording is the only cell with undefined draws (78 of 1,000). See the Table A18 note for the harness-path confound.

| Model | Original implied tau median [90%] | Original share in (0, 1) | Original band | Revised implied tau median [90%] | Revised share in (0, 1) | Revised band | Tau median change |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Opus 4.7 | 0.500 [0.500, 0.500] | 100% | ordinary-income-rate consistent | 0.500 [0.500, 0.500] | 100% | ordinary-income-rate consistent | 0 |
| Claude Sonnet 4.6 | 0.123 [0.123, 0.167] | 100% | plausible sign, outside bands | 0.167 [0.167, 0.189] | 100% | LTCG-rate consistent | 0.044 |
| Gemini 3.1 Pro | 0.545 [0.375, 3.500] | 88% | ordinary-income-rate consistent | 0.259 [0.200, 0.483] | 100% | LTCG-rate consistent | -0.286 |
| Grok 4.20 | 0.455 [0.400, 0.500] | 100% | ordinary-income-rate consistent | 0.417 [0.348, 0.478] | 100% | ordinary-income-rate consistent | -0.038 |
