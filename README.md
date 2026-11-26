# NEEDLEPOINT: a proof-carrying visual task factory for control-cabinet inspection

*Innodata AI Hackathon 2026, Track 2 (Visual Task Factory)*

NEEDLEPOINT mass-produces **certified** visual tasks of the kind an inspection robot or field technician meets in front of an industrial control cabinet:

- **Instrument panels**: analog dials, linear gauges, 7-segment readouts, alarm bands.
- **Wiring**: tracing a conductor between terminal blocks through crossings.

It then measures **where each multimodal model succeeds or fails, and why**.

Every task is generated *ground-truth first*: a seeded spec, then a deterministic render, then an executable question program. A task is shipped only if **an image-only decoder re-derives the answer from the pixels** and every validation gate passes. The gates are themselves tested by fault injection.

> Status: active development for the 6 Dec 2026 submission. Numbers below come from real runs (26 Nov 2026) and are reproducible from `runs/`.

---

## Quick start

### Docker (what judges run, fully offline)
```bash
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

## Findings so far (26 Nov 2026)

Accuracy on certified tasks; 95% Wilson CIs are in `runs/*/pilot_report.json`.

| Task set | gpt-6.2-astra | claude-opus-5-5 | gpt-6-luna | claude-haiku-5-5 |
|---|---|---|---|---|
| Instrument panels, difficulty 1–3 (105) | **100%** | 92.4% | 80.0% | 65.7% |
| Instrument panels, difficulty 4–5, degraded capture (70) | **100%** | 98.6% | 87.1% | 74.3% |
| Wiring ladder level 1 → 6 (8 each) | 8,8,8,7,8,7 /8 | 8,8,7,8,**4,1** /8 | 5,5,2,3,1,2 /8 | 8,5,4,3,1,**0** /8 |
| Text-only blind floor (105) | 0% (declines to guess) | 25.7% (≈ chance) | — | — |

1. **Frontier models have largely solved clean instrument reading.** GPT-6.2-astra scored 100% on 175 certified instrument tasks, including camera-degraded panels with 5–6 gauges.
2. **Wire tracing exposes a calibratable failure region.** Claude Opus 5.5 falls from 100% to 12% as wires and crossings grow. Haiku 5.5 reaches 0% at the top level. Accuracy falls almost monotonically with the difficulty knob.
3. **Cheaper models fail in attributable ways.** Automatic error attribution: `off_by_one_minor_tick`, `snapped_to_major_tick`, `interpolation_error_2_3_ticks`, `binding_error_read_other_instrument`, `count_off_by_one`. They also read a gauge correctly but take the wrong alarm decision on 20–40% of pairs.
4. **Validity changes conclusions.** An unvalidated wiring probe suggested "GPT-6.2-astra fails wire tracing 50% of the time". Every one of those tasks contained near-tangent crossings (1.9–5.7°). On certified tasks (all crossings ≥ 22°, image-only tracer agrees) astra scores **16/16**, even on the hardest long-jump layouts. **Naive generation overstated the failure rate.**
5. **The human audit catches what gates cannot.** In a 30-task blind hand-check the human scored 27/30 (astra 30, Opus 27, Luna 20, Haiku 16). One miss was a real generator defect that both the human and Opus fell for: a red liquid fill read as an alarm zone. Red is now reserved for alarm meaning, enforced by gate G8.
6. **Structure moves models more than surface (where they are not at ceiling).** Each of 40 dial tasks had its colours changed (same reading) or its geometry changed (same reading). Haiku 5.5 flipped correctness on 25% of colour-only edits and 45% of geometry edits, and only geometry lowered accuracy (82.5% → 72.5%). Luna 6 sat at ceiling, so neither kind of edit moved it. The CIs overlap at n = 40, so a larger run is planned.
7. **No text shortcut.** Blind accuracy is at chance (and astra refuses to guess), except a guessable answer prior for COUNT_ALARM, which is being re-balanced.

## Cost
- Generation and validation: **no API cost**, CPU only. Throughput is 16–37 certified tasks/s (instruments) on one laptop core.
- Evaluation (measured): about $0.009–0.014 per task for gpt-6.2-astra or claude-opus-5-5 at low reasoning effort; about $0.0002 for gpt-6-luna or claude-haiku-5-5.
- Total API spend for every experiment above: **≈ $7**.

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
