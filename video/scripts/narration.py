"""Synthesise narration per sentence with macOS `say`, convert to 48 kHz, and build the timeline.

Output:
  build/audio/<scene>_<k>.wav   one clip per sentence (48 kHz mono, trimmed)
  build/timeline.json           scene durations, sentence offsets and caption chunks (scene-relative)
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from script_data import GAP, LEAD, PAUSE, SCENES, TAIL, VOICE, VOICE_RATE, XFADE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AUD = ROOT / "build" / "audio"


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).stdout
    return float(out.strip())


def silences(path):
    """Internal pauses as (start, end) pairs."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-38dB:d=0.07", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    return list(zip(starts, ends))


def synth(text, out_wav):
    aiff = out_wav.with_suffix(".aiff")
    run(["say", "-v", VOICE, "-r", str(VOICE_RATE), "-o", str(aiff), text])
    # trim leading/trailing silence, resample to 48 kHz mono, gentle high-pass
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(aiff), "-af",
         "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.02,"
         "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.06,areverse,"
         "highpass=f=70,aresample=48000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)])
    aiff.unlink()


def chunk_times(caption, dur, pauses):
    chunks = [c.strip() for c in caption.split("|")]
    if len(chunks) == 1:
        return [(0.0, dur, chunks[0])]
    total = sum(len(c) for c in chunks)
    bounds, acc = [], 0
    for c in chunks[:-1]:
        acc += len(c)
        est = dur * acc / total
        best = None
        for a, b in pauses:
            mid = (a + b) / 2
            if 0.2 < mid < dur - 0.2 and abs(mid - est) < 0.7 and (best is None or abs(mid - est) < abs(best - est)):
                best = mid
        bounds.append(best if best is not None else est)
    edges = [0.0] + bounds + [dur]
    return [(edges[i], edges[i + 1], chunks[i]) for i in range(len(chunks))]


def main(force=False):
    AUD.mkdir(parents=True, exist_ok=True)
    timeline = {"voice": VOICE, "rate": VOICE_RATE, "xfade": XFADE, "scenes": []}
    start = 0.0
    for idx, (sid, num, label, sentences) in enumerate(SCENES):
        t = LEAD[sid]
        sents, caps = [], []
        for k, (tts, cap) in enumerate(sentences):
            t += PAUSE.get((sid, k), 0.0)
            wav = AUD / f"{sid}_{k}.wav"
            meta = wav.with_suffix(".txt")
            if force or not wav.exists() or not meta.exists() or meta.read_text() != f"{VOICE}|{VOICE_RATE}|{tts}":
                synth(tts, wav)
                meta.write_text(f"{VOICE}|{VOICE_RATE}|{tts}")
            d = duration(wav)
            sents.append({"file": str(wav.relative_to(ROOT)), "start": round(t, 3), "dur": round(d, 3), "tts": tts})
            for a, b, text in chunk_times(cap, d, silences(wav)):
                caps.append({"start": round(t + a - 0.08, 3), "end": round(t + b + 0.12, 3), "text": text})
            t += d + GAP
        t = t - GAP + TAIL[sid]
        timeline["scenes"].append({"id": sid, "num": num, "label": label, "dur": round(t, 3), "global_start": round(start, 3),
                                   "sentences": sents, "captions": caps})
        start += t - XFADE
    timeline["total"] = round(start + XFADE, 3)
    # make captions contiguous within a scene when the gap is short (avoids flicker)
    for sc in timeline["scenes"]:
        c = sc["captions"]
        for i in range(len(c) - 1):
            if c[i + 1]["start"] - c[i]["end"] < 0.45:
                c[i]["end"] = c[i + 1]["start"]
    (ROOT / "build" / "timeline.json").write_text(json.dumps(timeline, indent=1))
    for sc in timeline["scenes"]:
        speech = sum(s["dur"] for s in sc["sentences"])
        print(f'{sc["num"]} {sc["id"]:9s} dur {sc["dur"]:6.2f}  speech {speech:6.2f}  start {sc["global_start"]:7.2f}')
    print("total", timeline["total"])


if __name__ == "__main__":
    main(force="--force" in sys.argv)
