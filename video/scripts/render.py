"""Render composition pages frame by frame (deterministic seek(t) -> PNG screenshot -> ffmpeg).

Usage:
  python render.py <scene> [<scene> ...]          render scenes to build/scenes/<id>.mp4
  python render.py --still <scene> t1 t2 ...       write PNG stills to build/stills/<id>_<t>.png
  python render.py --all [-j 4]                    render every scene in parallel processes
"""
import asyncio
import json
import math
import subprocess
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "scenes"
OUT = ROOT / "build" / "scenes"
STILLS = ROOT / "build" / "stills"
TL = json.loads((ROOT / "build" / "timeline.json").read_text())
FPS = 30


async def open_page(browser, scene):
    ctx = await browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1, color_scheme="dark")
    page = await ctx.new_page()
    msgs = []
    page.on("console", lambda m: msgs.append(f"{m.type}: {m.text}"))
    page.on("pageerror", lambda e: msgs.append(f"pageerror: {e}"))
    await page.goto((WEB / f"{scene}.html").as_uri())
    for _ in range(600):
        st = await page.evaluate("[!!window.__ready, window.__bootError || null]")
        if st[1]:
            raise RuntimeError(f"{scene}: boot error {st[1]}\n" + "\n".join(msgs))
        if st[0]:
            break
        await asyncio.sleep(0.05)
    else:
        raise RuntimeError(f"{scene}: page never became ready\n" + "\n".join(msgs))
    bad = await page.evaluate("window.__glyphProblems")
    if bad:
        print(f"  !! {scene}: characters missing from bundled fonts: {bad}")
    return ctx, page, msgs


async def shot(page, t):
    await page.evaluate("t => window.seek(t)", t)
    return await page.screenshot(type="png", animations="disabled", caret="hide")


async def render_scene(browser, scene, t0=None, t1=None):
    dur = next(s["dur"] for s in TL["scenes"] if s["id"] == scene)
    n = int(math.ceil(dur * FPS))
    ctx, page, msgs = await open_page(browser, scene)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{scene}.mp4"
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png", "-i", "-",
           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS), str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    start = time.time()
    for k in range(n):
        t = k / FPS
        png = await shot(page, t)
        proc.stdin.write(png)
        if k % 150 == 0:
            print(f"  {scene}: {k}/{n} frames ({time.time() - start:.0f}s)", flush=True)
    proc.stdin.close()
    proc.wait()
    errs = [m for m in msgs if m.startswith(("error", "pageerror"))]
    if errs:
        print(f"  !! {scene} console errors:", *errs[:8], sep="\n    ")
    await ctx.close()
    print(f"{scene}: {n} frames -> {out.name} in {time.time() - start:.0f}s", flush=True)


async def stills(browser, scene, times):
    ctx, page, msgs = await open_page(browser, scene)
    STILLS.mkdir(parents=True, exist_ok=True)
    for t in times:
        png = await shot(page, t)
        (STILLS / f"{scene}_{t:06.2f}.png").write_bytes(png)
    errs = [m for m in msgs if m.startswith(("error", "pageerror"))]
    if errs:
        print(f"  !! {scene} console errors:", *errs[:8], sep="\n    ")
    await ctx.close()


async def amain(argv):
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", args=["--allow-file-access-from-files", "--force-color-profile=srgb",
                                                                   "--autoplay-policy=no-user-gesture-required", "--disable-lcd-text"])
        if argv[0] == "--still":
            await stills(browser, argv[1], [float(x) for x in argv[2:]])
        else:
            for s in argv:
                await render_scene(browser, s)
        await browser.close()


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "--all":
        jobs = int(argv[argv.index("-j") + 1]) if "-j" in argv else 4
        scenes = [s["id"] for s in TL["scenes"]]
        # longest first, round-robin over worker processes
        order = sorted(scenes, key=lambda s: -next(x["dur"] for x in TL["scenes"] if x["id"] == s))
        buckets = [[] for _ in range(jobs)]
        for i, s in enumerate(order):
            buckets[i % jobs].append(s)
        procs = [subprocess.Popen([sys.executable, __file__, *b]) for b in buckets if b]
        codes = [pr.wait() for pr in procs]
        if any(codes):
            raise SystemExit("render failed")
        return
    asyncio.run(amain(argv))


if __name__ == "__main__":
    main()
