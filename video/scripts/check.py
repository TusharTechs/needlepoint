"""Quality checks on the final film: ffprobe, loudness (EBU R128 + true peak), frames every 5 s."""
import json
import math
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
F = OUT / "needlepoint-demo.mp4"
CHK = OUT / "check"


def main():
    CHK.mkdir(parents=True, exist_ok=True)
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(F)],
                                   capture_output=True, text=True, check=True).stdout)
    for s in pr["streams"]:
        if s["codec_type"] == "video":
            print(f"video: {s['codec_name']} {s.get('profile')} {s['width']}x{s['height']} {s['r_frame_rate']} {s['pix_fmt']}")
        else:
            print(f"audio: {s['codec_name']} {s['sample_rate']} Hz {s['channels']} ch {int(s.get('bit_rate', 0)) // 1000} kb/s")
    dur = float(pr["format"]["duration"])
    print(f"duration {dur:.2f} s, size {int(pr['format']['size']) / 1e6:.1f} MB")
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(F), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    summ = err[err.rindex("Summary:"):]
    I = re.search(r"I:\s+(-?[\d.]+) LUFS", summ).group(1)
    LRA = re.search(r"LRA:\s+([\d.]+) LU", summ).group(1)
    TP = re.search(r"Peak:\s+(-?[\d.]+) dBFS", summ).group(1)
    print(f"loudness: integrated {I} LUFS, LRA {LRA} LU, true peak {TP} dBFS")
    for k in range(int(math.floor(dur / 5)) + 1):
        t = min(k * 5, dur - 0.1)
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(F), "-frames:v", "1",
                        str(CHK / f"t{int(t):03d}.png")], check=True)
    print("frames:", len(list(CHK.glob("t*.png"))), "in", CHK)


if __name__ == "__main__":
    main()
