<p align="center"><img src="studio/static/brand/logo-wordmark.svg" alt="NEEDLEPOINT, certified visual tasks" height="96"></p>

# NEEDLEPOINT: a proof-carrying visual task factory for control-cabinet inspection

**▶ Demo video (3 min):** https://youtu.be/3xCQ09cFSQw · **Code and evidence:** https://github.com/TusharTechs/needlepoint

*Innodata AI Hackathon 2026, Track 2 (Visual Task Factory)*

NEEDLEPOINT mass-produces **certified** visual tasks of the kind an inspection robot or field technician meets in front of an industrial control cabinet:

- **Instrument panels**: analog dials, linear gauges, 7-segment readouts, alarm bands.
- **Wiring**: tracing a conductor between terminal blocks through crossings.

It then measures **where each multimodal model succeeds or fails, and why**.

Every task is generated *ground-truth first*: a seeded spec, then a deterministic render, then an executable question program. A task is shipped only if **an image-only decoder re-derives the answer from the pixels** and every validation gate passes. The gates are themselves tested by fault injection.

> Status: active development for the 6 Dec 2026 submission. Numbers below come from real runs (26 Nov 2026) and are reproducible from `runs/`.

---

## NEEDLEPOINT Studio (web app + REST API)

```bash
.venv/bin/needlepoint serve                       # http://127.0.0.1:8000  ·  API docs: /docs
docker run --rm -p 8000:8000 needlepoint serve --host 0.0.0.0
```
Studio runs entirely offline and never calls model APIs. It has seven areas:

- **Factory:** generate certified batches live (family, profile, difficulty, seed) and watch the gate pipeline.
- **Proof view:** overlays exactly what the image-only decoder read (dial centre, ticks, OCR'd labels, needle; traced wire path).
- **Twin slider:** compare the two images of an answer-flip pair.
- **Verifier Lab:** plant a defect and watch which gate catches it.
- **Capability Map:** measured accuracy by operation and difficulty, cost versus accuracy, and error attribution from the frozen evaluation.
- **Cost estimator:** uses measured per-task costs where available.
- **Exports:** JSONL dataset, Harbor 0.25 packages, or raw task bundles.

| Endpoint | Purpose |
|---|---|
| `POST /api/generate` | certified batch: tasks, funnel, rejection reasons |
| `GET /api/tasks/{run}/{task}` (`?reveal=true` for the key) | task, certificate, gate verdicts, trace |
| `GET /api/tasks/{run}/{task}/proof` | decoder geometry and verdicts for overlays |
| `POST /api/faults/inject` | plant a defect; returns the gates that caught it |
| `GET /api/results` | capability map from `evidence/final` |
| `POST /api/estimate` | evaluation cost for N tasks × models |
| `GET /api/export/{run}?format=jsonl\|harbor\|bundle` | zip download |

**Accessibility and browsers.** WCAG 2.2 AA target. `python scripts/ui_check.py` runs Chrome, Firefox and WebKit (Safari's engine) at 320, 375 and 1440 px. Latest run: no horizontal overflow, 0 console errors, **0 axe-core violations**, and all key flows passing in all three engines. Details and a VoiceOver protocol are in `docs/ACCESSIBILITY.md`. Fonts are bundled (subsetted DejaVu, 65 KB) so the Studio renders identically everywhere, offline. Studio runs are pruned automatically to the newest 25 (`needlepoint clean` removes them all).

### Reproducible dataset recipes
A recipe is a versioned JSON spec. The same recipe and generator version give byte-identical tasks.
```bash
.venv/bin/needlepoint recipe recipes/final-2026-11.json      # rebuilds the 456-task final set (verified identical to evidence/)
.venv/bin/needlepoint recipe recipes/starter-industrial.json
```

## Quick start

### Docker (what judges run, fully offline)
```bash
git clone https://github.com/TusharTechs/needlepoint && cd needlepoint
docker build -t needlepoint .
docker run --rm -v "$PWD/runs:/opt/needlepoint/runs" --entrypoint scripts/demo.sh needlepoint 4242
```
This generates instrument and wiring tasks for seed `4242`, runs the fault-injection suite and exports Harbor packages. The same seed gives **byte-identical images** across machines (verified Docker/Python 3.12 against macOS/Python 3.14: 20/20 identical SHA-256).

### Local
```bash
uv venv --python 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.lock && uv pip install -p .venv/bin/python --no-deps -e .
.venv/bin/needlepoint generate --out runs/demo --n 200 --seed 42                 # instrument panels
.venv/bin/needlepoint generate --out runs/wire --family wiring --n 8 --seed 42   # wiring ladder (8 per level)
.venv/bin/needlepoint faults   --out runs/demo                                   # gate recall + checker mutation tests
.venv/bin/needlepoint harbor   --out runs/demo --limit 20                        # Harbor 0.25 packages
.venv/bin/needlepoint ledger   --out runs/demo                                   # variation ledger
.venv/bin/needlepoint report   --run runs/demo --run runs/wire --dest runs/report # evidence report (Markdown + HTML)
.venv/bin/python -m pytest -q
```

### Harbor validation matrix (organizer interface)
```bash
pip install "harbor==0.25.*"
harbor run -p runs/demo/harbor/<task_id> -a nop    -k 1 -o out/nop    --no-delete -y   # expect reward 0.0
harbor run -p runs/demo/harbor/<task_id> -a oracle -k 1 -o out/oracle --no-delete -y   # expect reward 1.0
```

### Model evaluation (optional, needs keys)
Copy `.env.example` to `.env` and fill in only the providers you use. Calls are **cached**, and every provider has a **hard spend cap** enforced before each call.
```bash
.venv/bin/needlepoint eval --out runs/demo --model claude-opus-5-5 --model gpt-6.2-astra
.venv/bin/needlepoint eval --out runs/demo --model gpt-6.2-astra --blind     # text-only shortcut floor
.venv/bin/needlepoint budget
```

---

## How it works

```
seed + config → spec (ground truth) → deterministic render → question program (answer + trace)
             → gates (incl. image-only decoder) → answer-flip twin → certified package (+ Harbor export)
             → evaluation (cached, budget-capped) → scoring, baselines, automatic error attribution
```

### Families and question operations
| Family | Operations | Difficulty knobs |
|---|---|---|
| Instruments | READ, THRESH (alarm band / printed limit), COMPARE, DIFF, COUNT_ALARM, SCALE (printed multiplier), BIND (look-alike gauges), ABSTAIN (indicator missing → "cannot determine") | instruments per panel 1–6, sweep 180–300°, minor-tick density, labels on every/alternate major, camera degradation (blur, noise, JPEG, uneven light) |
| Wiring | TRACE (which right terminal does wire L*k* reach?) | wires 4–14, shuffle stages 3–18, jump length 1–7 slots |

**Answer balancing.** A balancer keeps every possible answer equally frequent within its group: count-in-alarm value per panel size, the correct option's position in COMPARE, yes/no, the scale quartile of readings, and the sign of DIFF. Text-only guessing therefore stays at chance. Measured χ² p-values against uniform are 0.77–1.0 on a 400-task run.

Variation is tracked as a **structural signature** (operation, family, instrument kinds, scale family, panel size, steps, difficulty). Colours and fonts are logged separately as surface variation and are **not** counted as meaningful variation.

### Validation gates
| Gate | Checks | Independent of the spec? |
|---|---|---|
| G0 determinism | re-render from spec gives identical pixels | — |
| G1 glyphs | every printed string is covered by the bundled font (no tofu boxes) | — |
| G2 legibility | label size ≥ 11 px, WCAG contrast ≥ 4.5 | — |
| G3 visibility | evidence pixels (needle, fill, digits) unaltered by anything drawn later | yes (pixel diff) |
| **G4 image-only decoder** | dial: face, ticks, **label values via font-template OCR**, needle angle, red band; linear: tube, ticks, OCR, fill level; digital: 7-segment decoding + OCR of the printed limit; must agree with the answer within tolerance | **yes: reads only pixels + layout box** |
| G5 decision margin | alarm questions keep ≥ 6° (dial) / 3% (linear) / 2 steps (digital) from the boundary; COMPARE gap ≥ 2 resolution steps | — |
| G6 leak | answer not recoverable from the question text | — |
| G7 duplicates | structural signature + perceptual hash | — |
| G8 reserved red | no needle, fill or digit colour can be confused with the alarm band (added after the human audit) | — |
| W1 crossing angle | every wire crossing ≥ 22° (no tangent-like ambiguity) | — |
| **W2 image-only tracer** | a pixel tracer follows the queried wire through crossings and must land on the answer | **yes** |

Every accepted task ships `certificate.json`: seed, generator version, spec hash, image hash, the full gate verdicts, the decoder's own reading, the reasoning trace, the variation signature and the twin link.

### Verifying the verifiers
- **Gate fault injection** (`needlepoint faults`): planted defects (occluded needle, illegible labels, near-threshold reading, wrong answer key, answer leaked in question, missing glyph). **Recall 100% for every class, each caught by its intended gate.** False rejection of clean tasks: 5.7% (n = 300).
- **Checker mutation tests**: the actual Harbor `tests/check.py` is run against correct, within-tolerance, one-tick-off, scale-slipped, flipped, wrong-tag, hallucinated and missing answers. **282/282 behave as expected.**
- **Harbor matrix**: every answer type and both families give nop **0.0** and oracle **1.0** with Harbor 0.25.0 in separate-verifier mode.

---

## Findings: final frozen evaluation (27 Nov 2026, commit f90dee2)

**Frozen dataset** (seeds 20261206–09): 300 industrial instrument tasks (difficulty 1–5, 55 answer-flip twins), 60 healthcare-profile instrument tasks (perceptual reading only), 96 wiring tasks (16 per level), and 80 surface/structure ablation triples. Full report with CIs, charts and tables: **`evidence/final/report/report.html`**. Every task's JSON and every model response is in `evidence/final/`. Images regenerate byte-for-byte from the seeds: `python scripts/verify_evidence.py` (last run 696/696 identical).

| Set | gpt-6.2-astra | claude-opus-5-5 | gpt-6-luna | claude-haiku-5-5 | gemini-3.1-flash-lite |
|---|---|---|---|---|---|
| Instruments, industrial (300) | **99.7%** | 98.3% | 83.7% | 75.3% | 70.7% |
| Instruments, healthcare profile (60) | 98.3% | 98.3% | 81.7% | 63.3% | 61.7% |
| **Wiring (96)** | **95.8%** | **80.2%** | 41.7% | 40.6% | 19.8% |
| Wiring level 6 (14 wires, 18 stages) | 14/16 | **6/16** | 2/16 | 2/16 | 1/16 |
| Text-only blind floor (456) | 0–9% | 18–27% | — | — | — |

Gemini 3.1 Flash-Lite answered all 456 tasks; its last 65 calls completed on 27 Nov after the free-tier daily quota reset. Gemini Pro was not evaluated: it needs a billing-enabled project.

1. **Frontier models have largely solved clean instrument reading.** astra 99.7% and Opus 98.3% on 300 certified tasks, including camera-degraded 5–6-gauge panels (difficulty 5: astra 44/44, Opus 42/44).
2. **Wiring separates models and its difficulty is calibratable.** Opus goes 16, 16, 14, 14, 11, 6 out of 16 across levels 1–6. Luna and Haiku collapse from level 3 (≤ 6/16). astra holds at 14/16 on the hardest levels.
3. **Cheaper models fail on specific, attributable operations.** On ABSTAIN tasks (indicator missing), Flash-Lite still reports a number 65% of the time and Haiku 35%; astra and Opus abstain correctly on every one. On DIFF, Haiku scores 45% and Luna 62%. On COUNT_ALARM, Luna scores 65% and Flash-Lite 35%. Attribution is automatic: tick-snapping, off-by-one-minor-tick, wrong-gauge binding, count off by one.
4. **Validity changes conclusions.** An unvalidated wiring probe suggested astra fails 50%. Those tasks contained 2–6° near-tangent crossings. On certified tasks astra scores 92/96.
5. **The human audit catches what gates cannot.** In a 30-task blind hand-check the human scored 27/30. One miss was a generator defect (a red liquid fill read as an alarm zone) that Opus also fell for. It's fixed by gate G8.
6. **Surface robustness is its own weakness.** Recolouring a dial (same reading) flips correctness on 26% of Haiku's and 10% of Luna's answers. Changing its geometry flips 30% and 12.5% (n = 80 triples, CIs overlap). An earlier n = 40 pilot suggested geometry mattered about twice as much; the larger run did not replicate that. We count structural variation as "meaningful" because it changes what must be perceived, and report surface robustness separately.
7. **No text shortcut.** The text-only blind floor is at or below chance (astra mostly declines to guess). Answers are balanced per group (χ² p = 0.26–1.0).

**Harbor:** all 456 main tasks are exported. A random 12-task sample passes the organizer's matrix **24/24** (nop 0.0, oracle 1.0).
**Gate fault injection on the final configuration:** 100% recall for all 6 defect classes (100 each). Clean candidates wrongly rejected: 17%. That's yield loss, driven by the image-only decoder declining to certify camera-degraded hard-tier panels; those tasks are discarded, never shipped.

## Cost
- Generation and validation: **no API cost**, CPU only. Throughput is 16–37 certified tasks/s (instruments) on one laptop core.
- Evaluation (measured): about $0.009–0.014 per task for gpt-6.2-astra or claude-opus-5-5 at low reasoning effort; about $0.0002 for gpt-6-luna or claude-haiku-5-5.
- Total API spend for all experiments including the final evaluation: **≈ $18** (Anthropic $9.24, OpenAI $8.71, Gemini $0.08).

## Declared models and tools
- **Models under test:** `gpt-6.2-astra`, `gpt-6-luna` (OpenAI Responses API, reasoning effort low, image detail high); `claude-opus-5-5` (effort low; thinking cannot be disabled on this model), `claude-haiku-5-5` (thinking disabled); `gemini-3.1-flash-lite` (thinking level low). No model is used to generate tasks, questions or answers.
- **Libraries:** Pillow, NumPy, SciPy, fontTools, Pydantic, Typer, Jinja2, Matplotlib (source of the bundled DejaVu fonts), provider SDKs (anthropic, openai, google-genai), pytest. Versions are pinned in `requirements.lock`.
- **Task interface:** Harbor 0.25.x.
- **Development assistant:** Claude Code (Anthropic) was used to help write this codebase.
- **Fonts:** DejaVu Sans (Bitstream Vera licence), bundled with `LICENSE_DEJAVU`.

## Known limitations
- **Synthetic-to-real gap.** Renders are schematic. Results describe these task families, not photographs of real equipment.
- **Decoder independence is partial.** Decoders read only pixels plus the instrument's layout box, but share the developer's understanding of instrument semantics. A blind human hand-check (`needlepoint humancheck`) is the third, independent check.
- **The tracer and decoders reject some valid tasks** (yield loss). This slightly biases certified sets towards decoder-friendly layouts.
- **Small cells (n = 8–30).** Treat per-cell differences with their confidence intervals.
- All names, tags and devices are fictional. No personal data is used anywhere.

## Repository layout
```
needlepoint/   spec, catalog, instruments/{dial,linear,digital}, panel, ops, gates, factory,
               wiring, harbor_export, faults, evaluate, analysis, pilot, humancheck, hunt, cli
tests/         determinism, decoders, OCR, gates, checker/score agreement
scripts/       demo.sh (offline end-to-end)
runs/          experiment outputs (tasks, certificates, eval caches, reports)
```

## Licence
MIT for the code (see `LICENSE`). DejaVu fonts under their own licence (`needlepoint/fonts/LICENSE_DEJAVU`).
