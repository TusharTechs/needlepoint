# Frontier wiring evidence

Harder certified tasks added for the finale: TRACE at levels 7-9 (16-20 wires) and MAP at levels 5-9, where one task asks for several wires and scores partial credit (share of asked wires traced correctly). Every asked wire is proven by the image-only tracer (gate W2).

## Generation (gate acceptance)

| Task | Level | Wires | Accepted | Rejected | Acceptance |
|---|---|---|---|---|---|
| TRACE | 7 | 16 | 12 | 10 | 55% |
| TRACE | 8 | 18 | 12 | 23 | 34% |
| TRACE | 9 | 20 | 12 | 33 | 27% |
| MAP | 5 | 12 | 12 | 0 | 100% |
| MAP | 6 | 14 | 12 | 0 | 100% |
| MAP | 7 | 16 | 12 | 3 | 80% |
| MAP | 8 | 18 | 12 | 51 | 19% |
| MAP | 9 | 20 | 12 | 42 | 22% |

## TRACE: one wire, all-or-nothing

| Model | Level | n | All parts correct | 95% CI | Partial credit |
|---|---|---|---|---|---|
| GPT-6 Luna | 7 | 12 | 1/12 (8%) | 2%–35% | 8% |
| GPT-6 Luna | 8 | 12 | 4/12 (33%) | 14%–61% | 33% |
| GPT-6 Luna | 9 | 12 | 2/12 (17%) | 5%–45% | 17% |
| GPT-6 Luna | all | 36 | 7/36 (19%) | 10%–35% | 19% |
| GPT-6.2-astra | 7 | 12 | 11/12 (92%) | 65%–98% | 92% |
| GPT-6.2-astra | 8 | 12 | 12/12 (100%) | 76%–100% | 100% |
| GPT-6.2-astra | 9 | 12 | 11/12 (92%) | 65%–98% | 92% |
| GPT-6.2-astra | all | 36 | 34/36 (94%) | 82%–98% | 94% |

## MAP: several wires, partial credit

| Model | Level | n | All parts correct | 95% CI | Partial credit | Abstained |
|---|---|---|---|---|---|---|
| GPT-6 Luna | 5 | 12 | 0/12 (0%) | 0%–24% | 10% | 6 |
| GPT-6 Luna | 6 | 12 | 0/12 (0%) | 0%–24% | 2% | 10 |
| GPT-6 Luna | 7 | 12 | 0/12 (0%) | 0%–24% | 6% | 9 |
| GPT-6 Luna | 8 | 12 | 0/12 (0%) | 0%–24% | 2% | 11 |
| GPT-6 Luna | 9 | 12 | 0/12 (0%) | 0%–24% | 3% | 11 |
| GPT-6 Luna | all | 60 | 0/60 (0%) | 0%–6% | 5% | 47 |
| GPT-6.2-astra | 5 | 12 | 10/12 (83%) | 55%–95% | 97% | 0 |
| GPT-6.2-astra | 6 | 12 | 10/12 (83%) | 55%–95% | 96% | 0 |
| GPT-6.2-astra | 7 | 12 | 11/12 (92%) | 65%–98% | 99% | 0 |
| GPT-6.2-astra | 8 | 12 | 6/12 (50%) | 25%–75% | 88% | 0 |
| GPT-6.2-astra | 9 | 12 | 11/12 (92%) | 65%–98% | 99% | 0 |
| GPT-6.2-astra | all | 60 | 48/60 (80%) | 68%–88% | 96% | 0 |
