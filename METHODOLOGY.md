# Methodology

## Universe
14 Direct-Plan, Growth-option Flexi Cap schemes (`universe.py`, single source of truth). Codes are as supplied by the project author and are confirmed only by the run-time identity check (provider scheme name). The Nifty 50 index-fund proxy (code 120716) used for beta/alpha is validated the same way; if it fails, beta/alpha are reported as unavailable.

## Data preparation (`data_fetcher.py`)
Per fund: parse NAV rows, drop unparseable/non-positive/weekend rows and duplicate dates, sort. Daily return = `pct_change(fill_method=None)` on the fund's own observed NAVs. Return set to NaN if the gap to the previous observation exceeds 7 calendar days or |r| > 15%. Estimation window: last 1260 trading days of each fund. Funds with fewer than 252 valid returns are excluded and the dataset flagged incomplete.

## Fund statistics (`fund_metrics.py`)
- CAGR (calendar): (NAV_end/NAV_start)^(365.25/days) - 1; CAGR (log-daily): exp(252 mean ln(1+r)) - 1 (the optimiser's starting point)
- Volatility: sample std(r) x sqrt(252). Never floored, capped or adjusted. Values below 8% are flagged, not changed.
- Sharpe = (CAGR - 6.5%) / vol; Sortino uses downside deviation over all valid returns; max drawdown from observed NAVs
- Beta and Jensen alpha: daily regression on the proxy over commonly observed dates (>= 60 returns)

## Model inputs (`optimizer.py`)
Returns: log-daily CAGR per fund, capped at 30% (flagged), shrunk 25% toward 12%. Covariance: pairwise-complete sample covariance, simplified Ledoit-Wolf shrinkage to a scaled identity. These shrunk values (marked `*` in the UI) differ from raw statistics by design; both are exposed.

## Valuation rule
z = mean of z-scores of Nifty P/E and P/B against hard-coded historical mean/std. Equity share E = clip(0.70 - 0.10 clip(z, -2, 2), 0.50, 0.90). The remainder is split between debt, gold and cash by z. Defensive-asset returns, volatilities and correlations are assumptions in the code, not estimates from data.

## Optimisation
Maximise  R_p - 0.08 HHI - 0.30 x 0.002 x turnover  subject to: sum w = 1; 3% <= w_i <= 25%; portfolio vol <= 10% (equity-sleeve vol x E combined with assumed defensive legs); E in [50%, 90%]. Multi-start SLSQP (randomised starts) is used; this is **not** a Monte Carlo simulation of portfolio outcomes. Fallbacks, in order: minimum-volatility weights at the rule's E; reduce E in 0.5pp steps. Each candidate is projected onto the capped simplex, rounded to 6 decimals, and re-checked. Failure raises `OptimizationInfeasible`.

Turnover is measured against equal weights (the user's real holdings are unknown).

## Walk-forward backtest (genuine historical test)
For each calendar year Y: valuation signal = year Y-1 reading (lagged); estimation window = the 3 years ending 31 Dec Y-1; weights and E from the optimiser on that window only; evaluation = each fund's actual NAV return over Y, weights held, annual rebalancing. Benchmarks: same allocation with equal-weight funds, static 70/18/10/2, and Nifty 50. All annual frequency. Years that cannot be evaluated are listed with reasons.

Limits: debt/gold/cash legs and the Nifty series come from hard-coded annual tables that were **not verified** against primary sources; the valuation table's observation date is assumed to be year-end; only schemes alive today are included (survivorship bias); the number of evaluable years is bounded by the youngest funds' histories, so it may be short.

## Simulated scenario (not a backtest)
`/api/backtest-performance` applies the allocation rule to fixed return estimates plus an assumed excess return over Nifty. It is retained only to illustrate the rule and is labelled "simulated" in the API and UI.
