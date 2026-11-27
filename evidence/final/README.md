# Final evidence (frozen at commit f90dee2, evaluated 26–27 Nov 2026)

| Folder | Contents |
|---|---|
| `report/` | **Start here:** `report.html` (self-contained) / `report.md`: factory funnel, gate fault injection, variation ledger, accuracy by question type and difficulty with 95% CIs, blind baselines, twin consistency, cost, error attribution, human audit, ablation |
| `instruments/`, `healthcare/`, `wiring/` | every task's `task.json` (what the model sees), `answer.json` (key + tolerance), `certificate.json` (seed, spec, image SHA-256, gate verdicts, decoder reading, trace, variation signature); 20 sample `image.png` per set; `eval/cache/<model>/` = every model response (image and text-only blind) with tokens, cost and latency |
| `ablation/` | 80 surface/structure triples, responses for claude-haiku-5-5 and gpt-6-luna, `ablation_report.json` |
| `harbor_validation/` | the 12 randomly sampled Harbor 0.25 packages and `results.tsv` (nop 0.0 / oracle 1.0 on 24/24 checks) |
| `human_check_pilot/` | blind 30-task human hand-check on the pilot set (answers + score) |
| `logs/` | test logs: `pytest.log`, `verify_evidence.log` (696/696 identical), `docker_clean_clone.log` (fresh clone → Docker build → demo → tests → Studio) |

**Images not committed are reproducible byte-for-byte.** Run `python scripts/verify_evidence.py` to regenerate all four datasets from their seeds (20261206–09) and compare every image hash with these certificates. Last run: 300/300, 60/60, 96/96, 240/240 identical.

CLI equivalent for the main set:
`needlepoint generate --out runs/final/instruments --n 300 --seed 20261206 --difficulties 1,2,3,4,5`

Gemini 3.1 Flash-Lite answered all 456 main tasks. Its last calls ran on 27 Nov after the free-tier daily quota reset; the run is otherwise identical. Gemini Pro was not evaluated (needs billing).
