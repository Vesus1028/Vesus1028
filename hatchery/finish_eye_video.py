"""Joins the animation, the eye scene and the close-up of each rarity in one mp4 with sound.
    python finish_eye_video.py out
"""
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import finish_video as v
from eye_table import BOX, HOLD, N

FONT = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf") if os.path.exists(f)), None)
SHOW = [("raro", "RARO", (90, 190, 255)), ("epico", "ÉPICO", (200, 110, 255)), ("lendario", "LENDÁRIO", (255, 205, 50)), ("mitico", "MÍTICO", (255, 70, 50)), ("secreto", "SECRETO", (110, 245, 235))]
CUT, FPS = 127, v.FPS


def label(im, text, colour, k):
    lay = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(lay)
    f = ImageFont.truetype(FONT, 92) if FONT else ImageFont.load_default(92)
    a = int(255 * k)
    d.text((im.width / 2, im.height - 105), text, font=f, anchor="mm", fill=(*colour, a), stroke_width=7, stroke_fill=(5, 8, 25, a))
    glow = lay.filter(ImageFilter.GaussianBlur(16))
    return Image.alpha_composite(Image.alpha_composite(im.convert("RGBA"), glow), lay).convert("RGB")


def soft_mask(w, h):
    m = Image.new("L", (w, h))
    e = 14
    ImageDraw.Draw(m).rectangle([BOX[0] * w + e, (1 - BOX[3]) * h + e, BOX[2] * w - e, (1 - BOX[1]) * h - e], fill=255)
    return m.filter(ImageFilter.GaussianBlur(5))


def main():
    out = sys.argv[1]
    fr = lambda i: Image.open(f"{out}/frames/f_{i:04d}.png").convert("RGB")
    eye = lambda r, i: Image.open(f"{out}/eye_{r}/e_{i:04d}.png")
    tmp = os.path.join(out, "_t.png")

    def fin(im, i):
        im.save(tmp)
        return v.finish(tmp, i)
    total = len([f for f in os.listdir(f"{out}/frames") if f.startswith("f_")])
    span = HOLD[1] - HOLD[0]
    n = total + N + len(SHOW) * span

    # Sound: the one of the animation, opened in the middle for the eye
    wav, a_wav = os.path.join(out, "eye_sound.wav"), os.path.join(out, "sound.wav")
    v.sound(a_wav, total / FPS)
    with wave.open(a_wav) as w:
        s = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32767
    sr, r = 44100, np.random.default_rng(9)
    t = np.arange(int(sr * N / FPS)) / sr
    ss = v.ss

    def beat(t0, tt):
        x = np.clip(tt - t0, 0, None)
        return np.sin(2 * np.pi * (46 * x + 5 * (1 - np.exp(-18 * x)))) * np.exp(-11 * x) * (tt >= t0)

    def tone(tt, t0, fs, dec=1.6):
        x = np.clip(tt - t0, 0, None)
        return sum(np.sin(2 * np.pi * f * x + 0.4 * np.sin(2 * np.pi * f * 2.01 * x) * np.exp(-4 * x)) for f in fs) / len(fs) * np.exp(-dec * x) * np.minimum(1, x * 60) * (tt >= t0)
    hush = 0.04 * np.sin(2 * np.pi * 41 * t) + 0.05 * np.sin(2 * np.pi * 61.5 * t + np.sin(t * 2))
    creak = r.normal(size=len(t)) * np.clip(np.sin(2 * np.pi * (38 * t + 14 * t * t)), 0, 1) ** 6 * 0.10 * (ss(0.55, 0.7, t) * (1 - ss(1.25, 1.35, t)))
    clack = 0.5 * r.normal(size=len(t)) * np.exp(-60 * np.clip(t - 3.36, 0, None)) * (t >= 3.36)
    e = hush + creak + clack + sum(0.30 * beat(b, t) + 0.18 * beat(b + 0.17, t) for b in (0.45, 1.35, 2.15, 2.75)) + 0.28 * tone(t, 1.42, (392, 523.3, 659.3)) + 0.20 * tone(t, 2.44, (784, 1046.5, 1318.5), 2.5)
    e *= np.minimum(1, t * 30)
    i = int(sr * CUT / FPS)
    parts = [s[:i], e * 0.9, s[i:]]
    ts = np.arange(int(sr * span / FPS)) / sr
    for fs in ((261.6, 329.6, 392), (277.2, 349.2, 440), (293.7, 440, 587.3), (220, 277.2, 329.6), (329.6, 493.9, 740)):
        parts.append((0.25 * beat(0.1, ts) + 0.15 * beat(0.27, ts) + 0.2 * beat(1.05, ts) + 0.34 * tone(ts, 0.25, fs, 1.5) + 0.08 * np.sin(2 * np.pi * 41 * ts)) * np.minimum(1, ts * 20) * (1 - ss(span / FPS - 0.25, span / FPS, ts)))
    s = np.tanh(np.concatenate(parts))
    with wave.open(wav, "wb") as w:
        w.setparams((1, 2, sr, 0, "NONE", ""))
        w.writeframes((s * 32000).astype("<i2").tobytes())

    mp4 = os.path.join(out, "hatching_eye.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{v.W}x{v.H}", "-r", str(FPS), "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-crf", "20", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
    put = lambda im: p.stdin.write(im.tobytes())
    for k in range(1, CUT + 1):
        put(fin(fr(k), k - 1))
    for k in range(N):                                   # short dissolve hides the change of the sparks
        im = eye("secreto", k).convert("RGB")
        if k < 6:
            im = Image.blend(fr(CUT + 1 + k), im, (k + 1) / 7)
        put(fin(im, CUT))
    for k in range(CUT + 1, total + 1):
        im = fin(fr(k), k - 1)
        last = total - k
        put(im if last >= 14 else Image.blend(Image.new("RGB", im.size), im, last / 14))
    mask = None
    for r_, text, colour in SHOW:
        for j, k in enumerate(range(*HOLD)):
            im = eye("secreto", k).convert("RGB")
            if r_ != "secreto":
                mask = mask or soft_mask(*im.size)
                im = Image.composite(eye(r_, k).convert("RGB"), im, mask)
            im = label(fin(im, CUT), text, colour, float(ss(3, 10, j)))
            f = float(ss(-1, 5, j) * (1 - ss(span - 6, span, j)))
            put(Image.blend(Image.new("RGB", im.size), im, f))
    p.stdin.close()
    print("frames", n, "exit", p.wait())


if __name__ == "__main__":
    main()
