# NEEDLEPOINT: technical explanation

This document covers the five topics the participant guide asks for: design decisions, core assumptions, reused components, model choices and task variation strategy. Measured results are in [`evidence/final/report/report.md`](../evidence/final/report/report.md). How each claim was validated is in [`docs/VALIDATION.md`](VALIDATION.md).

**Track:** Track 2, Visual Problem & Model Evaluation.
**Image family:** industrial control-cabinet inspection. Instrument panels (analog dials, linear gauges, 7-segment readouts, alarm bands) and wiring diagrams (trace a conductor between terminal blocks through crossings).
**Practical impact:** inspection robots, remote-operations copilots and assistive tools for field technicians all need to read gauges and trace wires correctly. A wrong reading on an alarm question is a safety problem, not a cosmetic one.

---

## 1. Design decisions

| Decision | What we did | Why |
|---|---|---|
| **Ground truth first** | A seeded `spec` (instrument kinds, scales, needle values, alarm bands, wire permutation) is created first. The image is a deterministic render of it, and the answer is computed from it. | The answer can never drift from the image. No model writes or labels any answer. |
| **Questions are programs** | Each question is an executable operation over the spec: READ, THRESH, COMPARE, DIFF, COUNT_ALARM, SCALE, BIND, ABSTAIN and TRACE. Each emits answer, tolerance, unit and a step-by-step trace. | Answers are reproducible and checkable. Difficulty is counted in reasoning steps, not guessed. |
| **An independent pixel check on every task** | Gate G4 uses image-only decoders (dial, linear, 7-segment, font-template OCR); W2 uses a wiring tracer. They re-derive the answer from the PNG plus the instrument's layout box, without reading the spec values. | A generator bug (wrong key, occluded needle, misdrawn tick) is caught by something that did not produce it. |
| **Gates, then certificate** | Every candidate passes G0–G8 (instruments) or W1–W4 (wiring). Accepted tasks ship `certificate.json` with seed, spec hash, image SHA-256, gate verdicts, decoder reading and trace. | Every shipped task carries the proof of its own validity; rejected candidates are counted, never shipped. |
| **Test the tests** | Fault injection plants six defect classes. Checker mutation tests run the real `tests/check.py` against near-miss answers. | The guide recommends mutation testing; the same idea applies to the gates themselves. |
| **Answer-flip twins** | The same panel is re-rendered with one needle moved across a threshold, so the correct answer flips. | Separates seeing from guessing: a model that answers both twins right must have read the needle. |
| **Answer balancing** | The balancer equalises answer frequencies within each group (yes/no, option position, DIFF sign, count, scale quartile). | Text-only guessing stays at chance (measured χ² p = 0.26–1.0; blind floor ≤ chance). |
| **Calibrated difficulty** | Instruments: 1–6 gauges per panel, sweep, tick density, alternate labels, camera degradation. Wiring: 4–14 wires, 3–18 shuffle stages, jump length. | Difficulty is a knob, and results show it is monotone for most models (wiring level 1 → 6). |
| **Harder tasks without losing proof** (added for the finale) | Wiring levels 7–9 (16–20 wires, 22–30 shuffle stages) and MAP tasks that ask for 6–8 wires at once. A MAP task only asks about wires the image-only tracer proved. | Frontier models were at 96–100% on single answers. Asking for several proven parts is harder and needs no new kind of ground truth. |
| **Partial credit, one scorer** | MAP is scored as the share of asked wires correct. Case, spacing, hyphens, bare numbers, a list in the asked order, or pairs written as text all count. `needlepoint/mapscore.py` is used by the evaluation harness and inlined into the Harbor checker. | A mostly right answer isn't scored the same as a wrong one, valid alternative forms aren't penalised, and the two scorers can't drift apart. |
| **Two output formats** | Native task bundles (`task.json`, `answer.json`, `certificate.json`, `image.png`) and Harbor 0.25 packages (`instruction.md`, `environment/`, `solution/`, `tests/`, `task.toml`). | The organizers' Harbor interface works unchanged on our visual tasks: nop gives 0.0, oracle gives 1.0. |
| **Offline, deterministic, CPU only** | Generation, gates, reports and the Studio never call a model API. Bundled fonts; pinned Docker base image digest. | Judges can rerun everything in Docker without keys, with byte-identical images. |
| **Budget-capped evaluation** | Every provider has a hard spend cap checked before each call; responses are cached on disk. | Evaluation is affordable (~$18 for 5 models × 456 tasks plus ablations) and re-running costs nothing. |

## 2. Core assumptions

1. **The spec is correct by construction, and the render is faithful to it.** We do not take the second half on trust: G3 checks the evidence pixels were not overdrawn, and G4/W2 re-read the answer from pixels.
2. **A schematic render is a fair proxy for the perception skill.** The images are clean 2D schematics with optional camera degradation (blur, noise, JPEG, uneven light), not photographs. Findings are about these task families, which we state as a limitation.
3. **Tolerance is half a minor tick.** A reading is correct within ±½ of the smallest printed graduation (summed for DIFF, scaled for SCALE). Alarm questions keep a margin of at least 6° on dials, 3% on linear gauges and 2 steps on displays, so the correct yes/no is visually unambiguous.
4. **Wire crossings must be legible.** A crossing narrower than 22° is treated as ambiguous and rejected (W1). This assumption is backed by data: tasks with 2–6° crossings produced a false "frontier model fails 50%" result.
5. **Colour carries meaning.** Red is reserved for alarm bands (gate G8), because a blind human audit found a red liquid fill being read as an alarm zone.
6. **Decoders are independent of the spec, but not of the developer.** They read only pixels and layout boxes, but they share the developer's model of what a gauge means. The blind human audit is the third, independent check.

## 3. Reused components

| Component | Use |
|---|---|
| **Pillow, NumPy** | Rendering, camera degradation, pixel statistics |
| **SciPy (`ndimage`)** | Connected components and filtering in the decoders, OCR and wiring tracer |
| **fontTools + DejaVu fonts** (Bitstream Vera licence, bundled) | Glyph-coverage gate G1; identical text rendering on every machine; Studio web fonts (subsetted WOFF2) |
| **Typer**, which is built on **pallets/click** (click 8.5.1) | The `needlepoint` command-line interface |
| **Pydantic** | Spec, task and certificate schemas |
| **FastAPI + Uvicorn** | REST API and the Studio web app |
| **Matplotlib, Jinja2** | Evidence report charts and HTML |
| **Harbor 0.25** (organizer-specified) | Task package format and the nop/oracle validation matrix |
| **Provider SDKs** (anthropic, openai, google-genai) | Model evaluation only |
| **pytest; Playwright + axe-core** | Unit tests; cross-browser and accessibility checks for the Studio |
| **Claude Code** (Anthropic) | Development assistant used to help write this codebase |

No pretrained vision model, OCR engine or dataset is used anywhere in generation or validation. The decoders and OCR are written from scratch in `needlepoint/instruments/` and `needlepoint/ocr.py`. Exact versions are pinned in `requirements.lock`.

## 4. Model choices

**No model is used to create tasks, questions or answers.** Models appear only as subjects of the evaluation.

| Model | Why it is in the panel | Settings |
|---|---|---|
| `gpt-6.2-astra` | Strongest available OpenAI model (frontier ceiling) | Responses API, reasoning effort low, image detail high |
| `claude-opus-5-5` | Frontier model from a second vendor | Effort low (thinking cannot be disabled on this model) |
| `gpt-6-luna` | Mid/low-cost tier: what a cost-sensitive deployment would pick | Reasoning effort low, image detail high |
| `claude-haiku-5-5` | Low-cost tier from a second vendor | Thinking disabled |
| `gemini-3.1-flash-lite` | Third vendor, lowest-cost tier | Thinking level low |

**Why this panel.** Three vendors and two price tiers (about $0.01 vs $0.0002 per task) let the findings answer a deployment question: which model is safe to use for which inspection operation, and what does that cost. Low reasoning effort keeps the comparison about perception rather than long deliberation, and keeps the budget under the event's credit limits.

**Baselines.** A text-only "blind" run (same question, no image) on the frontier models measures shortcut solvability. Answer-flip twins measure consistency.

## 5. Task variation strategy

The guide warns that rewording or renaming is not variation. NEEDLEPOINT varies **what must be perceived and computed**:

- **9 operations** with different reasoning: read a value, decide against a band or printed limit, compare two gauges, subtract readings, count gauges in alarm, apply a printed multiplier, bind a tag to a look-alike gauge, recognise that the reading cannot be determined, and trace a wire.
- **3 instrument types** with different decoding problems (angle, fill level, segments), plus a separate wiring family.
- **Structural knobs:** panel size 1–6, sweep 180–300°, tick density, alternate labelling, scale families and units, alarm placement, crossings 4–14 wires × 3–18 stages, jump length.
- **Reasoning depth:** 1 to 5 steps per task, recorded in each trace.
- **Two domain profiles:** industrial and a healthcare-equipment profile (perceptual reading only, no clinical decisions).

**How variation is measured, not asserted.** The variation ledger computes a **structural signature** per task: operation, family, instrument kinds, scale family, panel size, steps and difficulty. It reports distinct signatures, effective number and normalised entropy. The final 300-task instrument set has 207 distinct signatures (normalised entropy 0.971) and 0 true duplicates (perceptual hash plus signature).

**Surface vs structure.** Colours, bezels and backgrounds are logged separately as **surface variation and not counted as meaningful**. A controlled ablation (80 triples) measures how much each kind changes model behaviour. Surface changes alone flip 26% of Haiku's answers, so surface robustness is reported as its own finding.

**Reproducibility.** A recipe file (`recipes/final-2026-11.json`) plus the generator version fully determines the dataset. `scripts/verify_evidence.py` regenerates all 696 evidence images and matches every SHA-256.
