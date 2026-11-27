"""Cross-browser UI check for NEEDLEPOINT Studio (Chromium/Chrome, Firefox, WebKit = Safari's engine).

For every engine x viewport (320, 375, 1440 px): load every section, fail on console/JS errors,
detect horizontal overflow (and name the offending elements), run the key flows (generate,
inspector + proof, Verifier Lab), and run an axe-core accessibility audit on every section.
Also repeats with prefers-reduced-motion. Writes runs/ui_check/report.json and screenshots.

Usage: python scripts/ui_check.py [--engines firefox,webkit,chrome] [--quick]
Needs: pip install playwright axe-playwright-python && python -m playwright install firefox webkit
"""
import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "ui_check"
ROUTES = ["#/", "#/factory", "#/lab", "#/map", "#/ship", "#/how"]
VIEWPORTS = {"320": (320, 640), "375": (375, 812), "1440": (1440, 900)}

OVERFLOW_JS = """() => {
  const W = document.documentElement.clientWidth;
  const sw = document.scrollingElement.scrollWidth;
  const off = [];
  if (sw > W + 1) {
    for (const el of document.querySelectorAll('body *')) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && (r.right > W + 1) && getComputedStyle(el).position !== 'fixed') {
        const id = el.id ? '#' + el.id : '';
        const cls = (el.className && typeof el.className === 'string') ? '.' + el.className.trim().split(/\\s+/).slice(0,2).join('.') : '';
        off.push(el.tagName.toLowerCase() + id + cls + ' right=' + Math.round(r.right));
        if (off.length > 6) break;
      }
    }
  }
  return {viewport: W, scrollWidth: sw, overflow: sw > W + 1, offenders: off};
}"""


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main():
    args = sys.argv[1:]
    engines = ["firefox", "webkit", "chrome"]
    if "--engines" in args:
        engines = args[args.index("--engines") + 1].split(",")
    quick = "--quick" in args
    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    srv = subprocess.Popen([str(ROOT / ".venv" / "bin" / "uvicorn"), "needlepoint.server:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT)
    base = f"http://127.0.0.1:{port}/"
    for _ in range(60):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close(); break
        except OSError:
            time.sleep(0.25)
    report = {"engines": {}}
    axe = Axe()
    try:
        with sync_playwright() as p:
            launchers = {"firefox": (p.firefox, {}), "webkit": (p.webkit, {}), "chrome": (p.chromium, {"channel": "chrome"})}
            for eng in engines:
                bt, kw = launchers[eng]
                browser = bt.launch(**kw)
                R = report["engines"][eng] = {"version": browser.version, "viewports": {}, "axe": {}, "flows": {}, "reduced_motion": {}}
                for vname, (w, h) in VIEWPORTS.items():
                    if quick and vname == "375":
                        continue
                    ctx = browser.new_context(viewport={"width": w, "height": h})
                    page = ctx.new_page()
                    errors = []
                    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text[:200]}") if m.type == "error" else None)
                    page.on("pageerror", lambda e: errors.append(f"pageerror: {str(e)[:200]}"))
                    V = R["viewports"][vname] = {}
                    for route in ROUTES:
                        page.goto(base + route, wait_until="networkidle")
                        page.wait_for_timeout(900)
                        ov = page.evaluate(OVERFLOW_JS)
                        V[route] = {"overflow": ov["overflow"], "scrollWidth": ov["scrollWidth"], "offenders": ov["offenders"]}
                        if vname == "320":
                            page.screenshot(path=str(OUT / f"{eng}-{vname}-{route.strip('#/') or 'home'}.png"), full_page=False)
                        if vname == "1440":
                            res = axe.run(page)
                            R["axe"][route] = [{"id": v["id"], "impact": v["impact"], "nodes": len(v["nodes"]),
                                                "help": v["help"], "sample": v["nodes"][0]["target"] if v["nodes"] else None}
                                               for v in res.response["violations"]]
                    if vname in ("1440", "375"):
                        F = R["flows"][vname] = {}
                        try:
                            page.goto(base + "#/factory", wait_until="networkidle")
                            page.get_by_role("button", name="Generate", exact=True).click()
                            page.wait_for_selector(".task-card button.task-btn", timeout=30000)   # real cards, not skeletons
                            page.wait_for_timeout(1500)
                            F["generate"] = page.locator(".task-card button.task-btn").count()
                            page.locator(".task-card button.task-btn").first.click()
                            page.wait_for_timeout(1500)
                            page.keyboard.press("p")
                            page.wait_for_timeout(2500)
                            F["dialog_open"] = page.evaluate("() => !!document.querySelector('#inspector:not([hidden])')")
                            F["focus_in_dialog"] = page.evaluate("() => !!document.activeElement && !!document.activeElement.closest('#inspector')")
                            F["proof_shapes"] = page.evaluate("() => document.querySelectorAll('#inspector svg line, #inspector svg rect, #inspector svg polyline, #inspector svg circle').length")
                            F["proof_verdict"] = page.evaluate("() => ((document.querySelector('#inspector')||{}).innerText||'').match(/decoder read[^\\n]*/i)?.[0] || ''")
                            page.keyboard.press("Escape")
                            page.wait_for_timeout(500)
                            F["dialog_closed_on_esc"] = page.evaluate("() => !document.querySelector('#inspector:not([hidden])')")
                            F["focus_returned_to_card"] = page.evaluate("() => !!document.activeElement && !!document.activeElement.closest('.task-card')")
                            page.goto(base + "#/lab", wait_until="networkidle")
                            page.get_by_role("button", name=re.compile("Occluded needle", re.I)).first.click()
                            page.wait_for_timeout(6000)
                            F["lab_text"] = page.evaluate("() => (document.body.innerText.match(/Caught by[^\\n]*/i)||[''])[0]")
                        except Exception as e:
                            F["error"] = str(e)[:300]
                    V["console_errors"] = errors[:20]
                    ctx.close()
                # reduced motion: home + map must render final state without errors
                ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
                page = ctx.new_page()
                errs = []
                page.on("pageerror", lambda e: errs.append(str(e)[:200]))
                for route in ("#/", "#/map"):
                    page.goto(base + route, wait_until="networkidle")
                    page.wait_for_timeout(500)
                R["reduced_motion"] = {"errors": errs, "matches": page.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches")}
                ctx.close()
                browser.close()
    finally:
        srv.terminate()
    (OUT / "report.json").write_text(json.dumps(report, indent=2))
    # summary
    bad = False
    for eng, R in report["engines"].items():
        ov = [(v, r) for v, rr in R["viewports"].items() for r, d in rr.items() if isinstance(d, dict) and d.get("overflow")]
        errs = [e for v in R["viewports"].values() for e in v.get("console_errors", [])]
        ax = {r: [f"{x['id']}({x['impact']},{x['nodes']})" for x in vs] for r, vs in R["axe"].items() if vs}
        print(f"== {eng} {R['version']}: overflow={ov or 'none'} | console errors={len(errs)} | axe violations={ax or 'none'}")
        print(f"   flows: {R['flows']} | reduced motion: {R['reduced_motion']}")
        for e in errs[:5]:
            print("   ", e)
        bad |= bool(ov or errs or ax)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
