"""Joins the frames with a wind sound made here.   python finish_video.py out"""
import os
import subprocess
import sys
import wave

import numpy as np

out, FPS, N, SR = sys.argv[1], 24, 264, 44100
D = N / FPS
t = np.arange(int(D * SR)) / SR
rng = np.random.default_rng(3)


def band(f0, f1):
    s = np.fft.rfft(rng.normal(size=len(t)))
    f = np.fft.rfftfreq(len(t), 1 / SR)
    s *= np.exp(-(np.log(np.maximum(f, 1) / np.sqrt(f0 * f1)) / np.log(f1 / f0)) ** 2 * 2) / np.sqrt(np.maximum(f, 20))
    x = np.fft.irfft(s, len(t))
    return x / np.abs(x).max()


gust = 1 + 0.35 * np.sin(t * 1.3) + 0.25 * np.sin(t * 2.9 + 1)       # same gusts as the cloth
flap = np.maximum(np.sin(5.2 * t * 2), 0) ** 4 * gust
left, right = (0.34 * gust * band(120, 700) + 0.10 * gust ** 2 * band(700, 2400) + 0.22 * flap * band(90, 420) for _ in range(2))
music = np.zeros_like(t)
for i, ch in enumerate(((261.6, 392.0, 523.3), (220.0, 329.6, 523.3), (174.6, 261.6, 440.0), (196.0, 293.7, 493.9))):
    e = np.clip((t - i * D / 4 + 0.6) / 1.0, 0, 1) * np.clip(((i + 1) * D / 4 + 0.6 - t) / 1.0, 0, 1)
    for f in ch:
        music += 0.035 * e * (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t + np.sin(t * 5)))
    for j, k in enumerate((0, 1, 2, 1)):
        u = t - i * D / 4 - j * D / 16
        music += np.where(u > 0, 0.07 * np.exp(-np.maximum(u, 0) * 3) * np.sin(4 * np.pi * ch[k] * u), 0)
fade = np.clip(t / 0.5, 0, 1) * np.clip((D - t) / 1.0, 0, 1)
x = np.stack([left + music, right + music], 1) * fade[:, None]
x *= 0.8 / np.abs(x).max()
snd = os.path.join(out, "wind.wav")
with wave.open(snd, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((x * 32767).astype("<i2").tobytes())
subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", os.path.join(out, "frames", "f_%04d.png"), "-i", snd,
                "-vf", f"scale=1920:1080:flags=lanczos,unsharp=5:5:0.5,fade=t=in:d=0.4,fade=t=out:st={D - 0.6}:d=0.6", "-c:v", "libx264", "-crf", "20", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", os.path.join(out, "glider.mp4")], check=True)
