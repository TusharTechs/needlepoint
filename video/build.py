"""Rebuild the NEEDLEPOINT demo video end to end.

    cd needlepoint/video && ../.venv/bin/python build.py            # everything
    ../.venv/bin/python build.py --from render                       # skip narration/recording/assets

Steps: narration (macOS `say`) -> start Studio -> live recordings (CDP screencast) -> assets ->
frame-by-frame scene renders (Playwright + Chrome) -> music + mix -> xfade assembly -> checks.
Needs: macOS `say` with the voice in scripts/script_data.py, ffmpeg, Chrome, the project venv.
"""
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NP = ROOT.parent
PY = str(NP / ".venv" / "bin" / "python")
PORT = 8811
STEPS = ["narration", "record", "assets", "render", "music", "assemble", "check"]


def run(*a):
    print("$", " ".join(a), flush=True)
    subprocess.run(a, check=True, cwd=ROOT)


def studio():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/meta", timeout=2)
        return None
    except Exception:
        pass
    p = subprocess.Popen([str(NP / ".venv" / "bin" / "needlepoint"), "serve", "--port", str(PORT)], cwd=NP,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/meta", timeout=2)
            return p
        except Exception:
            time.sleep(0.2)
    raise SystemExit("Studio did not start")


def main():
    start = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else STEPS[0]
    todo = STEPS[STEPS.index(start):]
    srv = studio() if {"record", "assets"} & set(todo) else None
    try:
        if "narration" in todo: run(PY, "scripts/narration.py")
        if "record" in todo: run(PY, "scripts/record_live.py")
        if "assets" in todo: run(PY, "scripts/assets.py")
        if "render" in todo: run(PY, "scripts/render.py", "--all", "-j", "5")
        if "music" in todo: run(PY, "scripts/music.py")
        if "assemble" in todo: run(PY, "scripts/assemble.py")
        if "check" in todo: run(PY, "scripts/check.py")
    finally:
        if srv:
            srv.terminate()


if __name__ == "__main__":
    main()
