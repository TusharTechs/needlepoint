<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="studio/static/brand/logo-wordmark-dark.svg">
    <img src="studio/static/brand/logo-wordmark.svg" alt="NEEDLEPOINT, certified visual tasks" height="96">
  </picture>
</p>

<h3 align="center">Certified visual tasks for multimodal AI. Every answer proven from the pixels.</h3>

<p align="center">
  <a href="https://huggingface.co/spaces/TechTush/needlepoint"><img alt="Live Studio on Hugging Face" src="https://img.shields.io/badge/live-Studio%20on%20Hugging%20Face-22D3EE?logo=huggingface&logoColor=white"></a>
  <a href="https://youtu.be/3xCQ09cFSQw"><img alt="Demo video" src="https://img.shields.io/badge/demo-3%20min%20video-FF4D5E?logo=youtube&logoColor=white"></a>
  <img alt="Innodata AI Hackathon 2026, Track 2" src="https://img.shields.io/badge/Innodata%20AI%20Hackathon-Track%202-7C5CFF">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-22D3EE?logo=python&logoColor=white">
  <img alt="Runs offline in Docker" src="https://img.shields.io/badge/docker-offline%20%26%20reproducible-22D3EE?logo=docker&logoColor=white">
  <img alt="Harbor 0.25 compatible" src="https://img.shields.io/badge/Harbor-0.25%20compatible-16233F">
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-16233F">
</p>

**NEEDLEPOINT** is a factory for **certified** visual evaluation tasks in industrial control-cabinet inspection: analog dials, linear gauges, 7-segment displays, alarm bands and wiring diagrams. These are what an inspection robot, a remote-operations copilot or a field technician's assistant must read correctly. A wrong answer to "is this gauge in alarm?" is a safety problem.

Most generated benchmarks trust their generator. NEEDLEPOINT doesn't:

- Ground truth comes first, the image is a deterministic render of it, and every question is an executable program.
- A task ships only if an **independent, image-only decoder reads the same answer back from the pixels** and every validation gate passes.
- The gates are mutation-tested too.

Then it measures **where each multimodal model succeeds or fails, and why**.

<p align="center">
  <img src="evidence/final/instruments/tasks/np-a621b6a37ecd/image.png" width="32%" alt="Instrument panel with two dials and two digital displays; dial PT-713 has no needle">
  <img src="evidence/final/instruments/tasks/np-c3e4acfdecec/image.png" width="32%" alt="Instrument panel with two digital displays and a linear gauge; ET-474 reads above its 197.2 V alarm limit">
  <img src="evidence/final/wiring/tasks/w-05c64c71c811/image.png" width="32%" alt="Wiring diagram: 12 wires from terminals L1–L12 to R1–R12 with many crossings">
</p>
<p align="center"><sub><b>Three certified tasks from the frozen set.</b> "What is the reading of PT-713?" → <i>cannot determine</i> (no needle; Gemini 3.1 Flash-Lite answered 300) · "Is ET-474 in its alarm range?" → <i>yes</i> (GPT-6 Luna and Claude Haiku 5.5 said no) · "Follow the wire from L9" → <i>R9</i> (GPT-6.2-astra said R12, Claude Opus 5.5 said R11)</sub></p>

## For judges: everything in one place

| What | Link |
|---|---|
| ▶ **Demo video** (3 min, end-to-end walkthrough) | https://youtu.be/3xCQ09cFSQw |
| **Run it** (one Docker command, offline, no keys) | [Quick start](#quick-start) |
| 🟢 **Live Studio** (no install; first load can take about a minute if it's asleep) | https://huggingface.co/spaces/TechTush/needlepoint · direct app: https://techtush-needlepoint.hf.space |
| **Findings**: 456 certified tasks × 5 models | [Results](#results-at-a-glance) · full report: [`report.md`](evidence/final/report/report.md) (self-contained [`report.html`](evidence/final/report/report.html) to download) |
| **Harder tasks and partial credit**: wiring levels 7–9, multi-wire MAP tasks | [Harder tasks](#harder-tasks-and-partial-credit-added-for-the-finale) · [`evidence/frontier/REPORT.md`](evidence/frontier/REPORT.md) |
| **Technical explanation**: design decisions, assumptions, reused components, model choices, variation strategy | [`docs/TECHNICAL.md`](docs/TECHNICAL.md) |
| **Validation evidence**: test logs, metrics, failure cases, manual fixes, mutation testing | [`docs/VALIDATION.md`](docs/VALIDATION.md) · logs in [`evidence/final/logs/`](evidence/final/logs) |
| **Sample outputs**: every task, answer key, certificate and model response | [`evidence/final/`](evidence/final) |
| **Harbor 0.25 packages** with nop/oracle results | [`evidence/final/harbor_validation/`](evidence/final/harbor_validation) |
| **Dataset recipe** (rebuilds the frozen set byte for byte) | [`recipes/final-2026-11.json`](recipes/final-2026-11.json) |
| **Accessibility** (WCAG 2.2 AA target, 3 browser engines) | [`docs/ACCESSIBILITY.md`](docs/ACCESSIBILITY.md) |
| **Requirement-by-requirement checklist** | [Submission checklist](#submission-checklist) |

## Results at a glance

Frozen evaluation (27 Nov 2026): 456 certified tasks, 5 models from 3 vendors.

| Set | GPT-6.2-astra | Claude Opus 5.5 | GPT-6 Luna | Claude Haiku 5.5 | Gemini 3.1 Flash-Lite |
|---|---|---|---|---|---|
| Instruments, industrial (300) | **99.7%** | 98.3% | 83.7% | 75.3% | 70.7% |
| Instruments, healthcare profile (60) | 98.3% | 98.3% | 81.7% | 63.3% | 61.7% |
| **Wiring (96)** | **95.8%** | 80.2% | 41.7% | 40.6% | 19.8% |
| Wiring, hardest level (14 wires, 18 stages) | 14/16 | **6/16** | 2/16 | 2/16 | 1/16 |

- **Frontier models have nearly solved instrument reading.** Wire tracing still separates them: Claude Opus 5.5 falls from 16/16 to 6/16 as the wiring gets harder.
- **Cheaper models make up readings.** On gauges with no needle, Gemini 3.1 Flash-Lite still gives a number 65% of the time.
- **Validity changes conclusions.** An unvalidated probe said a frontier model fails 50% of wire traces, but every one of those tasks had near-tangent, ambiguous crossings. On certified tasks it scored 16/16.
- **The benchmark is verified, not trusted:**
  - planted defects: **100%** caught across 6 classes;
  - grader mutation tests: **282/282**;
  - Harbor nop/oracle matrix: **24/24**;
  - reproducibility from seeds: **696/696** byte-identical images;
  - one blind human audit, whose finding became gate G8.

## Harder tasks and partial credit (added for the finale)

Frontier models score 96–100% on most single-answer tasks, so the factory now generates harder certified wiring tasks:
- **Levels 7–9:** 16, 18 and 20 wires, with 22–30 shuffle stages. They pass the same W1 and W2 gates as levels 1–6.
- **MAP tasks:** one question asks for several wires (6–8 per task). The score is **partial credit**, the share of asked wires traced correctly, so one slip doesn't zero a mostly right answer. A wire is only asked if the image-only tracer has proved it. Valid alternative answer forms are accepted: case, spacing, hyphens, a list in the asked order, or pairs written as text.

| Frontier set (certified) | GPT-6.2-astra | GPT-6 Luna |
|---|---|---|
| TRACE, levels 7–9 (36 tasks) | 34/36 (94%) | 7/36 (19%) |
| MAP, levels 5–9 (60 tasks): every asked wire correct | **48/60 (80%)** | 0/60 |
| MAP, levels 5–9: partial credit (share of wires correct) | 96% | 5% |

- **Several wires at once is harder than one wire, even for the strongest model.** astra's all-correct rate falls from 94% to 80%, but per wire it is still 96%: its misses are usually a single wire per diagram. Only partial credit shows this.
- **Weaker models refuse.** GPT-6 Luna answers "cannot determine" for every asked wire on 47 of the 60 MAP diagrams, even though each asked wire is proven traceable.
- **Cost of difficulty:** gate acceptance falls to 19–34% at levels 8–9. The generator stays fast at about 0.1 s per candidate.

Full tables, confidence intervals and gate acceptance: [`evidence/frontier/REPORT.md`](evidence/frontier/REPORT.md). Every task, answer key, certificate and model response is in [`evidence/frontier/`](evidence/frontier). Regenerate with `needlepoint generate --family wiring --wiring-op MAP --levels 5,6,7,8,9 --n 12 --seed 109 --out <dir>`.

## Why NEEDLEPOINT stands out

| | |
|---|---|
| **Proof-carrying tasks** | Each task ships a `certificate.json`: seed, spec hash, image SHA-256, every gate verdict, the decoder's own reading and the reasoning trace. |
| **Independent pixel checks** | Image-only decoders for dials, linear gauges and 7-segment displays (with a from-scratch OCR), plus a wiring tracer, re-derive answers without seeing the spec. |
| **Verifiers that are themselves verified** | Fault injection measures each gate's recall; mutation tests prove the grader rejects near-miss answers. |
| **Calibrated difficulty** | Difficulty knobs give monotone curves (wiring levels 1→6), so the factory can target any model's failure region. |
| **No shortcuts** | Answers are balanced per group, and answer-flip twins prove the model read the needle. A text-only blind floor stays at or below chance. |
| **Real product, not a script** | The Studio web app and REST API, Verifier Lab, proof overlays, a cost estimator, exports (JSONL, Harbor, bundles) and versioned recipes. |
| **Cheap and offline** | CPU-only generation at 7.5–37 certified tasks/s with no API cost. The whole 5-model evaluation cost about $18. |

## Architecture

```mermaid
flowchart TB
    R["Recipe / seed + difficulty profile"] --> S["Spec (ground truth)"]
    S --> D["Deterministic render<br/>Pillow · NumPy · bundled fonts"]
    S --> Q["Question program<br/>READ · THRESH · COMPARE · DIFF · COUNT_ALARM<br/>SCALE · BIND · ABSTAIN · TRACE"]
    D --> G
    Q --> G
    F["Fault injection +<br/>checker mutation tests"] -. tests .-> G
    subgraph G["Validation gates"]
        G1["G0–G3, G5–G8<br/>determinism · glyphs · legibility · visibility<br/>margin · leak · duplicates · reserved red"]
        G4["G4 image-only decoders + OCR<br/>W1 crossing angle · W2 wire tracer"]
    end
    G -- reject --> X["Rejection log<br/>(counted, never shipped)"]
    G -- accept --> C["Certified task<br/>image · question · key · certificate"]
    C --> T["Answer-flip twins · answer balancer · variation ledger"]
    T --> O1["Bundles / JSONL"]
    T --> O2["Harbor 0.25 packages<br/>nop = 0 · oracle = 1"]
    T --> E["Evaluation (optional)<br/>cached · budget-capped<br/>OpenAI · Anthropic · Gemini"]
    E --> A["Scoring · Wilson CIs · blind baseline<br/>automatic error attribution"]
    A --> REP["Evidence report + Studio capability map"]
```

Everything above the evaluation box runs offline on one CPU core. Only the optional evaluation step calls model APIs.

## Quick start

### Option A: Docker (any OS, what judges run)
Needs [Docker](https://docs.docker.com/get-docker/). No API keys, no network after the build.
```bash
git clone https://github.com/TusharTechs/needlepoint && cd needlepoint
docker build -t needlepoint .
docker run --rm -v "$PWD/runs:/opt/needlepoint/runs" --entrypoint scripts/demo.sh needlepoint 4242
```
In about 40 s this generates certified instrument and wiring tasks for seed `4242`, runs the fault-injection and mutation suites, and exports Harbor packages to `./runs/demo-4242/`. On Windows PowerShell, use `${PWD}` instead of `$PWD`.

### Run the Studio web app
Try it live with no install: https://huggingface.co/spaces/TechTush/needlepoint. To run it yourself:
```bash
docker run --rm -p 8000:8000 needlepoint serve --host 0.0.0.0
```
Then open http://localhost:8000. The interactive API docs are at http://localhost:8000/docs.

### Option B: local Python (macOS, Linux, Windows)
Needs **Python 3.12 or newer**.

macOS / Linux:
```bash
git clone https://github.com/TusharTechs/needlepoint && cd needlepoint
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock && pip install --no-deps -e .
```

Windows (PowerShell):
```powershell
git clone https://github.com/TusharTechs/needlepoint; cd needlepoint
py -3.12 -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.lock; pip install --no-deps -e .
```

Then, on any OS:
```bash
needlepoint serve                                                  # Studio at http://127.0.0.1:8000
needlepoint generate --out runs/demo --n 200 --seed 42             # certified instrument panels
needlepoint generate --out runs/wire --family wiring --n 8 --seed 42   # wiring ladder, 8 per level
needlepoint faults   --out runs/demo                               # gate recall + checker mutation tests
needlepoint harbor   --out runs/demo --limit 20                    # Harbor 0.25 packages
needlepoint ledger   --out runs/demo                               # variation ledger
needlepoint report   --run runs/demo --run runs/wire --dest runs/report   # evidence report (Markdown + HTML)
needlepoint recipe   recipes/final-2026-11.json                    # rebuild the 456-task frozen set
python -m pytest -q                                                # 13 tests
python scripts/verify_evidence.py                                  # regenerate evidence images, compare SHA-256
```
With [uv](https://docs.astral.sh/uv/) instead of pip: `uv venv --python 3.12 .venv && uv pip install -r requirements.lock && uv pip install --no-deps -e .`

### Harbor validation matrix (organizer interface)
```bash
pip install "harbor==0.25.*"
harbor run -p runs/demo/harbor/<task_id> -a nop    -k 1 -o out/nop    --no-delete -y   # expect reward 0.0
harbor run -p runs/demo/harbor/<task_id> -a oracle -k 1 -o out/oracle --no-delete -y   # expect reward 1.0
```

### Model evaluation (optional, needs API keys)
Copy `.env.example` to `.env` and fill in only the providers you use. Responses are **cached**, and each provider has a **hard spend cap** checked before every call.
```bash
needlepoint eval --out runs/demo --model claude-opus-5-5 --model gpt-6.2-astra
needlepoint eval --out runs/demo --model gpt-6.2-astra --blind     # text-only shortcut floor
needlepoint budget
```

## NEEDLEPOINT Studio

Studio runs entirely offline and never calls model APIs.

- **Factory:** generate certified batches live (family, profile, difficulty, seed) and watch the gate funnel.
- **Proof view:** overlays exactly what the image-only decoder read (dial centre, ticks, OCR'd labels, needle; traced wire path).
- **Twin slider:** compare the two images of an answer-flip pair.
- **Verifier Lab:** plant a defect and watch which gate catches it.
- **Capability Map:** accuracy by operation and difficulty, cost against accuracy, and error attribution from the frozen evaluation.
- **Cost estimator:** uses measured per-task costs.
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

**Accessibility:** WCAG 2.2 AA target. `scripts/ui_check.py` tests Chrome, Firefox and WebKit at 320, 375 and 1440 px. Latest run: no horizontal overflow, 0 console errors, **0 axe-core violations**, and key flows pass in all three engines. The page also respects reduced motion and supports keyboard-only use. Fonts are bundled, so it renders the same everywhere, offline.

## How it works

### Families and question operations
| Family | Operations | Difficulty knobs |
|---|---|---|
| Instruments | READ, THRESH (alarm band / printed limit), COMPARE, DIFF, COUNT_ALARM, SCALE (printed multiplier), BIND (look-alike gauges), ABSTAIN (indicator missing → "cannot determine") | instruments per panel 1–6, sweep 180–300°, minor-tick density, labels on every/alternate major, camera degradation (blur, noise, JPEG, uneven light) |
| Wiring | TRACE (which right terminal does wire L*k* reach?), MAP (where do several wires end? partial credit) | wires 4–20 (levels 1–9), shuffle stages 3–30, jump length 1–7 slots, wires asked per MAP task |

**Answer balancing.** Every possible answer is kept equally frequent within its group: yes/no, the correct option's position in COMPARE, the sign of DIFF, count-in-alarm per panel size, and the scale quartile of readings. Measured χ² p-values against uniform on the frozen set are 0.26–1.0.

**Meaningful variation.** Each task gets a **structural signature**: operation, family, instrument kinds, scale family, panel size, steps and difficulty. The frozen 300-task instrument set has 207 distinct signatures (normalised entropy 0.971) and 0 duplicates. Colours and fonts are logged separately as surface variation and are **not** counted as meaningful.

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
| **W2 image-only tracer** | a pixel tracer follows the queried wire through crossings and must land on the answer; for MAP, every asked wire must be reproduced | **yes** |

### Verifying the verifiers
- **Gate fault injection** (`needlepoint faults`) plants six defect classes: occluded needle, illegible labels, near-threshold reading, wrong answer key, answer leaked in question, missing glyph. On the final configuration recall is **100% for every class (n = 100 each), each caught by its intended gate**. 17% of clean candidates are also rejected (mostly camera-degraded hard panels the decoder won't certify). They're discarded, never shipped.
- **Checker mutation tests** run the real Harbor `tests/check.py` against correct, within-tolerance, one-tick-off, scale-slipped, flipped, wrong-tag, hallucinated and missing answers. **282/282 behave as expected.** For the frontier set, a further **804/804** cover partial credit: one wire wrong, two swapped, all shifted, half missing, and alternative answer forms.
- **Harbor matrix:** nop **0.0** and oracle **1.0** for every answer type and both families, with Harbor 0.25 in separate-verifier mode (12 random tasks, 24/24).
- **Blind human audit:** the human scored 27/30. The audit found one real generator defect (a red liquid fill read as an alarm zone, which Claude Opus 5.5 also misread). It is now gate G8.

## Detailed findings

**Frozen dataset** (seeds 20261206–09, commit f90dee2):
- 300 industrial instrument tasks (difficulty 1–5, 55 answer-flip twins);
- 60 healthcare-profile instrument tasks (perceptual reading only);
- 96 wiring tasks (16 per level);
- 80 surface/structure ablation triples.

Every task's JSON and every model response is in [`evidence/final/`](evidence/final).

1. **Frontier models have largely solved clean instrument reading.** astra scores 99.7% and Opus 98.3% on 300 certified tasks, including camera-degraded panels with 5–6 gauges (difficulty 5: astra 44/44, Opus 42/44).
2. **Wiring separates models, and its difficulty is calibratable.** Opus scores 16, 16, 14, 14, 11 and 6 out of 16 across levels 1–6. Luna and Haiku collapse from level 3 (≤ 6/16). astra holds at 14/16 on the hardest levels.
3. **Cheaper models fail on specific operations, and the failures are attributed automatically.**
   - ABSTAIN (indicator missing): Flash-Lite still reports a number 65% of the time, Haiku 35%. astra and Opus abstain correctly every time.
   - DIFF: Haiku 45%, Luna 62%.
   - COUNT_ALARM: Luna 65%, Flash-Lite 35%.
4. **Validity changes conclusions.** An unvalidated wiring probe suggested astra fails 50%, but its tasks had 2–6° near-tangent crossings. On certified tasks astra scores 92/96.
5. **Surface robustness is its own weakness.** Recolouring a dial (same reading) flips 26% of Haiku's answers and 10% of Luna's. Changing its geometry flips 30% and 12.5% (n = 80 triples; the confidence intervals overlap).
6. **No text shortcut.** The text-only blind floor is at or below chance: astra 7%, Opus 25%.

**Cost:** generation and validation are CPU-only with no API cost. Evaluation costs about $0.0093/task (astra), $0.0099 (Opus) and $0.0002–0.0003 (Luna, Haiku, Flash-Lite). All experiments together cost about $18.

## Known limitations
- **Synthetic-to-real gap.** Renders are schematic; results describe these task families, not photographs of real equipment.
- **Decoder independence is partial.** Decoders read only pixels and layout boxes, but share the developer's understanding of what an instrument means. The blind human audit is the third, independent check.
- **Yield loss.** The decoders and tracer reject some valid tasks, which slightly biases certified sets toward decoder-friendly layouts. At wiring levels 8–9 only 19–34% of candidates pass, so certified hard diagrams may be somewhat easier than uncertified ones. MAP only asks about wires the tracer proved, for the same reason.
- **Small cells (n = 8–30).** Read per-cell differences together with their confidence intervals.
- All tags and devices are fictional. No personal data is used anywhere.

## Submission checklist

**Track 2: Visual Problem & Model Evaluation.** In the guide's words, teams "select their own image family and define a visual problem with practical impact", and submit the pipeline, task outputs and findings on model strengths and weaknesses.

| Guide requirement | Where | Verified |
|---|---|---|
| Runnable source code with setup and execution instructions | [Quick start](#quick-start) | Fresh clone → Docker build → demo → tests → Studio: [`docker_clean_clone.log`](evidence/final/logs/docker_clean_clone.log) |
| Sample outputs: generated tasks and model evaluation findings | [`evidence/final/`](evidence/final), [findings](#detailed-findings), [`report.md`](evidence/final/report/report.md) | 696/696 images regenerate byte-for-byte: [`verify_evidence.log`](evidence/final/logs/verify_evidence.log) |
| Validation evidence: test logs, metrics, failure cases, manual fixes, mutation testing | [`docs/VALIDATION.md`](docs/VALIDATION.md) | Fault recall 100%; mutation tests 282/282 (+ 804/804 partial-credit); Harbor 24/24; [`pytest.log`](evidence/final/logs/pytest.log) |
| Technical explanation: design, assumptions, reused components, model choices, variation | [`docs/TECHNICAL.md`](docs/TECHNICAL.md) | One section per topic |
| Walkthrough demo | https://youtu.be/3xCQ09cFSQw | Recorded from the real Studio and CLI |
| Implementation & repeatability in Docker | `Dockerfile` (pinned base image digest) | Offline; same seed gives identical images across machines |
| Validity & validation evidence | Gates, decoders, twins, Harbor matrix | nop 0.0 / oracle 1.0 on 24/24 |
| Task quality & novelty | 9 operations, 4 visual problem types, calibrated difficulty | 207 distinct structural signatures in 300 tasks |
| Models and tools declared | [Built with](#built-with) | Includes the development assistant |
| Security scope: no tests needing network or real credentials | Graders run offline; keys only for the optional evaluation, read from environment variables | `.env` is git-ignored |

**About the three starter repositories** (`pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`): the guide lists them under *Track 1 Starter Repositories*. In the intro session the organizers said Track 1 teams get a repository and Track 2 teams pick a problem (an image family). NEEDLEPOINT is a Track 2 entry, so its tasks are images and questions rather than code changes. It still uses the shared organizer interface: every task exports as a **Harbor 0.25** package and passes the official nop/oracle matrix. Its command line is built on **pallets/click** (through Typer).

## Repository layout
```
needlepoint/     the factory: spec, catalog, instruments/{dial,linear,digital}, ocr, panel, ops, gates,
                 factory, wiring, harbor_export, faults, ledger, evaluate, analysis, report, ablation,
                 humancheck, server (REST API), cli; hunt and atlas_probe are the research probes
                 behind the validity finding
studio/static/   Studio web app (vanilla JS/CSS, bundled fonts, brand assets)
recipes/         versioned dataset recipes (final-2026-11.json rebuilds the frozen set)
evidence/final/  frozen dataset, every model response, report, Harbor validation, human audit, logs
docs/            TECHNICAL.md, VALIDATION.md, ACCESSIBILITY.md
tests/           determinism, decoders, OCR, gates, checker/score agreement, REST API
scripts/         demo.sh, verify_evidence.py, final_eval.py, build_evidence.py, ui_check.py
```
`runs/` is created locally by the commands above and is not committed.

## Built with

- **AI tools used to build it:**
  - **Claude Code** (Anthropic), the development assistant used to help write the codebase.
  - No AI model generates the tasks, questions or answers. They come from code and are checked by code.
- **Models evaluated:**
  - GPT-6.2-astra and GPT-6 Luna (OpenAI Responses API);
  - Claude Opus 5.5 and Claude Haiku 5.5 (Anthropic API);
  - Gemini 3.1 Flash-Lite (Gemini API).
- **Technologies:**
  - Python 3.12+, Pillow, NumPy, SciPy and fontTools for rendering, the decoders and OCR;
  - Pydantic; Typer (on pallets/click);
  - FastAPI and Uvicorn; a vanilla JS/CSS Studio;
  - Matplotlib and Jinja2 for reports;
  - Harbor 0.25 task format; Docker; pytest; Playwright with axe-core;
  - DejaVu fonts.

  Versions are pinned in [`requirements.lock`](requirements.lock). Model settings are in [`docs/TECHNICAL.md`](docs/TECHNICAL.md#4-model-choices).

## Licence
[MIT](LICENSE) for the code. The bundled DejaVu fonts are under their own licence ([`needlepoint/fonts/LICENSE_DEJAVU`](needlepoint/fonts/LICENSE_DEJAVU)).
