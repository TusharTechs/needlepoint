# NEEDLEPOINT: validation evidence

This document covers what the participant guide asks for under validation evidence: test logs, execution metrics, failure cases, documented manual fixes and mutation testing. Every number links to a file in this repository.

## 1. Test logs

| Check | Result | Log |
|---|---|---|
| Unit tests (determinism, decoders, OCR, gates, checker/score agreement, REST API, partial-credit scoring, MAP certification) | **17/17 pass** (macOS, and inside the Docker image) | [`evidence/final/logs/pytest.log`](../evidence/final/logs/pytest.log) |
| Byte-for-byte reproducibility of all evidence images from their seeds | **696/696 SHA-256 identical** (300 + 60 + 96 + 240) | [`evidence/final/logs/verify_evidence.log`](../evidence/final/logs/verify_evidence.log) |
| Judge path: fresh `git clone` → `docker build` → offline demo → pytest → Studio | **all pass**; build 38 s, demo 36 s | [`evidence/final/logs/docker_clean_clone.log`](../evidence/final/logs/docker_clean_clone.log) |
| Harbor 0.25 validation matrix (`harbor run -a nop` / `-a oracle`) on 12 randomly sampled tasks, all three sets | **24/24**: nop 0.0, oracle 1.0 | [`evidence/final/harbor_validation/results.tsv`](../evidence/final/harbor_validation/results.tsv) and the 12 packages beside it |
| Studio across Chrome, Firefox and WebKit at 320/375/1440 px, with axe-core | 0 overflow, 0 console errors, 0 axe violations | `python scripts/ui_check.py`, method in [`ACCESSIBILITY.md`](ACCESSIBILITY.md) |

Re-run them yourself:
```bash
.venv/bin/python -m pytest -q
.venv/bin/python scripts/verify_evidence.py
docker build -t needlepoint . && docker run --rm --entrypoint scripts/demo.sh needlepoint 4242
```

## 2. Mutation testing

**Gate fault injection (do the gates catch broken tasks?).** `needlepoint faults` plants defects into otherwise valid tasks and records which gate rejects each one. Final configuration, 100 per class ([`report.md`](../evidence/final/report/report.md#verifying-the-verifiers)):

| Planted defect | Recall | Caught by intended gate |
|---|---|---|
| Needle occluded by a glare blob | 100% | G3 visibility |
| Illegible labels (tiny, low contrast) | 100% | G2 legibility |
| Reading too close to the alarm threshold | 100% | G5 margin |
| Wrong answer key | 100% | G4 image-only decoder |
| Answer leaked into the question text | 100% | G6 leak |
| Glyph missing from the font | 100% | G1 glyphs |

**Checker mutation tests (does the grader reject wrong answers?).** The real Harbor `tests/check.py` runs against correct, within-tolerance, one-tick-off, scale-slipped, sign-flipped, wrong-tag, hallucinated-reading and missing answers. **282/282 behave as expected.**

**Partial-credit checker (frontier set).** The same checker runs against 11 cases per MAP task: correct, missing, one wire wrong, two wires swapped, every wire shifted by one terminal, half the wires missing, empty object, JSON-as-string, lowercase labels, a list in the asked order, and pairs written as text. TRACE tasks at levels 7–9 get the original cases. **804/804 behave as expected** (660 MAP + 144 TRACE; [`evidence/frontier/checker_mutation.json`](../evidence/frontier/checker_mutation.json)). The first run of these tests found a real bug (fix 9 below).

**Cost of strictness.** 17% of clean candidates are rejected in the final configuration (n = 400). Most are camera-degraded hard panels the decoder declines to certify. They are discarded, never shipped, and the yield loss is reported rather than hidden.

## 3. Execution metrics

| Metric | Value | Source |
|---|---|---|
| Throughput (one CPU core, no API) | 7.5–37 certified tasks/s depending on profile | [`report.md`](../evidence/final/report/report.md#factory), `*/metrics.json` |
| Acceptance rate | instruments 82%, healthcare profile 94%, wiring 73–100% per level (levels 1–6); frontier wiring 27–55% (TRACE 7–9) and 19–100% (MAP 5–9) | `*/rejection_log.jsonl`, [`evidence/frontier/REPORT.md`](../evidence/frontier/REPORT.md) |
| Rejections by gate (final set) | G4 decoder 62, W2 tracer 10, G5 margin 7, G7 duplicate 1 | [`report_assets/funnel.png`](../evidence/final/report/report_assets/funnel.png) |
| Variation | 207 distinct structural signatures in 300 tasks; normalised entropy 0.971; 0 true duplicates | `instruments/ledger.json` |
| Answer balance | χ² p = 0.26–1.0 against uniform, per answer group | `*/ledger.json` |
| Evaluation cost | about $0.0093 (astra) and $0.0099 (Opus) per task; about $0.0002–0.0003 for the cheaper models; ≈ $18 total | [`report.md`](../evidence/final/report/report.md#baselines-consistency-and-cost) |
| Evaluation latency, tokens, cost per call | recorded per response | `*/eval/cache/<model>/<task>__image.json` |

## 4. Failure cases

**Model failures (findings).** Selected from tasks whose images are committed, so you can open them. Full error attribution is in the report.

| Task | Question type | Correct | Model answers | What went wrong |
|---|---|---|---|---|
| [`np-a621b6a37ecd`](../evidence/final/instruments/tasks/np-a621b6a37ecd) | ABSTAIN: gauge has no needle | cannot determine | gemini-3.1-flash-lite: **300** | Invented a reading for an instrument it cannot read (Flash-Lite does this on 65% of ABSTAIN tasks) |
| [`np-85542af92793`](../evidence/final/instruments/tasks/np-85542af92793) | ABSTAIN | cannot determine | gemini-3.1-flash-lite: **0** | Same failure mode |
| [`np-78c8d90498e9`](../evidence/final/instruments/tasks/np-78c8d90498e9) | COUNT_ALARM | 3 | haiku: 0 · flash-lite: 2 | Missed instruments in alarm |
| [`np-c3e4acfdecec`](../evidence/final/instruments/tasks/np-c3e4acfdecec) | THRESH | yes | luna: no · haiku: no | Wrong alarm decision on a safety question |
| [`np-f3043958d255`](../evidence/final/instruments/tasks/np-f3043958d255) | DIFF | 6.3 bar | luna: 2 · haiku: −4 | Misread one or both gauges |
| [`w-05c64c71c811`](../evidence/final/wiring/tasks/w-05c64c71c811) | TRACE, 12 wires, 14 stages, 8 crossings on the wire | R9 | astra: R12 · opus: R11 | Both frontier models lost the wire |
| [`w-1e3aa91bce84`](../evidence/final/wiring/tasks/w-1e3aa91bce84) | TRACE, 12 wires, 14 stages | R11 | astra: R9 · opus: R7 | Both frontier models lost the wire |
| [`w-b45e8ef097e5`](../evidence/final/wiring/tasks/w-b45e8ef097e5) | TRACE, 8 wires, 8 stages | R1 | astra: R1 ✓ · opus: R7 | Opus fails even at a mid level |
| [`wm-72adb38fd73c`](../evidence/frontier/map/tasks/wm-72adb38fd73c) | MAP, 18 wires, 8 asked | L1→R1, L10→R12, … | astra: 2 of 8 wires correct | The strongest model's worst diagram: it lost 6 of 8 wires (partial credit 0.25) |
| [`wm-1c6d316e2575`](../evidence/frontier/map/tasks/wm-1c6d316e2575) | MAP, 18 wires, 8 asked | L14→R13 | astra: L14→R16, the other 7 correct | Typical frontier miss: one wire of eight, scored 0.875 instead of 0 |
| [`wm-3a124b52da68`](../evidence/frontier/map/tasks/wm-3a124b52da68) | MAP, 18 wires, 8 asked | L6→R5 | astra: L6→R6 | Off by one terminal; 10 of astra's 12 MAP misses are a single wire |

**Factory failures we found and fixed** are listed in section 5. Every one is now blocked by a gate or a test.

## 5. Documented manual fixes

The guide says automated reliability comes before manual corrections. **No shipped task was hand-edited, relabelled or hand-picked.** Every fix below changed the generator or a gate, then the whole dataset was regenerated from seeds.

| # | Found by | Problem | Fix (generator or gate, never per-task) |
|---|---|---|---|
| 1 | First decoder run | Start/end tick swap made every clean task fail, so fault "recall" was meaningless | Decoder fixed; fault-injection recall now reported together with the clean false-rejection rate |
| 2 | Second run | Needle drawn over a tick confused tick detection (25.7% false rejection) | Spacing-uniformity check; needle masking |
| 3 | Manual visual audit (5 images) | "rpm×100" rendered "×" as an empty box (font lacked the glyph) | Bundled DejaVu fonts; new gate **G1 glyph coverage** |
| 4 | Manual visual audit | A twin sat one minor tick from the red line: numerically fine, visually harsh | Margin defined in visual angle; gate **G5**: ≥ 6° dial / 3% linear / 2 steps digital |
| 5 | Unvalidated wiring probe | Near-tangent crossings (1.9–5.7°) made tasks ambiguous and suggested a false "astra fails 50%" | Braid generator plus gates **W1 crossing angle ≥ 22°** and **W2 image-only tracer**. On certified tasks astra scored 16/16 |
| 6 | Code review of question templates | An example in the wiring question ("e.g. R3") could coincide with the answer | Question reworded so no example terminal appears in any question |
| 7 | **Blind human audit** (30 tasks, human 27/30) | A red liquid fill was read as an alarm zone. Claude Opus 5.5 made the same mistake | Red reserved for alarm meaning; new gate **G8 reserved red** |
| 8 | Decoder and OCR edge cases | Minus sign missed at 16 px; outlier label fits; panel background counted as ink on linear gauges; a fill crash at scale minimum; 7-segment decimal-point merge | Decoder fixes; all three decoders re-verified at 100% within tolerance on 200 samples each; decoder tests in `tests/test_factory.py` |

| 9 | **Checker mutation tests** (new partial-credit cases) | A list answer was matched to L1, L2, L3… although MAP asks for a subset such as L3, L5, L12; a correct list scored 0 | The scorer matches a list to the asked terminals in the order the question lists them; the same scorer source is inlined into the Harbor checker |

Each fix is described with before/after numbers in the run history of the evidence report and in the commit history.

## 6. Human audit

A blind 30-task hand-check, answered without the key ([`evidence/final/human_check_pilot/`](../evidence/final/human_check_pilot)). Human 27/30: two human slips and one genuine generator defect (fix 7 above). On the same 30 tasks: astra 30/30, Opus 27/30, Luna 20/30, Haiku 16/30.
