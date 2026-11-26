"""End-to-end: Flask backend (fake provider fixtures) + real frontend in headless Chromium.
Run: python tests/e2e_frontend.py   (needs playwright + chromium)"""
import os, sys, threading, json, time
os.environ["PORTFOLIO_SKIP_INIT"] = "1"; os.environ["DISABLE_CACHE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
from werkzeug.serving import make_server
import data_fetcher as DF, app as A
from fakes import FakeProvider
from playwright.sync_api import sync_playwright

def serve(state, port):
    A.set_state(state)
    srv = make_server("127.0.0.1", port, A.app); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv

def run(page_url_port, label):
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 1600})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        def proxy(r):
            import urllib.request, urllib.error
            u = r.request.url.replace("https://portfolio-app2-1.onrender.com", f"http://127.0.0.1:{page_url_port}")
            try:
                resp = urllib.request.urlopen(u); code, body = resp.status, resp.read()
            except urllib.error.HTTPError as e:
                code, body = e.code, e.read()
            r.fulfill(status=code, body=body, headers={"content-type": "application/json", "access-control-allow-origin": "*"})
        pg.route("https://portfolio-app2-1.onrender.com/**", proxy)
        pg.route("**/cdn.jsdelivr.net/**", lambda r: r.abort()); pg.route("**/cdnjs.cloudflare.com/**", lambda r: r.fulfill(path=os.environ["CHARTJS_PATH"], content_type="application/javascript")); pg.route("**/fonts.*/**", lambda r: r.abort())
        pg.goto(f"http://127.0.0.1:{page_url_port}/", wait_until="load"); pg.wait_for_timeout(2500)
        out = {"label": label, "pill": pg.inner_text("#pill-source"), "banner": pg.inner_text("#data-banner"),
               "rows": pg.locator("#fund-tbl tr").count(), "vol": pg.inner_text("#m-vol") if pg.locator("#m-vol").count() else None,
               "errors": errs}
        if pg.locator("#perf-seg").count() and pg.locator("#tab-perf-bt").count():
            pg.click("text=Backtest Performance"); pg.wait_for_timeout(600)
            out["walkforward_tab"] = {k: pg.inner_text("#" + k) for k in ("bt-cagr", "bt-dd", "bt-vol", "bt-sh")}
            out["walkforward_note"] = pg.inner_text("#perf-note")[-260:]
        pg.screenshot(path=os.path.join(ROOT, "tests", f"e2e_{label}.png"))
        b.close(); return out

if __name__ == "__main__":
    res = []
    ds = DF.fetch_nav_data(mf=FakeProvider()); st = A.build_state(ds)
    s1 = serve(st, 5871); res.append(run(5871, "live_fixture")); s1.shutdown()
    st2 = A.build_state(DF.synthetic_dataset()); s2 = serve(st2, 5872); res.append(run(5872, "synthetic")); s2.shutdown()
    s3 = serve(A._unavailable_state("simulated outage"), 5873); res.append(run(5873, "unavailable")); s3.shutdown()
    print(json.dumps(res, indent=1))
