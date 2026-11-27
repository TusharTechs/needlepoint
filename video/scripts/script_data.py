"""Narration script, scene list and on-screen facts for the NEEDLEPOINT demo video.

Each scene has a list of sentences. A sentence is (tts_text, caption_text). The caption text
may contain "|" to split it into caption chunks (each chunk is shown on its own, max 2 lines).
TTS text uses spellings that the voice pronounces well (e.g. "Needlepoint", "Jason L").
"""

VOICE = "Tara (English (India))"
VOICE_RATE = 164          # words per minute for `say -r`

# seconds of silence before the first sentence of a scene, between sentences, and after the last
LEAD = {"cold": 2.6, "problem": 1.0, "how": 1.0, "factory": 1.2, "proof": 1.8, "lab": 1.0,
        "findings": 1.0, "ship": 1.2, "close": 1.8}
GAP = 0.5
TAIL = {"cold": 2.4, "problem": 1.6, "how": 2.6, "factory": 3.4, "proof": 3.6, "lab": 2.2,
        "findings": 2.2, "ship": 4.6, "close": 4.0}
# extra silence before a given sentence (scene, index) to let a visual beat land
PAUSE = {("cold", 1): 0.6, ("problem", 1): 0.6, ("problem", 2): 0.7, ("problem", 3): 1.2, ("problem", 4): 0.4,
         ("how", 1): 0.9, ("factory", 1): 0.6, ("factory", 2): 2.6, ("proof", 1): 1.6, ("proof", 2): 2.4,
         ("lab", 1): 0.4, ("lab", 2): 0.6, ("lab", 3): 2.2, ("lab", 4): 1.2, ("findings", 1): 0.8,
         ("findings", 2): 1.0, ("findings", 3): 1.2, ("findings", 4): 1.4, ("close", 1): 0.5, ("close", 2): 0.2}
XFADE = 0.5

SCENES = [
    ("cold", "01", "Intro", [
        ("Every AI benchmark makes a promise: that its answers are right.",
         "Every AI benchmark makes a promise: | that its answers are right."),
        ("Needlepoint keeps that promise, for every single task.",
         "NEEDLEPOINT keeps that promise, | for every single task."),
    ]),
    ("problem", "02", "The problem", [
        ("Multimodal models are now trusted to read the physical world: the gauges, displays and wiring an inspection robot sees.",
         "Multimodal models are now trusted to read the physical world: | the gauges, displays and wiring an inspection robot sees."),
        ("But synthetic benchmarks are usually generated, not checked.",
         "But synthetic benchmarks are usually generated, not checked."),
        ("In our first probe, a frontier model seemed to fail half of all wire traces.",
         "In our first probe, a frontier model seemed to fail | half of all wire traces."),
        ("Every one of those tasks was ambiguous.",
         "Every one of those tasks was ambiguous."),
        ("The benchmark was wrong, not the model.",
         "The benchmark was wrong, not the model."),
    ]),
    ("how", "03", "How it works", [
        ("So Needlepoint generates ground truth first, renders it deterministically, and asks questions as executable programs.",
         "So NEEDLEPOINT generates ground truth first, | renders it deterministically, | and asks questions as executable programs."),
        ("A task ships only if an independent, image-only decoder reads the same answer back from the pixels, and every gate passes.",
         "A task ships only if an independent, image-only decoder | reads the same answer back from the pixels, | and every gate passes."),
    ]),
    ("factory", "04", "Factory", [
        ("This is the Studio.", "This is the Studio."),
        ("Pick a family, a difficulty and a seed, and generate.",
         "Pick a family, a difficulty and a seed, and generate."),
        ("Certified in under a second, and every task reproducible, byte for byte, from its seed.",
         "Certified in under a second, | and every task reproducible, byte for byte, from its seed."),
    ]),
    ("proof", "05", "Proof", [
        ("Open any task and press P.", "Open any task and press P."),
        ("This is the proof: the needle, the ticks, and every scale label the decoder read on its own, agreeing with the ground truth within tolerance.",
         "This is the proof: | the needle, the ticks, and every scale label the decoder read on its own, | agreeing with the ground truth within tolerance."),
        ("Answer-flip twins move one needle across the red line, so the answer must change.",
         "Answer-flip twins move one needle across the red line, | so the answer must change."),
    ]),
    ("lab", "06", "Verifier Lab", [
        ("But who checks the checker?", "But who checks the checker?"),
        ("In the Verifier Lab, we plant defects on purpose.", "In the Verifier Lab, we plant defects on purpose."),
        ("A hidden needle is caught by the visibility gate.", "A hidden needle is caught by the visibility gate."),
        ("Across six defect classes, the gates caught one hundred percent.",
         "Across six defect classes, the gates caught 100%."),
        ("And a blind human audit found one more flaw, which we turned into a new gate.",
         "And a blind human audit found one more flaw, | which we turned into a new gate."),
    ]),
    ("findings", "07", "Findings", [
        ("We evaluated five models on four hundred and fifty-six certified tasks.",
         "We evaluated five models on 456 certified tasks."),
        ("Frontier models have nearly solved instrument reading.",
         "Frontier models have nearly solved instrument reading."),
        ("Wiring is different: Claude Opus falls from one hundred percent to thirty-eight as crossings grow.",
         "Wiring is different: | Claude Opus falls from 100% to 38% as crossings grow."),
        ("Cheaper models invent readings for gauges whose needle is missing.",
         "Cheaper models invent readings for gauges whose needle is missing."),
        ("And for every job, the map shows which model is worth paying for.",
         "And for every job, | the map shows which model is worth paying for."),
    ]),
    ("ship", "08", "Ship it", [
        ("And it ships today: a rest A P I, the Studio, Harbor and Jason L exports, Docker, and versioned recipes that rebuild our entire dataset, byte for byte.",
         "And it ships today: | a REST API, the Studio, Harbor and JSONL exports, Docker, | and versioned recipes that rebuild our entire dataset, byte for byte."),
    ]),
    ("close", "09", "NEEDLEPOINT", [
        ("Needlepoint.", "NEEDLEPOINT."),
        ("Certified visual tasks.", "Certified visual tasks."),
        ("Every answer, proven from the pixels.", "Every answer, proven from the pixels."),
    ]),
]
