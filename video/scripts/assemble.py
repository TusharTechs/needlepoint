"""Mix audio (ducked music under narration, loudness-normalised) and assemble the final film.

Output: out/needlepoint-demo.mp4, out/needlepoint-demo-captions.srt, out/needlepoint-demo-poster.png
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "build"
OUT = ROOT / "out"
TL = json.loads((B / "timeline.json").read_text())
XF = TL["xfade"]


def ff(*args, capture=False):
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-nostats", *args], check=True, capture_output=True, text=True)
    return r.stderr


def lufs(path):
    err = ff("-i", str(path), "-af", "ebur128", "-f", "null", "-")
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


def mix():
    v, m = B / "audio" / "voice.wav", B / "audio" / "music.wav"
    lv, lm = lufs(v), lufs(m)
    gain = (lv - 8.0) - lm           # music bed about 8 LU under the voice (before ducking)
    ff("-i", str(v), "-i", str(m), "-filter_complex",
       f"[1:a]volume={gain:.2f}dB,aformat=channel_layouts=stereo[m];"
       "[0:a]aformat=channel_layouts=stereo,asplit=2[v1][v2];"
       "[m][v2]sidechaincompress=threshold=0.025:ratio=5:attack=40:release=650:knee=3[md];"
       "[v1][md]amix=inputs=2:normalize=0:duration=longest[mix]",
       "-map", "[mix]", "-c:a", "pcm_s24le", "-ar", "48000", str(B / "audio" / "mix.wav"))
    # two-pass loudnorm to -16 LUFS integrated, true peak -1.5 dBTP
    err = ff("-i", str(B / "audio" / "mix.wav"), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-")
    js = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    ff("-i", str(B / "audio" / "mix.wav"), "-af",
       f"loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:measured_LRA={js['input_lra']}:"
       f"measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true,aresample=48000",
       "-c:a", "pcm_s24le", str(B / "audio" / "final.wav"))
    print(f"voice {lv:.1f} LUFS, music {lm:.1f} LUFS, music gain {gain:.1f} dB")


def video():
    scenes = TL["scenes"]
    args = []
    for s in scenes:
        args += ["-i", str(B / "scenes" / f"{s['id']}.mp4")]
    args += ["-i", str(B / "audio" / "final.wav")]
    chain, prev = [], "[0:v]"
    for i in range(1, len(scenes)):
        off = scenes[i]["global_start"]
        lab = f"[x{i}]"
        chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}{lab}")
        prev = lab
    chain.append(f"{prev}format=yuv420p,fps=30[vout]")
    OUT.mkdir(exist_ok=True)
    out = OUT / "needlepoint-demo.mp4"
    ff(*args, "-filter_complex", ";".join(chain), "-map", "[vout]", "-map", f"{len(scenes)}:a",
       "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-r", "30",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{TL['total']:.3f}", str(out))
    print("wrote", out)


def srt():
    def ts(x):
        ms = int(round(x * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines, n = [], 0
    for s in TL["scenes"]:
        for c in s["captions"]:
            n += 1
            lines += [str(n), f"{ts(s['global_start'] + c['start'])} --> {ts(s['global_start'] + c['end'])}", c["text"], ""]
    (OUT / "needlepoint-demo-captions.srt").write_text("\n".join(lines))


def poster():
    close = next(s for s in TL["scenes"] if s["id"] == "close")
    t = close["global_start"] + 10.2
    ff("-ss", f"{t:.2f}", "-i", str(OUT / "needlepoint-demo.mp4"), "-frames:v", "1", "-vf", "scale=1280:720:flags=lanczos",
       str(OUT / "needlepoint-demo-poster.png"))


if __name__ == "__main__":
    mix()
    video()
    srt()
    poster()
