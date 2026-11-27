# NEEDLEPOINT final evidence report (frozen set, commit f90dee2)
Runs: runs/final/instruments, runs/final/healthcare, runs/final/wiring, runs/final/ablation · tasks: 456 · models: gpt-6.2-astra, claude-opus-5-5, gpt-6-luna, claude-haiku-5-5, gemini-3.1-flash-lite
## Factory
- `runs/final/instruments`: 300 accepted of 310 candidates (acceptance 82%), 7.54 tasks/s, 67 balance skips, ops {'COMPARE': 35, 'READ': 43, 'THRESH': 114, 'DIFF': 30, 'BIND': 25, 'COUNT_ALARM': 22, 'ABSTAIN': 26, 'SCALE': 5}
- `runs/final/healthcare`: 60 accepted of 55 candidates (acceptance 94%), 12.12 tasks/s, 3 balance skips, ops {'THRESH': 18, 'DIFF': 10, 'COUNT_ALARM': 4, 'BIND': 3, 'READ': 14, 'ABSTAIN': 5, 'COMPARE': 6}
- `runs/final/wiring`: wiring levels L1: 16 acc / 0 rej, L2: 16 acc / 3 rej, L3: 16 acc / 6 rej, L4: 16 acc / 0 rej, L5: 16 acc / 0 rej, L6: 16 acc / 1 rej

![Rejections by gate](report_assets/funnel.png)

| gate | rejections |
|---|---|
| G4_decoder | 62 |
| W2_image_tracer | 10 |
| G5_margin | 7 |
| G7_duplicate | 1 |

## Verifying the verifiers
| planted defect | n | recall (any gate) | recall (intended gate) | intended gate |
|---|---|---|---|---|
| occluded | 100 | 100% | 100% | G3_visibility |
| illegible | 100 | 100% | 100% | G2_legibility |
| near_threshold | 100 | 100% | 100% | G5_margin |
| wrong_key | 100 | 100% | 100% | G4_decoder |
| leak | 100 | 100% | 100% | G6_leak |
| missing_glyph | 100 | 100% | 100% | G1_glyphs |

Clean candidates wrongly rejected: 17.0% (n = 400). Checker mutation tests: 282 checks, all correct: True.

## Meaningful variation (ledger)
- `runs/final/instruments`: 300 tasks · 207 distinct structural signatures (effective 177.6, normalized entropy 0.971) · true duplicates 0 · designed twin pairs 55 · reasoning steps {'1': 94, '2': 119, '3': 58, '4': 7, '5': 22}
  - answer balance χ² p-values (uniform): {'DIFF/sign': 0.715, 'THRESH': 1.0, 'READ/scale_quartile': 0.9681, 'COMPARE/k2': 0.2568, 'COUNT_ALARM/n4': 0.9479, 'BIND/scale_quartile': 0.9319}
  - surface variation (tracked, *not* counted as meaningful): {'background': 5, 'seg': 4, 'face': 4, 'ink': 3, 'needle': 3, 'bezel': 4, 'plate': 4, 'fill': 4}
- `runs/final/healthcare`: 60 tasks · 46 distinct structural signatures (effective 43.4, normalized entropy 0.985) · true duplicates 0 · designed twin pairs 9 · reasoning steps {'1': 22, '2': 18, '3': 14, '4': 2, '5': 4}
  - answer balance χ² p-values (uniform): {'THRESH': 1.0, 'DIFF/sign': 0.5271, 'READ/scale_quartile': 0.9627}
  - surface variation (tracked, *not* counted as meaningful): {'background': 5, 'face': 4, 'ink': 3, 'needle': 3, 'bezel': 4, 'seg': 4, 'plate': 4, 'fill': 4}
- `runs/final/wiring`: 96 tasks · 76 distinct structural signatures (effective 66.8, normalized entropy 0.97) · true duplicates 0 · designed twin pairs 0 · reasoning steps {'1': 96}
  - answer balance χ² p-values (uniform): {'TRACE/n8': 0.6598, 'TRACE/n12': 0.9114, 'TRACE/n14': 0.9734, 'TRACE/n4': 0.9189, 'TRACE/n6': 0.2606, 'TRACE/n10': 0.8822}
  - surface variation (tracked, *not* counted as meaningful): {}

## Model results
![Accuracy by question type](report_assets/by_op.png)

| question type | gpt-6.2-astra | claude-opus-5-5 | gpt-6-luna | claude-haiku-5-5 | gemini-3.1-flash-lite |
|---|---|---|---|---|---|
| instruments:ABSTAIN | 100% (89%–100%) n=31 | 100% (89%–100%) n=31 | 87% (71%–95%) n=31 | 65% (47%–79%) n=31 | 35% (21%–53%) n=31 |
| instruments:BIND | 100% (88%–100%) n=28 | 100% (88%–100%) n=28 | 82% (64%–92%) n=28 | 71% (53%–85%) n=28 | 86% (69%–94%) n=28 |
| instruments:COMPARE | 100% (91%–100%) n=41 | 98% (87%–100%) n=41 | 93% (81%–97%) n=41 | 95% (84%–99%) n=41 | 95% (84%–99%) n=41 |
| instruments:COUNT_ALARM | 100% (87%–100%) n=26 | 92% (76%–98%) n=26 | 65% (46%–81%) n=26 | 69% (50%–84%) n=26 | 35% (19%–54%) n=26 |
| instruments:DIFF | 98% (87%–100%) n=40 | 98% (87%–100%) n=40 | 62% (47%–76%) n=40 | 45% (31%–60%) n=40 | 62% (47%–76%) n=40 |
| instruments:READ | 98% (91%–100%) n=57 | 100% (94%–100%) n=57 | 81% (69%–89%) n=57 | 63% (50%–74%) n=57 | 70% (57%–80%) n=57 |
| instruments:SCALE | 100% (57%–100%) n=5 | 60% (23%–88%) n=5 | 60% (23%–88%) n=5 | 60% (23%–88%) n=5 | 40% (12%–77%) n=5 |
| instruments:THRESH | 100% (97%–100%) n=132 | 100% (97%–100%) n=132 | 92% (86%–95%) n=132 | 83% (76%–89%) n=132 | 75% (67%–82%) n=132 |
| wiring:TRACE | 96% (90%–98%) n=96 | 80% (71%–87%) n=96 | 42% (32%–52%) n=96 | 41% (31%–51%) n=96 | 20% (13%–29%) n=96 |

### instruments: accuracy by difficulty

![instruments by level](report_assets/level_instruments.png)

| level | gpt-6.2-astra | claude-opus-5-5 | gpt-6-luna | claude-haiku-5-5 | gemini-3.1-flash-lite |
|---|---|---|---|---|---|
| d1 | 80/81 | 80/81 | 68/81 | 60/81 | 57/81 |
| d2 | 91/91 | 91/91 | 75/91 | 65/91 | 71/91 |
| d3 | 92/93 | 90/93 | 75/93 | 67/93 | 61/93 |
| d4 | 51/51 | 51/51 | 43/51 | 40/51 | 37/51 |
| d5 | 44/44 | 42/44 | 39/44 | 32/44 | 23/44 |

### wiring: accuracy by difficulty

![wiring by level](report_assets/level_wiring.png)

| level | gpt-6.2-astra | claude-opus-5-5 | gpt-6-luna | claude-haiku-5-5 | gemini-3.1-flash-lite |
|---|---|---|---|---|---|
| d1 | 16/16 | 16/16 | 13/16 | 14/16 | 7/16 |
| d2 | 16/16 | 16/16 | 14/16 | 11/16 | 4/16 |
| d3 | 16/16 | 14/16 | 4/16 | 6/16 | 5/16 |
| d4 | 16/16 | 14/16 | 6/16 | 4/16 | 2/16 |
| d5 | 14/16 | 11/16 | 1/16 | 2/16 | 0/16 |
| d6 | 14/16 | 6/16 | 2/16 | 2/16 | 1/16 |

### Baselines, consistency and cost
| model | answers | twin pairs both correct | text-only (blind) accuracy | cost (USD) | USD / task |
|---|---|---|---|---|---|
| gpt-6.2-astra | 456 | 100% (94%–100%) | 7% (5%–10%) | 4.247 | 0.0093 |
| claude-opus-5-5 | 456 | 100% (94%–100%) | 25% (21%–29%) | 4.498 | 0.0099 |
| gpt-6-luna | 456 | 83% (72%–90%) | — | 0.115 | 0.0003 |
| claude-haiku-5-5 | 456 | 66% (53%–76%) | — | 0.093 | 0.0002 |
| gemini-3.1-flash-lite | 456 | 53% (41%–65%) | — | 0.078 | 0.0002 |

### Why models fail (automatic error attribution, instruments)
- **gpt-6.2-astra**: `DIFF:arithmetic_or_read_error` ×1, `READ:other_large` ×1
- **claude-opus-5-5**: `COUNT_ALARM:count_off_by_one` ×2, `SCALE:other_large` ×2, `DIFF:arithmetic_or_read_error` ×1, `COMPARE:picked_other_instrument` ×1
- **gpt-6-luna**: `DIFF:arithmetic_or_read_error` ×14, `THRESH:wrong_decision` ×11, `COUNT_ALARM:count_off_by_one` ×9, `READ:other_large` ×6, `ABSTAIN:hallucinated_reading` ×4, `READ:snapped_to_major_tick` ×4
- **claude-haiku-5-5**: `THRESH:wrong_decision` ×22, `DIFF:arithmetic_or_read_error` ×21, `ABSTAIN:hallucinated_reading` ×11, `READ:other_large` ×7, `READ:off_by_one_minor_tick` ×6, `COUNT_ALARM:count_off_by_more` ×6
- **gemini-3.1-flash-lite**: `THRESH:wrong_decision` ×33, `ABSTAIN:hallucinated_reading` ×16, `DIFF:arithmetic_or_read_error` ×15, `COUNT_ALARM:count_off_by_one` ×10, `COUNT_ALARM:count_off_by_more` ×7, `READ:off_by_one_minor_tick` ×4

## Blind human audit (pilot set)

Human: 27/30 (90%) on 30 random pilot tasks. Misses: 2 human slips and 1 generator defect (a red liquid fill read as an alarm zone), since fixed by gate G8.

## Surface vs structure ablation

Same reading and answer; only colours (surface) or only geometry (structure) changed.

| model | triples | acc base | acc surface | acc structure | flip rate surface | flip rate structure |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 80 | 82% (73%–89%) | 79% (69%–86%) | 78% (67%–85%) | 26% (18%–37%) | 30% (21%–41%) |
| gpt-6-luna | 80 | 96% (90%–99%) | 94% (86%–97%) | 91% (83%–96%) | 10% (5%–19%) | 12% (7%–22%) |

## Limitations
- Synthetic, schematic renders; findings describe these task families, not photographs.
- Decoders read only pixels + layout box but share the developer's semantics; the human audit is the independent check.
- Small cells: read differences together with their confidence intervals.
