# Flexi-Cap Portfolio Optimizer

Valuation-aware portfolio construction for 14 Direct-Growth Flexi Cap mutual funds:
Markowitz mean-variance optimisation, a Nifty P/E-P/B valuation overlay for the equity share,
a 10% portfolio-volatility ceiling, and a historical walk-forward backtest on actual fund NAVs.

Built by Vishal Singh. Research prototype, not investment advice.

## What it does and does not claim

| Output | Nature |
|---|---|
| Fund statistics (CAGR, vol, Sharpe, Sortino, beta, alpha, max drawdown) | Historical, computed from each fund's own observed NAVs |
| `/api/backtest-walkforward` | **Historical backtest** on actual NAV returns, weights from the preceding 3-year window only |
| `/api/backtest-performance` | **Simulated scenario**, NOT historical (fixed return estimates). Labelled as such everywhere |
| `/api/backtest` (allocation history) | Valuation-rule allocation by year; no returns |
| Synthetic data | Only if `ALLOW_SYNTHETIC=1`; labelled `SYNTHETIC ILLUSTRATIVE` in every response and in the UI |

## Data integrity rules

1. **No forward-fill across funds.** Returns are computed per fund from its own NAV dates with `pct_change(fill_method=None)`. A missing day never becomes a zero return. Returns over gaps longer than 7 calendar days and daily moves above 15% are excluded (set to NaN, counted in diagnostics).
2. **Covariance from valid overlap only**: pairwise-complete observations, minimum 60 overlapping returns per pair, otherwise an explicit `InsufficientDataError`.
3. **Scheme identity is verified at run time** against the name the provider returns (AMC name, Flexi Cap, Direct, Growth; IDCW/Regular/FoF/debt/etc. rejected). Missing or mismatching names are rejected. By default (`STRICT_UNIVERSE=1`) any rejection or fetch failure makes the whole dataset unavailable (HTTP 503) instead of running on a partial universe.
4. **No silent synthetic fallback.** Live failure gives `503` and a diagnostic report. Synthetic data need the explicit `ALLOW_SYNTHETIC=1`.
5. **Optimiser never returns infeasible weights.** Every candidate is re-validated after rounding and scaling (sum = 1, 3% <= w <= 25%, equity 50-90%, portfolio vol <= 10%). If none passes, `/api/optimize` returns HTTP 422 with `constraint_ok: false` and the minimum achievable volatility.
6. **Cache** (`state_cache.pkl`) is keyed to a fingerprint of the source files, scheme codes and model parameters, expires after `CACHE_TTL_HOURS` (default 24), and is never written for synthetic or failed states. `DISABLE_CACHE=1` turns it off.

## Endpoints

`/health` · `/api/funds` · `/api/fund-metrics` · `/api/data-quality` · `/api/diagnostics` · `/api/optimize?pe=&pb=` · `/api/frontier` · `/api/backtest` · `/api/backtest-performance` · `/api/backtest-walkforward` · `/api/meta`

`/api/data-quality` exposes, per fund: provider scheme name, code, identity result, observation count, first/last date, missing business days, excluded returns, plus source, retrieval time and dataset completeness.

## Run

```bash
pip install -r requirements.txt
python app.py                  # http://localhost:5000 ; frontend served from /
```
Environment: `STRICT_UNIVERSE` (1), `ALLOW_SYNTHETIC` (0), `CACHE_TTL_HOURS` (24), `DISABLE_CACHE` (0).
Frontend `API_BASE` (top of the script in `frontend/index.html`) points to the deployed backend.

## Verify a fund yourself

```bash
python tools/verify_fund.py 148990 --label ICICI      # needs network access to api.mfapi.in
```
Prints the provider's scheme name, identity result, observation count/range, and CAGR / volatility / max drawdown computed independently of the app, next to the app's own numbers.

## Tests

```bash
pip install -r requirements-dev.txt
pytest tests -q                                   # 57 tests, ~2 min
CHARTJS_PATH=/path/to/chart.umd.js python tests/e2e_frontend.py   # browser check
```
Tests use a fake provider with **synthetic fixtures** (they test the logic, not real fund performance).
See `docs/METHODOLOGY.md` for the model and `docs/CHANGELOG.md` for what changed and what remains unverified.
