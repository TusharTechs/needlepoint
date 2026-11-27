"""Record the live Studio segments with the Chrome DevTools screencast.

Each session is choreographed against the narration timeline (build/timeline.json) so that
clicks land on the spoken cue. The page runs at 1280x720 CSS px with deviceScaleFactor 2, so the
screencast is 2560x1440: the composition shows it in a 1600x900 window and can zoom in losslessly.

Output per session (build/live/<name>/):
  frames/NNNNNN.jpg   raw screencast frames (JPEG q95)
  frames.json         [(timestamp_s, file)] relative to the session's t=0
  events.json         choreography log: action times (s) and element boxes (CSS px)
  clip.mp4            constant 30 fps, all-intra H.264 (-g 1), 2560x1440

Usage: python record_live.py [--base http://127.0.0.1:8811] [session ...]
Requires a running Studio (`needlepoint serve`).
"""
import asyncio
import base64
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "build" / "live"
TL = json.loads((ROOT / "build" / "timeline.json").read_text())
SC = {s["id"]: s for s in TL["scenes"]}
XF = TL["xfade"]
PRE = 1.0  # seconds of pre-roll before scene time 0
FPS = 30

FACTORY_SEED = "31337"     # 8 tasks, D1-D4: 0.8 s, one G4 rejection, two answer-flip pairs
PROOF_TASK = "np-7e635576bb03"  # single large dial (PT-506) with an answer-flip twin
LAB_SEED = 11              # occluded-needle defect lands on a single large dial (PT-518)

CURSOR_JS = r"""
(() => {
  const install = () => {
    if (document.getElementById('__np_cur')) return;
    const st = document.createElement('style');
    st.textContent = `
      html::-webkit-scrollbar, body::-webkit-scrollbar, *::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none; }
      html { scrollbar-width: none; }
      #__np_cur { position: fixed; left: 0; top: 0; z-index: 2147483647; pointer-events: none; will-change: transform;
        transform: translate(-100px, -100px); transition: none; }
      #__np_cur svg { display: block; width: 26px; height: 26px; filter: drop-shadow(0 3px 6px rgba(0,0,0,.55)); transform-origin: 3px 3px; transition: transform 120ms cubic-bezier(.16,1,.3,1); }
      #__np_cur.down svg { transform: scale(.86); }
      .__np_ripple { position: fixed; z-index: 2147483646; pointer-events: none; width: 44px; height: 44px; margin: -22px 0 0 -22px;
        border-radius: 50%; border: 3px solid #22D3EE; box-shadow: 0 0 18px rgba(34,211,238,.6);
        animation: __np_rip 620ms cubic-bezier(.16,1,.3,1) forwards; }
      @keyframes __np_rip { from { transform: scale(.25); opacity: 1; } to { transform: scale(1.35); opacity: 0; } }`;
    document.head.appendChild(st);
    const c = document.createElement('div');
    c.id = '__np_cur';
    c.innerHTML = '<svg viewBox="0 0 26 26"><path d="M3 2.5 L3 21 L8.2 16.4 L11.6 24 L15 22.5 L11.7 15.2 L18.6 15.2 Z" fill="#F8FAFC" stroke="#0B1220" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(c);
    const pos = window.__np_pos || [-100, -100];
    c.style.transform = `translate(${pos[0]}px, ${pos[1]}px)`;
    addEventListener('mousemove', (e) => { window.__np_pos = [e.clientX, e.clientY]; c.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`; }, true);
    addEventListener('mousedown', (e) => {
      c.classList.add('down');
      const r = document.createElement('div'); r.className = '__np_ripple';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.documentElement.appendChild(r); setTimeout(() => r.remove(), 700);
    }, true);
    addEventListener('mouseup', () => c.classList.remove('down'), true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
  window.__np_scroll = (sel, to, dur) => new Promise((res) => {
    const el = sel ? document.querySelector(sel) : document.scrollingElement;
    const root = document.documentElement; const prev = root.style.scrollBehavior; root.style.scrollBehavior = 'auto';
    if (el) el.style.scrollBehavior = 'auto';
    const from = el.scrollTop, t0 = performance.now();
    const ease = (x) => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
    const step = (now) => {
      const k = Math.min(1, (now - t0) / (dur * 1000));
      el.scrollTop = from + (to - from) * ease(k);
      if (k < 1) requestAnimationFrame(step); else { root.style.scrollBehavior = prev; res(el.scrollTop); }
    };
    requestAnimationFrame(step);
  });
})();
"""


class Session:
    def __init__(self, name, page, cdp):
        self.name, self.page, self.cdp = name, page, cdp
        self.dir = LIVE / name
        if self.dir.exists():
            shutil.rmtree(self.dir)
        (self.dir / "frames").mkdir(parents=True)
        self.frames = []
        self.events = []
        self.t0 = None
        self.mx, self.my = 640, 400
        self._writes = []

    # ---- screencast
    async def start(self):
        def on_frame(ev):
            ts = ev["metadata"]["timestamp"]
            n = len(self.frames)
            f = self.dir / "frames" / f"{n:06d}.jpg"
            f.write_bytes(base64.b64decode(ev["data"]))
            self.frames.append((ts, f.name))
            asyncio.ensure_future(self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]}))
        self.cdp.on("Page.screencastFrame", on_frame)
        await self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 95, "maxWidth": 2560, "maxHeight": 1440, "everyNthFrame": 1})
        self.t0 = time.time()
        await self.page.mouse.move(self.mx, self.my)

    async def stop(self):
        await self.cdp.send("Page.stopScreencast")
        rel = [(round(ts - self.t0, 4), f) for ts, f in self.frames]
        (self.dir / "frames.json").write_text(json.dumps({"end": round(self.now(), 3), "frames": rel}))
        (self.dir / "events.json").write_text(json.dumps(self.events, indent=1))
        return rel

    # ---- timing
    def now(self):
        return time.time() - self.t0

    async def at(self, t):
        d = t - self.now()
        if d > 0:
            await asyncio.sleep(d)
        elif d < -0.25:
            print(f"  [{self.name}] late by {-d:.2f}s for t={t:.2f}")

    def log(self, name, **kw):
        self.events.append({"t": round(self.now(), 3), "name": name, **kw})

    async def box(self, sel):
        b = await self.page.locator(sel).first.bounding_box()
        return {k: round(v, 1) for k, v in b.items()} if b else None

    # ---- input
    async def move(self, x, y, dur=0.8, arc=0.12):
        x0, y0 = self.mx, self.my
        dx, dy = x - x0, y - y0
        dist = math.hypot(dx, dy) or 1
        nx, ny = -dy / dist, dx / dist
        bend = arc * dist * (1 if (int(x0 + y0) % 2) else -1)
        start = time.time()
        while True:
            k = min(1.0, (time.time() - start) / dur)
            e = 4 * k ** 3 if k < .5 else 1 - (-2 * k + 2) ** 3 / 2
            b = math.sin(math.pi * e) * bend
            await self.page.mouse.move(x0 + dx * e + nx * b, y0 + dy * e + ny * b)
            if k >= 1.0:
                break
            await asyncio.sleep(1 / 60)
        self.mx, self.my = x, y

    async def move_to(self, sel, dur=0.8, fx=0.5, fy=0.5):
        b = await self.box(sel)
        await self.move(b["x"] + b["width"] * fx, b["y"] + b["height"] * fy, dur)
        return b

    async def click(self, name=None):
        await self.page.mouse.down()
        await asyncio.sleep(0.09)
        await self.page.mouse.up()
        self.log(name or "click", x=round(self.mx, 1), y=round(self.my, 1))

    async def scroll(self, to, dur, sel=None):
        self.log("scroll", to=to, dur=dur, sel=sel)
        return await self.page.evaluate("([s, t, d]) => window.__np_scroll(s, t, d)", [sel, to, dur])

    async def scroll_bg(self, to, dur, sel=None):
        self.log("scroll", to=to, dur=dur, sel=sel)
        asyncio.ensure_future(self.page.evaluate("([s, t, d]) => window.__np_scroll(s, t, d)", [sel, to, dur]))


async def new_page(browser, base):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=2, color_scheme="dark",
                                    reduced_motion="no-preference")
    await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
    await ctx.add_init_script(CURSOR_JS)
    page = await ctx.new_page()
    cdp = await ctx.new_cdp_session(page)
    return ctx, page, cdp


# ------------------------------------------------------------------ session A: factory + proof
async def session_factory_proof(browser, base):
    ctx, page, cdp = await new_page(browser, base)
    await page.goto(base + "/#/factory")
    await page.wait_for_selector(".task-card img.loaded", timeout=20000)
    await asyncio.sleep(1.5)
    await page.evaluate("window.scrollTo(0,0)")
    s = Session("factory_proof", page, cdp)
    s.mx, s.my = 1010, 560
    await s.start()
    F = PRE                                   # factory scene t=0
    P = PRE + SC["factory"]["dur"] - XF       # proof scene t=0
    s.log("scene_factory", at=F)
    s.log("scene_proof", at=P)

    await s.at(F + 2.7)
    await s.move_to('label:has(input[value="instruments"])', 0.8)
    await s.at(F + 3.62); await s.click("family")
    s.log("box_form", box=await s.box("#gen-form"))
    await s.move_to('#diff-chips button:nth-child(4)', 0.75)
    await s.at(F + 4.9); await s.click("d4")
    await s.move_to('#seed', 0.75, fx=0.35)
    await s.at(F + 6.0); await s.click("seed")
    await s.page.keyboard.type(FACTORY_SEED, delay=85)
    s.log("typed_seed")
    await s.move_to('#gen-btn', 0.8)
    await s.at(F + 8.05); await s.click("generate")
    s.log("box_genbtn", box=await s.box("#gen-btn"))
    await asyncio.sleep(0.15)
    pipe = await s.page.evaluate("document.querySelector('#pipeline').getBoundingClientRect().top + scrollY")
    await s.scroll(int(pipe - 86), 0.9)
    s.log("box_pipeline", box=await s.box("#pipeline"))
    await s.page.wait_for_selector("#funnel:not([hidden])", timeout=15000)
    s.log("results")
    await asyncio.sleep(0.25)
    funnel = await s.page.evaluate("document.querySelector('#funnel').getBoundingClientRect().top + scrollY")
    await s.scroll(int(funnel - 128), 1.2)
    s.log("box_funnel", box=await s.box("#funnel"))
    s.log("box_funnel_hint", box=await s.box("#funnel .hint"))
    s.log("box_runmeta", box=await s.box("#run-meta"))
    s.log("box_grid", box=await s.box("#task-grid"))
    await s.at(F + 13.6)
    await s.move_to('#run-meta .pill:nth-child(2) button', 1.0)
    s.log("box_seedpill", box=await s.box("#run-meta .pill:nth-child(2)"))
    await s.at(F + 15.3); await s.click("copy_seed")
    await asyncio.sleep(0.3)
    s.log("box_toast", box=await s.box("#toast"))
    await s.at(F + 17.0)
    await s.move(900, 560, 1.2)

    # ---- proof
    await s.at(P + 0.1)
    card = f'.task-btn[data-task="{PROOF_TASK}"]'
    top = await s.page.evaluate(f"document.querySelector('{card}').getBoundingClientRect().top + scrollY")
    await s.scroll(int(top - 250), 1.0)
    await s.move_to(card, 0.75, fy=0.35)
    await s.at(P + 1.95); await s.click("open_task")
    await s.page.wait_for_selector("#proof-toggle", timeout=10000)
    await asyncio.sleep(0.3)
    s.log("box_figure", box=await s.box("#inspector .figure-card"))
    s.log("box_stage", box=await s.box("#inspector .proof-stage"))
    await s.move(52, 560, 0.9)
    await s.at(P + 3.35)
    await s.page.keyboard.press("p")
    s.log("press_p")
    await asyncio.sleep(2.4)
    s.log("box_stage", box=await s.box("#inspector .proof-stage"))
    s.log("box_verdicts", box=await s.box("#verdicts"))
    s.log("box_cert", box=await s.box("#inspector .cert-card"))
    s.log("box_gates", box=await s.box("#inspector .gate-list"))
    s.log("box_q", box=await s.box("#inspector .q-card"))
    # scroll the drawer to the twin card
    await s.at(P + 15.6)
    tw = await s.page.evaluate("""(() => { const b = document.querySelector('#insp-body'); const t = document.querySelector('.twin-card');
        return t.getBoundingClientRect().top - b.getBoundingClientRect().top + b.scrollTop; })()""")
    await s.scroll(int(tw - 12), 1.1, sel="#insp-body")
    s.log("box_twin", box=await s.box("#inspector .twin-card"))
    s.log("box_twinstage", box=await s.box("#inspector .twin-stage"))
    rb = await s.box("#inspector .twin-range")
    s.log("box_range", box=rb)
    cy = rb["y"] + rb["height"] / 2
    x_at = lambda v: rb["x"] + 8 + (rb["width"] - 16) * v / 100
    await s.move(x_at(50), cy, 0.7)
    await s.at(P + 17.2)
    await s.page.mouse.down(); s.log("drag_start")
    await s.move(x_at(8), cy, 1.6, arc=0)
    await asyncio.sleep(0.35)
    await s.move(x_at(92), cy, 2.4, arc=0)
    await asyncio.sleep(0.35)
    await s.move(x_at(50), cy, 1.3, arc=0)
    await s.page.mouse.up(); s.log("drag_end")
    await s.move(x_at(50) + 140, cy + 90, 1.0)
    await s.at(P + SC["proof"]["dur"] + 0.6)
    await s.stop()
    await ctx.close()


# ------------------------------------------------------------------ session B: verifier lab
async def session_lab(browser, base):
    ctx, page, cdp = await new_page(browser, base)

    async def fix_seed(route):
        body = json.loads(route.request.post_data or "{}")
        body["seed"] = LAB_SEED
        await route.continue_(post_data=json.dumps(body))
    await page.route("**/api/faults/inject", fix_seed)
    await page.goto(base + "/#/lab")
    await page.wait_for_selector(".fault-btn", timeout=20000)
    await asyncio.sleep(1.5)
    s = Session("lab", page, cdp)
    s.mx, s.my = 1000, 600
    await s.start()
    L = PRE
    s.log("scene_lab", at=L)
    s.log("box_faultgrid", box=await s.box("#fault-grid"))
    await s.at(L + 1.4)
    btn = '.fault-btn[data-kind="occluded"]'
    await s.move_to(btn, 1.4, fx=0.55, fy=0.55)
    await s.at(L + 5.3); await s.click("plant")
    await s.page.wait_for_selector(".lab-gates", timeout=10000)
    s.log("stage")
    await asyncio.sleep(0.9)
    s.log("box_images", box=await s.box(".lab-images"))
    s.log("box_defect", box=await s.box(".lab-img.defect"))
    s.log("box_gates", box=await s.box(".lab-gates"))
    await s.move(1180, 640, 1.0)
    await s.page.wait_for_selector(".stamp", timeout=10000)
    s.log("stamp")
    y = await s.page.evaluate("scrollY")
    await s.scroll(int(y + 200), 0.8)
    await asyncio.sleep(0.2)
    s.log("box_stamp", box=await s.box(".stamp"))
    s.log("box_gates", box=await s.box(".lab-gates"))
    await s.at(L + 11.0)
    rc = await s.page.evaluate("document.querySelector('.recall-card').getBoundingClientRect().top + scrollY")
    await s.scroll(int(rc - 90), 1.4)
    s.log("box_recall", box=await s.box(".recall-card"))
    await s.at(L + SC["lab"]["dur"] + 0.6)
    await s.stop()
    await ctx.close()


# ------------------------------------------------------------------ session C: capability map
async def session_map(browser, base):
    ctx, page, cdp = await new_page(browser, base)
    await page.goto(base + "/#/map")
    await page.wait_for_selector(".heat-cell", timeout=20000)
    await asyncio.sleep(1.8)
    heat = await page.evaluate("document.querySelector('.chart-card').getBoundingClientRect().top + scrollY")
    await page.evaluate(f"document.documentElement.style.scrollBehavior='auto'; window.scrollTo(0, {int(heat - 84)})")
    await asyncio.sleep(0.6)
    s = Session("map", page, cdp)
    s.mx, s.my = 1160, 660
    await s.start()
    M = PRE
    s.log("scene_map", at=M)
    s.log("box_heat", box=await s.box(".chart-card"))
    s.log("box_heatgrid", box=await s.box(".heat"))
    rows = await page.evaluate("""[...document.querySelectorAll('.heat-row')].map(r => { const b = r.getBoundingClientRect(); return [r.innerText.split('\\n').slice(0,2).join(' '), b.x, b.y, b.width, b.height]; })""")
    s.log("heat_rows", rows=rows)
    cols = await page.evaluate("""[...document.querySelectorAll('.heat-colhead')].map(r => { const b = r.getBoundingClientRect(); return [r.innerText, b.x, b.y, b.width, b.height]; })""")
    s.log("heat_cols", cols=cols)
    await s.at(M + 9.4)
    line = await page.evaluate("document.querySelector('#line-chart').closest('.chart-card').getBoundingClientRect().top + scrollY")
    await s.scroll(int(line - 76), 1.1)
    s.log("box_line", box=await s.box("#line-chart"))
    s.log("box_linecard", box=await s.box('section[aria-labelledby="line-h"]'))
    s.log("box_scatter", box=await s.box("#scatter-chart"))
    s.log("box_scattercard", box=await s.box('section[aria-labelledby="scatter-h"]'))
    await s.move_to('input[name="line-fam"][value="instruments"] + span', 0.8)
    await s.at(M + 10.75); await s.click("instruments")
    await s.move_to('input[name="line-fam"][value="wiring"] + span', 0.6)
    await s.at(M + 12.25); await s.click("wiring")
    await asyncio.sleep(0.3)
    pts = await page.evaluate("""(() => { const svg = document.querySelector('#line-chart svg.chart-svg'); const sb = svg.getBoundingClientRect();
        const vb = svg.viewBox.baseVal; const k = sb.width / vb.width;
        return [...svg.querySelectorAll('circle.pt')].map(c => [c.getAttribute('aria-label'), sb.x + c.cx.baseVal.value * k, sb.y + c.cy.baseVal.value * k]); })()""")
    s.log("line_points", pts=pts)
    await s.move(640, 600, 1.4)
    sp = await page.evaluate("""(() => { const svg = document.querySelector('#scatter-chart svg.chart-svg'); const sb = svg.getBoundingClientRect();
        const vb = svg.viewBox.baseVal; const k = sb.width / vb.width;
        return [...svg.querySelectorAll('circle.pt')].map(c => [c.getAttribute('aria-label'), sb.x + c.cx.baseVal.value * k, sb.y + c.cy.baseVal.value * k]); })()""")
    s.log("scatter_points", pts=sp)
    astra = [p for p in sp if "Astra" in p[0]][0]
    haiku = [p for p in sp if "Haiku" in p[0]][0]
    await s.at(M + 26.6)
    await s.move(astra[1], astra[2], 1.2)
    s.log("hover_astra")
    # hold on the astra tooltip (measured cost $0.0093 per task); the Haiku tooltip is not shown
    await s.at(M + SC["findings"]["dur"] + 0.6)
    await s.stop()
    await ctx.close()


def build_clip(name, dur_hint=None):
    d = LIVE / name
    meta = json.loads((d / "frames.json").read_text())
    frames = meta["frames"]
    if not frames:
        raise SystemExit(f"{name}: no frames")
    end = meta["end"]
    n_out = int(end * FPS)
    gaps = [b[0] - a[0] for a, b in zip(frames, frames[1:])]
    print(f"{name}: {len(frames)} frames over {end:.1f}s  (mean {len(frames) / end:.1f} fps, max gap {max(gaps or [0]):.3f}s)")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "mjpeg", "-i", "-",
           "-vf", "scale=2560:1440:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "12", "-g", "1",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(d / "clip.mp4")]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    j = 0
    cache = {}
    for k in range(n_out):
        t = k / FPS
        while j + 1 < len(frames) and frames[j + 1][0] <= t:
            j += 1
        f = frames[j][1]
        if f not in cache:
            cache.clear()
            cache[f] = (d / "frames" / f).read_bytes()
        p.stdin.write(cache[f])
    p.stdin.close()
    p.wait()
    (d / "clip.json").write_text(json.dumps({"fps": FPS, "frames": n_out, "duration": n_out / FPS}))


SESSIONS = {"factory_proof": session_factory_proof, "lab": session_lab, "map": session_map}


async def main():
    base = "http://127.0.0.1:8811"
    args = [a for a in sys.argv[1:]]
    if "--base" in args:
        i = args.index("--base"); base = args[i + 1]; del args[i:i + 2]
    names = args or list(SESSIONS)
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", args=["--force-color-profile=srgb", "--hide-scrollbars"])
        for n in names:
            print("recording", n)
            await SESSIONS[n](browser, base)
            build_clip(n)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
