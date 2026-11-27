/* NEEDLEPOINT demo video: deterministic motion engine.
   Every page defines SCENE = { id, init?(), render(t) } and the renderer calls window.seek(t) per frame.
   State is a pure function of t: no CSS animations, no timers, no randomness. */
(() => {
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const lerp = (a, b, t) => a + (b - a) * t;
  const p = (t, a, b) => (b <= a ? (t >= b ? 1 : 0) : clamp((t - a) / (b - a)));
  const ease = {
    linear: (x) => x,
    outCubic: (x) => 1 - Math.pow(1 - x, 3),
    outQuart: (x) => 1 - Math.pow(1 - x, 4),
    outQuint: (x) => 1 - Math.pow(1 - x, 5),
    outExpo: (x) => (x >= 1 ? 1 : 1 - Math.pow(2, -10 * x)),
    inOutCubic: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
    inOutQuint: (x) => (x < 0.5 ? 16 * x ** 5 : 1 - Math.pow(-2 * x + 2, 5) / 2),
    inCubic: (x) => x * x * x,
    outBack: (x) => { const s = 1.5; return 1 + (s + 1) * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2); },
  };
  const e = (t, a, b, fn = ease.outCubic) => fn(p(t, a, b));
  // envelope: rises over [a, a+din], holds, falls over [b-dout, b]
  const env = (t, a, b, din = 0.5, dout = 0.4, fin = ease.outCubic, fout = ease.inOutCubic) =>
    t < a || t > b ? 0 : Math.min(fin(p(t, a, a + din)), 1 - fout(p(t, b - dout, b)));
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const css = (el, o) => { if (!el) return; for (const k in o) { if (k.startsWith("--")) el.style.setProperty(k, o[k]); else el.style[k] = o[k]; } };
  // generic reveal: fade + rise + un-blur
  const reveal = (el, k, dy = 24, blur = 8, scale = 1) => css(el, {
    opacity: k, transform: `translateY(${(1 - k) * dy}px) scale(${lerp(scale, 1, k)})`, filter: blur && k < 1 ? `blur(${(1 - k) * blur}px)` : "none" });
  const typed = (s, t, a, cps = 28) => s.slice(0, Math.max(0, Math.floor((t - a) * cps)));
  const H = (tag, attrs = {}, html = "") => { const el = document.createElement(tag); for (const k in attrs) el.setAttribute(k, attrs[k]); el.innerHTML = html; return el; };
  const SVGNS = "http://www.w3.org/2000/svg";
  const S = (tag, attrs = {}) => { const el = document.createElementNS(SVGNS, tag); for (const k in attrs) el.setAttribute(k, attrs[k]); return el; };
  const draw = (el, k) => { const L = el.__len || (el.__len = el.getTotalLength()); el.style.strokeDasharray = `${L} ${L}`; el.style.strokeDashoffset = String(L * (1 - k)); };
  const fmtTime = (x) => x.toFixed(2);

  // ---------------------------------------------------------------- HUD
  const D = window.NPDATA;
  const params = new URLSearchParams(location.search);
  function hud(sceneId) {
    const tl = D.timeline;
    const sc = tl.scenes.find((s) => s.id === sceneId);
    const root = H("div", { id: "hud" }, `<div class="label"><b>${sc.num}</b><i></i><span>${sc.label}</span></div><div class="cap"><div class="pill"></div></div><div class="prog"><i></i></div>`);
    document.body.appendChild(root);
    const label = $(".label", root), cap = $(".cap", root), pill = $(".pill", root), bar = $(".prog i", root);
    const caps = sc.captions;
    return {
      sc,
      render(t, { labelK = 1 } = {}) {
        const g = sc.global_start + t;
        bar.style.width = `${(100 * clamp(g / tl.total)).toFixed(3)}%`;
        css(label, { opacity: 0.9 * labelK * e(t, 0.3, 1.1) });
        let cur = -1;
        for (let i = 0; i < caps.length; i++) if (t >= caps[i].start && t < caps[i].end) cur = i;
        if (cur < 0) { cap.style.opacity = 0; return; }
        const c = caps[cur];
        const prevJoined = cur > 0 && caps[cur - 1].end >= c.start - 0.05;
        const nextJoined = cur < caps.length - 1 && caps[cur + 1].start <= c.end + 0.05;
        const kin = prevJoined ? 1 : e(t, c.start, c.start + 0.18);
        const kout = nextJoined ? 1 : 1 - e(t, c.end - 0.16, c.end, ease.inOutCubic);
        const k = Math.min(kin, kout);
        if (pill.textContent !== c.text) pill.textContent = c.text;
        css(cap, { opacity: k, transform: `translateY(${(1 - kin) * 10}px)` });
      },
    };
  }

  // ---------------------------------------------------------------- live window with camera
  const CONTENT_SCALE = 1.175, CHROME = 34, ANCHOR = [960, 455], REST = { cx: 752, cy: 425, s: 1 };
  function liveWindow(parent, { clip, url = "127.0.0.1:8000", path = "" } = {}) {
    const lw = H("div", { class: "lw" }, `<div class="lw-chrome"><i></i><i></i><i></i><div class="url"><svg width="12" height="12" viewBox="0 0 24 24"><path d="M7 11V8a5 5 0 0 1 10 0v3" fill="none" stroke="#8C9AB0" stroke-width="2.4"/><rect x="5" y="11" width="14" height="10" rx="2" fill="#8C9AB0"/></svg><span>${url}</span><b>${path}</b></div></div>
      <div class="lw-wrap"><div class="lw-content"><canvas width="2560" height="1440"></canvas><div class="lw-ov"></div></div><div class="lw-dim"></div></div>`);
    parent.appendChild(lw);
    const canvas = $("canvas", lw), ctx = canvas.getContext("2d", { alpha: false });
    const video = H("video", { src: `../../build/live/${clip}/clip.mp4`, muted: "", preload: "auto", playsinline: "" });
    video.muted = true;
    video.style.display = "none";
    document.body.appendChild(video);
    const meta = D.clips[clip];
    const ready = new Promise((res, rej) => { video.addEventListener("loadeddata", res, { once: true }); video.addEventListener("error", () => rej(new Error("video " + clip)), { once: true }); });
    let curFrame = -1;
    const cam = { segs: [] };
    const toState = (r, maxS = 1.68) => {
      if (r === "rest") return { ...REST };
      const x = r.x * CONTENT_SCALE, y = CHROME + r.y * CONTENT_SCALE, w = r.w * CONTENT_SCALE, h = r.h * CONTENT_SCALE;
      const s = Math.min(1800 / w, 830 / h, maxS);
      return { cx: x + w / 2, cy: y + h / 2, s };
    };
    const api = {
      el: lw, ov: $(".lw-ov", lw), dim: $(".lw-dim", lw), ready, video,
      /** add a camera move: at time `at`, ease over `dur` to rect {x,y,w,h} in Studio CSS px (or "rest") */
      cam(at, dur, rect, maxS) { cam.segs.push({ at, dur, to: toState(rect, maxS) }); cam.segs.sort((a, b) => a.at - b.at); return api; },
      camState(t) {
        let st = { ...REST };
        for (const g of cam.segs) {
          if (t < g.at) break;
          const k = ease.inOutCubic(p(t, g.at, g.at + g.dur));
          st = { cx: lerp(st.cx, g.to.cx, k), cy: lerp(st.cy, g.to.cy, k), s: Math.exp(lerp(Math.log(st.s), Math.log(g.to.s), k)) };
        }
        return st;
      },
      async render(t, recT, { y = 0, opacity = 1, scaleMul = 1 } = {}) {
        const st = api.camState(t);
        const s = st.s * scaleMul;
        const tx = ANCHOR[0] - s * st.cx, ty = ANCHOR[1] - s * st.cy + y;
        css(lw, { transform: `translate(${tx.toFixed(2)}px, ${ty.toFixed(2)}px) scale(${s.toFixed(5)})`, opacity });
        const fi = clamp(Math.round(recT * 30), 0, meta.frames - 1);
        if (fi !== curFrame) {
          await ready;
          await new Promise((res) => {
            const done = () => { video.removeEventListener("seeked", done); res(); };
            video.addEventListener("seeked", done);
            video.currentTime = (fi + 0.5) / 30;
          });
          ctx.drawImage(video, 0, 0, 2560, 1440);
          curFrame = fi;
        }
      },
      /** Studio-px point -> frame px (for overlays drawn outside the window) */
      toFrame(t, x, y) {
        const st = api.camState(t);
        const tx = ANCHOR[0] - st.s * st.cx, ty = ANCHOR[1] - st.s * st.cy;
        return [tx + st.s * x * CONTENT_SCALE, ty + st.s * (CHROME + y * CONTENT_SCALE)];
      },
    };
    return api;
  }

  // ---------------------------------------------------------------- events from recordings
  const ev = (session) => D.events[session];
  const evt = (session, name, nth = 0) => ev(session).filter((x) => x.name === name)[nth];
  const box = (session, name, nth = 0) => { const b = evt(session, name, nth)?.box; return b ? { x: b.x, y: b.y, w: b.width, h: b.height } : null; };
  const union = (...bs) => { const x = Math.min(...bs.map((b) => b.x)), y = Math.min(...bs.map((b) => b.y)); return { x, y, w: Math.max(...bs.map((b) => b.x + b.w)) - x, h: Math.max(...bs.map((b) => b.y + b.h)) - y }; };
  const pad = (b, px, py = px) => ({ x: b.x - px, y: b.y - py, w: b.w + 2 * px, h: b.h + 2 * py });

  // ---------------------------------------------------------------- page bootstrap
  async function boot() {
    const scene = window.SCENE;
    const hudApi = scene.hud === false ? null : hud(scene.id);
    if (scene.init) await scene.init();
    await document.fonts.ready;
    await Promise.all([...document.images].map((im) => (im.complete ? im.decode().catch(() => {}) : new Promise((r) => { im.onload = () => im.decode().then(r, r); im.onerror = r; }))));
    // glyph coverage check: every visible character must exist in the bundled fonts
    const ok = new Set(window.NPGLYPHS || []);
    const bad = new Set();
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) for (const ch of walk.currentNode.nodeValue) { const c = ch.codePointAt(0); if (c > 32 && ok.size && !ok.has(c)) bad.add(ch); }
    window.__glyphProblems = [...bad];
    window.seek = async (t) => {
      const o = scene.render ? await scene.render(t, hudApi) : null;
      if (hudApi) hudApi.render(t, o || {});
      // wait for any image swaps to decode, then two frames for layout/paint
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      return true;
    };
    window.__ready = true;
  }
  window.addEventListener("load", () => { boot().catch((err) => { window.__bootError = String(err && err.stack || err); }); });

  window.NP = { clamp, lerp, p, ease, e, env, $, $$, css, reveal, typed, H, S, draw, liveWindow, ev, evt, box, union, pad, fmtTime, D, params };
})();
