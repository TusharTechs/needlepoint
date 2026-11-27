"""Synthesise the ambient music bed (numpy only, no samples) and lay out the narration track.

Output: build/audio/music.wav (48 kHz stereo), build/audio/voice.wav (48 kHz mono, placed on the global timeline)
Music: soft additive pad chords with a slow brightness ("filter") sweep, a sub, a gentle pulse in the
findings section, a lift into the close, and a simple FFT reverb.
"""
import json
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AUD = ROOT / "build" / "audio"
TL = json.loads((ROOT / "build" / "timeline.json").read_text())
SR = 48000
TOTAL = TL["total"]
N = int(np.ceil(TOTAL * SR))
SC = {s["id"]: s for s in TL["scenes"]}


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    pcm = (x * 32767).astype("<i2")
    ch = 1 if x.ndim == 1 else x.shape[1]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getsampwidth() == 2
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
        if w.getnchannels() == 2:
            x = x.reshape(-1, 2).mean(axis=1)
    return x


def smooth(t, a, b):
    k = np.clip((t - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def voice():
    out = np.zeros(N)
    for sc in TL["scenes"]:
        for s in sc["sentences"]:
            x = read_wav(ROOT / s["file"])
            i = int(round((sc["global_start"] + s["start"]) * SR))
            out[i:i + len(x)] += x[: max(0, N - i)]
    write_wav(AUD / "voice.wav", out)


def music():
    t = np.arange(N) / SR
    L = np.zeros(N); R = np.zeros(N)
    # progression (MIDI): Dmaj9, Bm9, Gmaj9, A6/9 -- 8 s per chord
    chords = [[50, 57, 62, 66, 69, 76], [47, 54, 62, 66, 69, 73], [43, 50, 59, 62, 66, 69], [45, 52, 61, 64, 66, 71]]
    seg = 8.0
    findings0 = SC["findings"]["global_start"]; findings1 = findings0 + SC["findings"]["dur"]
    close0 = SC["close"]["global_start"]
    # brightness: slow sweep + lifts at the logo reveal, findings and close
    bright = 2.2 + 1.0 * np.sin(2 * np.pi * t / 23.0) ** 2 + 1.6 * smooth(t, close0 - 2, close0 + 4) + 0.8 * smooth(t, findings0, findings0 + 3) * (1 - smooth(t, findings1 - 1, findings1 + 2))
    n_seg = int(np.ceil(TOTAL / seg)) + 1
    for c in range(n_seg):
        notes = chords[c % 4]
        if c * seg > close0 - 1:          # resolve on D for the close
            notes = chords[0]
        a = max(0, int((c * seg - 1.5) * SR)); b = min(N, int(((c + 1) * seg + 2.5) * SR))
        if a >= N:
            break
        tt = t[a:b]
        env = smooth(tt, c * seg - 1.5, c * seg + 1.2) * (1 - smooth(tt, (c + 1) * seg - 0.3, (c + 1) * seg + 2.5))
        br = bright[a:b]
        for j, n in enumerate(notes):
            f0 = midi(n)
            for d, pan in ((-0.07, 0.25), (0.0, 0.5), (0.07, 0.75)):
                f = f0 * 2 ** (d / 12)
                ph = 2 * np.pi * f * tt + (j * 1.7 + d * 13)
                sig = np.zeros_like(tt)
                for k in range(1, 8):
                    amp = np.exp(-k / br) / k
                    sig += amp * np.sin(k * ph + 0.3 * k)
                sig *= env * (0.9 if n > 55 else 1.0) / len(notes)
                L[a:b] += sig * np.cos(pan * np.pi / 2)
                R[a:b] += sig * np.sin(pan * np.pi / 2)
        root = midi(notes[0] - 12)
        sub = 0.5 * np.sin(2 * np.pi * root * tt) * env
        L[a:b] += sub; R[a:b] += sub
    # gentle pulse in the findings section: soft plucks on chord tones, 100 bpm eighths
    beat = 60 / 100 / 2
    k = 0
    tp = findings0 + 0.5
    while tp < findings1 - 0.8:
        c = int(tp // seg)
        notes = chords[c % 4]
        n = notes[[2, 3, 4, 3][k % 4]] + 12
        a = int(tp * SR); b = min(N, a + int(0.9 * SR))
        tt = np.arange(b - a) / SR
        env = np.exp(-tt * 7.5) * (1 - np.exp(-tt * 400))
        pl = (np.sin(2 * np.pi * midi(n) * tt) + 0.25 * np.sin(4 * np.pi * midi(n) * tt)) * env
        g = 0.16 * smooth(tp, findings0, findings0 + 2.5) * (1 - smooth(tp, findings1 - 3, findings1 - 0.8)) * (1.0 if k % 2 == 0 else 0.7)
        pan = 0.35 if k % 2 == 0 else 0.65
        L[a:b] += g * pl * np.cos(pan * np.pi / 2); R[a:b] += g * pl * np.sin(pan * np.pi / 2)
        tp += beat; k += 1
    # shimmer lift into the close
    sh = smooth(t, close0 - 1, close0 + 3) * (1 - smooth(t, TOTAL - 4, TOTAL))
    for n, pan in ((81, 0.3), (86, 0.7), (88, 0.5)):
        s = 0.05 * np.sin(2 * np.pi * midi(n) * t) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 3.1 + n)) * sh
        L += s * np.cos(pan * np.pi / 2); R += s * np.sin(pan * np.pi / 2)
    # master envelope: fade in, end fade out
    master = smooth(t, 0, 3.0) * (1 - smooth(t, TOTAL - 2.2, TOTAL - 0.1))
    L *= master; R *= master
    # FFT reverb: decaying stereo noise impulse response
    rng = np.random.default_rng(7)
    ir_n = int(2.2 * SR)
    decay = np.exp(-np.arange(ir_n) / SR * 3.0)
    irs = [rng.standard_normal(ir_n) * decay for _ in range(2)]
    nfft = 1 << int(np.ceil(np.log2(N + ir_n)))
    out = []
    for x, ir in zip((L, R), irs):
        ir = ir / np.sqrt(np.sum(ir ** 2))
        wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:N]
        out.append(0.75 * x + 0.55 * wet)
    st = np.stack(out, axis=1)
    st /= np.max(np.abs(st)) / 0.6
    write_wav(AUD / "music.wav", st)


if __name__ == "__main__":
    voice()
    music()
    print("music + voice written", TOTAL)
