# YouTube package: NEEDLEPOINT demo

**Published:** https://youtu.be/3xCQ09cFSQw (title 1, thumbnail A)

## Title (pick one)
1. **NEEDLEPOINT: Certified Visual Tasks for AI | Every Answer Proven from the Pixels** ← recommended for the submission
2. Can AI Read a Gauge or Trace a Wire? A Self-Verifying Benchmark Factory | NEEDLEPOINT
3. We Mutation-Test Our Own AI Benchmark | NEEDLEPOINT · Innodata AI Hackathon 2026

## Thumbnail
- `video/thumb/thumbnail-a.png`, **"Every answer proven"** (recommended: sells the concept; matches title 1)
- `video/thumb/thumbnail-b.png`, **"100% → 38%"** (sells the finding; pairs with title 2)

Both are 1280×720 PNG, under 2 MB, and readable at mobile size.

## Description

```
Every AI benchmark makes a promise: that its answers are right. NEEDLEPOINT keeps that promise for every single task.

NEEDLEPOINT is a factory for certified visual evaluation tasks in industrial control-cabinet inspection: analog dials, linear gauges, 7-segment displays, alarm bands and wiring diagrams. Ground truth comes first, rendering is deterministic, and every question is an executable program. A task ships only if an independent, image-only decoder reads the same answer back from the pixels and every validation gate passes.

▶ What we found (456 certified tasks, 5 models)
• Frontier models have nearly solved instrument reading: GPT-6.2-astra 99.7%, Claude Opus 5.5 98.3%.
• Wiring separates models: Claude Opus 5.5 falls from 100% to 38% as crossings grow; GPT-6.2-astra holds at 95.8%.
• Cheaper models invent readings for gauges whose needle is missing (Gemini 3.1 Flash-Lite: 65% of the time).
• Validity matters: an unvalidated probe said a frontier model fails 50% of wire traces, but every one of those tasks was ambiguous. On certified tasks it scored 16/16.

▶ Why you can trust the benchmark
• Planted defects in 6 classes: 100% caught, each by its intended gate.
• Answer-checker mutation tests: 282/282.
• A blind human audit found 1 generator defect, now a permanent gate (G8: red is reserved for alarms).
• Byte-identical reproducibility from seeds: 696/696 images.
• Harbor 0.25 task export: official validation matrix 24/24.

▶ Chapters
0:00 Every answer, proven
0:11 The problem: generated ≠ checked
0:39 How it works
0:59 The Studio: certified batch, live
1:19 The proof, drawn from the pixels
1:43 Verifier Lab: who checks the checker?
2:07 Findings: what models get right, and how they fail
2:39 Ship it: API, Harbor, Docker, recipes
2:54 NEEDLEPOINT

▶ Run it
needlepoint serve   → Studio + REST API (docs at /docs), fully offline
needlepoint recipe recipes/final-2026-11.json   → rebuilds the full dataset byte for byte
Code and evidence: https://github.com/TusharTechs/needlepoint

Built for the Innodata AI Hackathon 2026 (Track 2: Visual Task Factory).

Models evaluated: GPT-6.2-astra, GPT-6 Luna, Claude Opus 5.5, Claude Haiku 5.5, Gemini 3.1 Flash-Lite. All tasks are synthetic; all instrument tags and devices are fictional. Narration uses a synthetic voice; the music was generated in code.

#AIEvaluation #MultimodalAI #Benchmark
```

## Tags (comma-separated, under 500 characters)
```
NEEDLEPOINT, Innodata AI Hackathon, Innodata, Hack2skill, visual task factory, AI evaluation, AI benchmark, multimodal AI, vision language models, VLM benchmark, synthetic data, synthetic benchmark, benchmark validity, model evaluation, gauge reading, instrument reading, wiring diagram, industrial inspection, physical AI, robotics inspection, Harbor, GPT, Claude, Gemini, AI safety, data quality, MLOps
```

## Upload settings
- Visibility: **Unlisted** (link works for judges; not public in search). Switch to Public later if you want reach.
- Upload `video/out/needlepoint-demo-captions.srt` under Subtitles as **English (India)**: accurate captions instead of auto-generated ones.
- Category: Science & Technology. Language: English (India).
- Not made for kids. No paid promotion. Comments on.
- Under the disclosure for altered or synthetic content: the narration is a synthetic voice. Follow YouTube's current prompt; the content is a real product demo, not realistic synthetic people or events.
- The repository link above is live (public).
