import numpy as np, pandas as pd, pytest
from fakes import FakeProvider, make_nav, raw_from, NAMES
import data_fetcher as DF, optimizer as O, universe as U, app as A

STARTS = ["2013-01-02"]*7 + ["2019-12-02", "2018-01-02", "2013-01-02", "2020-06-01", "2013-01-02", "2015-04-01", "2022-09-01"]

@pytest.fixture(scope="module")
def staggered_ds():
    """14 synthetic funds with staggered inception dates (like real schemes) to 2026-11-20."""
    prov = FakeProvider(n=1500)
    rng = np.random.default_rng(5)
    cidx = pd.bdate_range("2013-01-02", "2026-11-20"); common = pd.Series(rng.normal(0, .009, len(cidx)), index=cidx)
    for i, (lab, spec) in enumerate(U.SCHEME_SPECS.items()):
        idx = pd.bdate_range(STARTS[i], "2026-11-20")
        nav = make_nav(len(idx), seed=30 + i, start=STARTS[i], common=common.reindex(idx).values)
        prov.raw[spec["code"]] = raw_from(nav, NAMES[lab], spec["code"])
    return DF.fetch_nav_data(mf=prov)

def test_staggered_walkforward_completes_all_years(staggered_ds):
    wf = O.run_walk_forward_backtest(staggered_ds["nav_full"])
    assert "error" not in wf
    assert wf["years"] == list(range(2016, 2025))
    assert [s["year"] for s in wf["skipped_years"]] == [2015]          # no valuation reading for 2014
    for k in ("cagr", "max_drawdown", "volatility", "sharpe"):
        assert np.isfinite(wf[k])
    for p in wf["per_year"]:
        assert p["covariance"]["min_pair_overlap"] >= O.MIN_OVERLAP_OBS
        assert abs(sum(p["weights"].values()) - 1) < 1e-5

def test_walkforward_metrics_reconcile_independently(staggered_ds):
    wf = O.run_walk_forward_backtest(staggered_ds["nav_full"])
    nav = staggered_ds["nav_full"]; rets = []
    for p in wf["per_year"]:
        y = p["year"]
        sleeve = sum(w * (nav[f].dropna()[:f"{y}-12-31"].iloc[-1] / nav[f].dropna()[:f"{y-1}-12-31"].iloc[-1] - 1)
                     for f, w in p["weights"].items())
        r = p["equity"] * sleeve + p["debt"] * O.DEBT_ANNUAL_RETURNS[y] + p["gold"] * O.GOLD_ANNUAL_RETURNS[y] + p["cash"] * O.CASH_ANNUAL_RETURNS[y]
        assert p["port_ret"] == pytest.approx(r, abs=2e-5)
        rets.append(r)
    r = np.array(rets); v = 100 * np.cumprod(1 + r)
    assert wf["cagr"] == pytest.approx((v[-1] / 100) ** (1 / len(r)) - 1, abs=1e-5)
    assert wf["volatility"] == pytest.approx(r.std(ddof=1), abs=1e-5)
    peak = np.maximum.accumulate(np.concatenate([[100], v]))[1:]
    assert wf["max_drawdown"] == pytest.approx((v / peak - 1).min(), abs=1e-5)
    assert wf["sharpe"] == pytest.approx(((v[-1] / 100) ** (1 / len(r)) - 1 - O.RF) / r.std(ddof=1), abs=1e-3)
    assert np.allclose(wf["portfolio_value"], v, atol=1e-2)

def test_inf_and_overflow_return_rejected_with_clear_error():
    idx = pd.bdate_range("2020-01-01", periods=300); rng = np.random.default_rng(1)
    df = pd.DataFrame(rng.normal(0, .01, (300, 5)), index=idx)
    for val in (np.inf, 1e200):
        d = df.copy(); d.iloc[10, 2] = val
        with pytest.raises(O.InsufficientDataError):
            O.build_cov_from_returns(d)

def test_failed_window_is_reported_not_fatal(staggered_ds, monkeypatch):
    real = O.build_cov_from_returns; calls = {"n": 0}
    def flaky(df, *a, **k):
        calls["n"] += 1
        if calls["n"] == 3:
            raise np.linalg.LinAlgError("Eigenvalues did not converge")
        return real(df, *a, **k)
    monkeypatch.setattr(O, "build_cov_from_returns", flaky)
    wf = O.run_walk_forward_backtest(staggered_ds["nav_full"])
    bad = [s for s in wf["skipped_years"] if "LinAlgError" in s["reason"]]
    assert len(bad) == 1 and bad[0]["year"] and "covariance_health" in bad[0]
    assert len(wf["years"]) == 8 and np.isfinite(wf["cagr"])

def test_eigen_driver_failure_falls_back_to_scipy(monkeypatch):
    def boom(*a, **k): raise np.linalg.LinAlgError("Eigenvalues did not converge")
    monkeypatch.setattr(np.linalg, "eigvalsh", boom)
    ev, drv = O._eigvalsh_safe(np.diag([1., 2., 3.]))
    assert drv.startswith("scipy") and np.allclose(sorted(ev), [1, 2, 3])

def test_all_eigen_drivers_failing_uses_eigen_free_repair(monkeypatch):
    def boom(*a, **k): raise np.linalg.LinAlgError("Eigenvalues did not converge")
    monkeypatch.setattr(O, "_eigvalsh_safe", boom)
    S = np.array([[1, .9, .9], [.9, 1, -.9], [.9, -.9, 1.]]) * 0.04           # indefinite
    S2, info = O.repair_covariance(S)
    assert info["method"].startswith("cholesky") and np.allclose(np.diag(S2), np.diag(S))
    np.linalg.cholesky(S2)

def test_repair_preserves_variances_and_gives_pd():
    S = np.array([[1, .9, .9], [.9, 1, -.9], [.9, -.9, 1.]]) * np.outer([.2, .3, .15], [.2, .3, .15])
    assert np.linalg.eigvalsh(S).min() < 0
    S2, info = O.repair_covariance(S)
    assert info["repaired"] and np.allclose(np.diag(S2), np.diag(S))
    assert np.linalg.eigvalsh(S2).min() > 0 and np.allclose(S2, S2.T)

def test_pairwise_covariance_vols_consistent_with_returned_vols(staggered_ds):
    rd = staggered_ds["returns_df"]
    ann, cov, vols, shp, extra = O.build_cov_from_returns(rd)
    assert np.allclose(vols, np.sqrt(np.diag(cov)))
    # the repair step does not change the raw sample variances
    raw_var = rd.var(ddof=1).values * 252
    assert np.allclose(extra["raw_vols"] ** 2, raw_var, rtol=1e-9)
    assert np.isfinite(cov).all() and np.linalg.eigvalsh(cov).min() > 0

def test_simulated_scenario_drawdown_independent_and_zero_explained():
    r = np.array([0.05, 0.10, 0.02, 0.12])                       # no negative year
    m = O._summarise_annual(r)
    assert m["max_drawdown"] == 0.0 and "year-end" in m["drawdown_basis"]
    r2 = np.array([0.10, -0.08, 0.05, 0.12])
    m2 = O._summarise_annual(r2); v = 100 * np.cumprod(1 + r2)
    assert m2["max_drawdown"] == pytest.approx(-0.08, abs=1e-6) and np.allclose(m2["value"], v, atol=1e-3)

def test_simulated_scenario_reconciles_with_api(staggered_ds):
    st = A.build_state(staggered_ds); A.set_state(st)
    s = A.app.test_client().get("/api/backtest-performance").get_json()["data"]
    r = np.array(s["annual_returns"]); v = 100 * np.cumprod(1 + r)
    assert np.allclose(s["portfolio_value"], v, atol=1e-2)
    assert s["cagr"] == pytest.approx((v[-1] / 100) ** (1 / len(r)) - 1, abs=1e-5)
    assert s["max_drawdown"] == pytest.approx(min(0, (v / np.maximum.accumulate(np.concatenate([[100], v]))[1:] - 1).min()), abs=1e-5)
    wf = A.app.test_client().get("/api/backtest-walkforward").get_json()["data"]
    assert "error" not in wf and len(wf["years"]) == 9

def test_api_surfaces_real_exception_text(staggered_ds, monkeypatch):
    def boom(*a, **k): raise RuntimeError("synthetic failure for test")
    monkeypatch.setattr(A, "run_walk_forward_backtest", boom)
    st = A.build_state(staggered_ds); A.set_state(st)
    wf = A.app.test_client().get("/api/backtest-walkforward").get_json()["data"]
    assert "synthetic failure for test" in wf["error"]
    dq = A.app.test_client().get("/api/data-quality").get_json()["data"]
    assert "traceback" in dq["component_errors"]["walk_forward"]
