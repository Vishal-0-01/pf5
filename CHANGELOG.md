# Change log (this revision)

1. **NAV preprocessing**: removed cross-fund forward fill; per-fund `pct_change(fill_method=None)`; gap and outlier returns excluded (not zero); pairwise-overlap covariance with explicit failure.
2. **Universe**: new `universe.py`; run-time identity validation per scheme; strict mode; consistent labels across code, synthetic data and frontend (frontend takes labels from the API).
3. **Fund metrics**: new `fund_metrics.py`, `/api/fund-metrics`, `/api/data-quality` with per-fund observation counts, date ranges, missing-day statistics. Low volatility is flagged, never altered.
4. **Optimiser**: weight projection, post-scaling re-validation, `OptimizationInfeasible`, HTTP 422 on failure; every status is genuine.
5. **Backtest**: new walk-forward on actual NAV returns with lagged signal; the old proxy-return model is kept only as a labelled simulated scenario.
6. **Cache/synthetic**: fingerprinted, TTL-limited cache; synthetic data opt-in and labelled; 503 instead of silent fallback; source/date/period in `/health` and `/api/data-quality`.
7. Fixed in this revision: the earlier patch (not the original upload) referenced an undefined variable in `run_performance_backtest`, which raised a NameError that `app.py`'s try/except hid. Fixed and covered by a test. The synthetic covariance generator was also not positive definite; fixed.

# Revision 2: walk-forward "Eigenvalues did not converge"

**Reproduced (fixtures, before the fix):** (a) a non-finite covariance (one overflowing return) passed the NaN-only check and reached `numpy.linalg.eigvalsh`, which raised `LinAlgError: Eigenvalues did not converge`; (b) the walk-forward caught only `InsufficientDataError` and `OptimizationInfeasible`, so a failure in ANY training window aborted the whole backtest.
**Not reproduced:** the exact trigger in the deployed data. Staggered inception dates, random NaN patterns, identical and constant series (3,000 fuzz cases) never produced the error. Read `/api/data-quality` -> `component_errors` (and `skipped_years[].covariance_health` in `/api/backtest-walkforward`) after redeploying to see the real matrix.

Changes (`optimizer.py`, `app.py`, small text additions in `frontend/index.html`):
1. `cov_health()`: NaN/inf counts, asymmetry, diagonal range, extreme eigenvalues.
2. Inf/non-finite returns or covariance rejected up front with a clear `InsufficientDataError`.
3. `_eigvalsh_safe()`: numpy, then scipy LAPACK drivers evr/evx/ev. `repair_covariance()`: symmetrise, then variance-preserving PD repair (eigenvalue clipping on the correlation matrix, unit-diagonal rescale), eigen-free Cholesky fallback. Volatilities are unchanged by the repair.
4. Walk-forward: every window wrapped; a failed window is listed in `skipped_years` with year, exception, funds, matrix health; other years still run. Per-year covariance diagnostics added to `per_year`.
5. `app.py` returns the real exception text and traceback instead of a generic message.
6. Drawdown/volatility now carry an explicit basis statement. The simulated scenario's 0.00% drawdown is arithmetic: the series uses year-end values only and no calendar year was negative (Nifty 2015 was -4%, but the scenario adds a positive alpha and defensive legs). It is not evidence of no intra-year loss.
