"""Glow, flash and vignette over the rendered frames, soft sound made from code, then mp4 and preview.
    python finish_video.py out            needs numpy, pillow and ffmpeg
"""
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageFilter

FPS, BURST, W, H = 24, 7.0, 1920, 1080


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def finish(path, i):
    t = i / FPS
    im = Image.open(path).convert("RGB")
    a = np.asarray(im, np.float32) / 255
    hi = np.clip((a.max(2, keepdims=True) - 0.80) / 0.20, 0, 1) * a
    h = Image.fromarray((hi * 255).astype("uint8"))
    s = im.width / 960
    glow = sum(np.asarray(h.filter(ImageFilter.GaussianBlur(r * s)), np.float32) / 255 * k for r, k in ((3, 0.35), (12, 0.35), (40, 0.45)))
    a = 1 - (1 - a) * (1 - np.clip(glow * np.array([0.75, 0.95, 1.1], np.float32), 0, 1))
    f = float(0.9 * ss(6.75, 7.0, t) if t < BURST else 0.95 * np.exp(-5.5 * (t - BURST)))
    a = a * (1 - f) + np.array([0.90, 0.98, 1.0], np.float32) * f
    y, x = np.mgrid[-1:1:a.shape[0] * 1j, -1:1:a.shape[1] * 1j]
    a *= (1 - 0.30 * np.clip((x * x + y * y) / 2, 0, 1) ** 1.3)[..., None]
    a *= float(ss(-0.05, 0.6, t))
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8")).resize((W, H), Image.LANCZOS)


def sound(path, dur):
    sr = 44100
    t = np.arange(int(sr * dur)) / sr
    r = np.random.default_rng(3)
    out = np.zeros(len(t))

    def add(at, sig):
        i = int(at * sr)
        n = min(len(sig), len(out) - i)
        out[i:i + n] += sig[:n]

    def bell(f, d, v):
        x = np.arange(int(sr * d)) / sr
        return v * sum(k * np.sin(2 * np.pi * f * m * x) * np.exp(-x * e / d) for m, k, e in ((1, 1, 5), (2.01, .4, 8), (3.02, .2, 12))) * np.minimum(1, x * 200)
    for f in (55, 82.4, 110, 164.8):                              # pad that grows
        out += 0.035 * np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * 0.2 * t + f)) * (0.5 + ss(4, 7, t) * (t < BURST) + 0.6 * ss(7, 8.5, t))
    for a, b, v in ((2.05, 2.7, .5), (3.35, 4.1, .8), (4.72, 5.3, 1), (5.7, 6.95, 1.3)):   # the egg knocks on the nest
        x = a
        while x < b:
            n = int(sr * 0.05)
            add(x, v * 0.16 * r.normal(size=n) * np.exp(-np.arange(n) / 260) + v * 0.20 * np.sin(2 * np.pi * 140 * np.arange(n) / sr) * np.exp(-np.arange(n) / 500))
            x += r.uniform(0.07, 0.12)
    for c in np.r_[r.uniform(3.4, 6.2, 22), r.uniform(6.2, 6.98, 22)]:                     # cracks
        n = int(sr * 0.03)
        add(c, r.uniform(0.10, 0.28) * np.diff(r.normal(size=n + 1)) * np.exp(-np.arange(n) / r.uniform(60, 220)))
    x = np.arange(int(sr * 1.6)) / sr
    add(BURST - 1.6, 0.16 * r.normal(size=len(x)) * (x / 1.6) ** 3)                        # rise
    x = np.arange(int(sr * 2.5)) / sr
    add(BURST, 0.75 * np.sin(2 * np.pi * (38 * x + 14 * (1 - np.exp(-6 * x)))) * np.exp(-2.6 * x) + 0.30 * r.normal(size=len(x)) * np.exp(-7 * x))
    for i, f in enumerate((523.3, 659.3, 784, 987.8, 1174.7, 1318.5, 1568)):               # chime of the reveal
        add(BURST + 0.15 + i * 0.11, bell(f, 2.6, 0.10))
    for i, fs in enumerate(((261.6, 392, 523.3, 659.3), (293.7, 440, 587.3, 740), (329.6, 493.9, 659.3, 830.6))):
        for f in fs:
            add(8.7 + i * 1.7, bell(f, 3.4, 0.075))
    ph = 7.4 * (t - BURST - 1.5)                                                            # wing beats
    wn = np.convolve(r.normal(size=len(t)), np.ones(60) / 60, "same")
    out += 0.7 * wn * np.clip(-np.cos(ph), 0, 1) ** 3 * ss(8.2, 9, t)
    out *= ss(0, 0.6, t) * (1 - ss(dur - 1.0, dur, t))
    out = np.tanh(out * 1.2) * 0.8
    with wave.open(path, "wb") as w:
        w.setparams((1, 2, sr, 0, "NONE", ""))
        w.writeframes((out * 32767).astype("<i2").tobytes())


def main():
    out = sys.argv[1]
    fr = sorted(f for f in os.listdir(os.path.join(out, "frames")) if f.startswith("f_"))
    wav, mp4 = os.path.join(out, "sound.wav"), os.path.join(out, "hatching.mp4")
    sound(wav, len(fr) / FPS)
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-crf", "19", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", mp4], stdin=subprocess.PIPE)
    for f in fr:
        p.stdin.write(finish(os.path.join(out, "frames", f), int(f[2:6]) - 1).tobytes())
    p.stdin.close()
    sys.exit(p.wait())


if __name__ == "__main__":
    main()
