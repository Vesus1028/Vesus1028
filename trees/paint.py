"""Painted textures for the trees: bark that repeats, and leaves. Only numpy and PIL."""
import numpy as np
from PIL import Image

S = 1024


def pn(seed, fx, fy, b=1.6, n=S):
    """Noise that repeats at the edges, about fx by fy waves, from 0 to 1."""
    r = np.random.default_rng(seed)
    kx, ky = np.fft.fftfreq(n, 1 / n)[None], np.fft.fftfreq(n, 1 / n)[:, None]
    k = np.sqrt((kx / fx) ** 2 + (ky / fy) ** 2)
    x = np.fft.ifft2(np.fft.fft2(r.normal(size=(n, n))) * np.where(k < 0.6, 0, 1 / np.maximum(k, 1e-6) ** b)).real
    return np.clip(0.5 + x / x.std() * 0.2, 0, 1)


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(h, *stops):
    p = [s[0] for s in stops]
    return np.stack([np.interp(h, p, [s[1][i] for s in stops]) for i in range(3)], -1)


def lay(c, k, col):
    return c * (1 - k[..., None]) + np.array(col) * k[..., None]


def bark(kind):
    """Colour and height."""
    y, x = np.mgrid[0:S, 0:S] / S
    fine, spots = pn(1, 60, 60, 1.0), pn(2, 5, 5, 1.8)
    if kind in ("carvalho", "ipe", "acacia"):
        f = {"carvalho": (13, 2.6), "ipe": (20, 3.4), "acacia": (15, 5)}[kind]
        a = 1 - np.abs(pn(3, *f, 1.7) - 0.5) * 4
        crack = sm(0.45, 0.98, a)
        cross = sm(0.80, 0.99, 1 - np.abs(pn(4, 7, 13, 1.7) - 0.5) * 4) * 0.6
        h = np.clip(1 - np.maximum(crack, cross) * 0.85 - (1 - fine) * 0.35, 0, 1)
        pal = {"carvalho": ((0.10, 0.065, 0.045), (0.34, 0.235, 0.16), (0.56, 0.43, 0.31)), "ipe": ((0.13, 0.10, 0.085), (0.37, 0.29, 0.24), (0.60, 0.51, 0.43)), "acacia": ((0.15, 0.095, 0.065), (0.42, 0.28, 0.185), (0.64, 0.47, 0.33))}[kind]
        c = ramp(h, (0.05, pal[0]), (0.5, pal[1]), (0.95, pal[2]))
        moss = {"carvalho": 0.75, "ipe": 0.3, "acacia": 0}[kind]
        c = lay(c, sm(0.56, 0.75, spots) * moss * (0.5 + 0.5 * fine), (0.27, 0.36, 0.13))
    elif kind == "sumauma":
        lines = sm(0.72, 0.98, 1 - np.abs(pn(5, 2.2, 26, 1.8) - 0.5) * 4)
        h = np.clip(0.62 + 0.5 * (pn(6, 6, 4, 1.6) - 0.5) + 0.28 * (fine - 0.5) - 0.32 * lines, 0, 1)
        c = ramp(h, (0.2, (0.27, 0.245, 0.20)), (0.6, (0.53, 0.49, 0.41)), (0.95, (0.73, 0.70, 0.61)))
        c = lay(c, sm(0.58, 0.80, spots) * 0.5 * (0.5 + 0.5 * fine), (0.36, 0.44, 0.22))
        c = lay(c, sm(0.62, 0.80, pn(8, 6, 6, 2.0)) * 0.28, (0.78, 0.80, 0.70))
    elif kind == "baoba":
        fold = 1 - np.abs(pn(3, 5, 1.6, 2.0) - 0.5) * 4
        h = np.clip(0.72 - 0.26 * sm(0.45, 1, fold) ** 1.5 + 0.35 * (pn(9, 4, 7, 1.8) - 0.5) + 0.35 * (fine - 0.5) - 0.2 * sm(0.85, 1, 1 - np.abs(pn(5, 4, 22, 1.8) - 0.5) * 4), 0, 1)
        c = ramp(h, (0.1, (0.25, 0.17, 0.14)), (0.55, (0.52, 0.40, 0.33)), (0.95, (0.74, 0.61, 0.51)))
    elif kind == "coqueiro":
        yy = y * 13 + 0.35 * (pn(3, 3, 3, 2) - 0.5) * 2
        r = yy - np.floor(yy)
        h = np.clip(0.35 + 0.6 * r ** 0.6 - 0.9 * sm(0.90, 1.0, r) - 0.4 * sm(0.8, 1, 1 - np.abs(pn(4, 24, 4, 1.6) - 0.5) * 4) + 0.3 * (fine - 0.5), 0, 1)
        c = ramp(h, (0.05, (0.21, 0.155, 0.115)), (0.5, (0.50, 0.41, 0.32)), (0.95, (0.74, 0.65, 0.54)))
    elif kind == "anel":                           # pale trunk with rings: embauba and acai
        yy = y * 5 + 0.05 * (pn(3, 3, 3, 2) - 0.5)
        q = np.abs(yy - np.floor(yy) - 0.5) * 2
        ring = sm(0.90, 0.97, q)
        h = np.clip(0.62 + 0.30 * (fine - 0.5) + 0.35 * (pn(6, 8, 3, 1.7) - 0.5) - 0.42 * ring + 0.15 * sm(0.78, 0.9, q), 0, 1)
        c = ramp(h, (0.15, (0.30, 0.275, 0.235)), (0.6, (0.62, 0.595, 0.53)), (0.95, (0.82, 0.80, 0.73)))
        c = lay(c, sm(0.60, 0.80, spots) * 0.45, (0.42, 0.48, 0.30))
    elif kind == "cacto":                          # green skin with ribs
        q = np.abs((x * 5) % 1 - 0.5) * 2          # 1 on the edge of each rib
        sp = np.exp(-(((y * 14) % 1 - 0.5) / 0.13) ** 2) * sm(0.86, 0.96, q)
        h = np.clip(0.30 + 0.5 * q + 0.25 * (fine - 0.5) + 0.3 * sp, 0, 1)
        c = ramp(h, (0.2, (0.17, 0.30, 0.12)), (0.6, (0.33, 0.49, 0.19)), (0.95, (0.52, 0.65, 0.28)))
        c = lay(c, sm(0.90, 1.0, q) * 0.6, (0.62, 0.62, 0.36))
        c = lay(c, sp * 0.8, (0.35, 0.22, 0.13))
    elif kind == "cavalinha":                      # thin vertical ribs of the giant horsetail
        q = 0.5 + 0.5 * np.cos(2 * np.pi * 14 * x)
        h = np.clip(0.18 + 0.6 * q + 0.35 * (fine - 0.5), 0, 1)
        c = ramp(h, (0.1, (0.17, 0.27, 0.12)), (0.5, (0.36, 0.48, 0.20)), (0.95, (0.60, 0.68, 0.34)))
        c = lay(c, sm(0.55, 0.78, spots) * 0.45, (0.45, 0.36, 0.18))
    elif kind == "escama":                         # diamond scars of the scale tree
        w = 0.02 * (pn(3, 4, 4, 2) - 0.5)
        a, b = (7 * x + 4 * y + w * 4) % 1, (7 * x - 4 * y + w * 4) % 1
        e = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b)) * 2
        scar = 1 - sm(0.10, 0.17, np.hypot(a - 0.5, b - 0.5))
        h = np.clip(sm(0.03, 0.55, e) * 0.85 - 0.5 * scar + 0.35 * (fine - 0.5), 0, 1)
        c = ramp(h, (0.02, (0.17, 0.145, 0.10)), (0.45, (0.36, 0.335, 0.225)), (0.9, (0.58, 0.55, 0.39)))
        c = lay(c, sm(0.55, 0.75, spots) * 0.5, (0.26, 0.38, 0.17))
    else:                                          # fibres and leaf scars of the tree fern
        a = 1 - np.abs(pn(3, 34, 4, 1.4) - 0.5) * 4
        u, v = (6 * x) % 1 - 0.5, (6 * y + 0.5 * (np.floor(6 * x) % 2)) % 1 - 0.5
        d = np.hypot(u * 1.25, v * 0.95)
        h = np.clip(0.55 - 0.42 * sm(0.4, 1, a) + 0.45 * (fine - 0.5) + 0.20 * np.exp(-((d + 0.12 * (pn(12, 9, 9, 1.6) - 0.5) - 0.27) / 0.06) ** 2) - 0.10 * (d < 0.2), 0, 1)
        c = ramp(h, (0.05, (0.13, 0.085, 0.055)), (0.5, (0.38, 0.255, 0.155)), (0.95, (0.64, 0.47, 0.30)))
        c = lay(c, sm(0.54, 0.72, spots) * 0.6, (0.22, 0.34, 0.12))
    c = c * (0.90 + 0.2 * spots[..., None])
    return c, h


def normal(h, k=6.0):
    dx, dy = (np.roll(h, 1, 1) - np.roll(h, -1, 1)) * k, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    n = np.stack([dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * 0.5 + 0.5


def leaf(img, x, y, ang, ln, wd, col, kind="broad", shadow=0.5, wrap=None):
    """Paints one leaf, or one flower petal, over img (float, sRGB)."""
    H, W = img.shape[:2]
    R = int(ln + wd + 4)
    X, Y = np.arange(int(x) - R, int(x) + R), np.arange(int(y) - R, int(y) + R)
    if wrap is None:
        X, Y = X[(X >= 0) & (X < W)], Y[(Y >= 0) & (Y < H)]
    if not len(X) or not len(Y):
        return
    gx, gy = np.meshgrid(X - x, Y - y)
    t = (gx * np.cos(ang) + gy * np.sin(ang)) / ln
    s = (-gx * np.sin(ang) + gy * np.cos(ang)) / wd
    tt = np.clip(t, 0, 1)
    if kind == "petal":
        w = np.sin(np.pi * tt ** 1.7) ** 0.5
    elif kind == "thin":
        w = np.sin(np.pi * tt ** 0.8) ** 0.8
    else:
        w = np.sin(np.pi * tt ** 0.72) ** 0.85
    d = (np.abs(s) - w) * wd
    inside = (t > 0) & (t < 1)
    m = np.where(inside, 1 - sm(-1.0, 0.8, d), 0)
    sh = np.where((t > -0.03) & (t < 1.06), 1 - sm(-2, wd * 0.35 + 3, d), 0) * shadow
    col = np.array(col)
    q = np.abs(s) / np.maximum(w, 0.05)
    lum = 0.80 + 0.30 * tt + 0.10 * np.sign(s) * (kind != "petal") - 0.16 * q ** 3
    if kind != "petal":
        lum = lum + 0.30 * np.exp(-(s * wd / max(wd * 0.07, 1.0)) ** 2) + 0.07 * np.sin((t * ln - np.abs(s) * wd * 0.8) * 2 * np.pi / max(ln * 0.13, 5))
    c = col * lum[..., None]
    ix = np.ix_(Y % H, X % W)
    old = img[ix] * (1 - sh[..., None])
    img[ix] = old * (1 - m[..., None]) + c * m[..., None]


TIPS = 6                                          # points of each tuft, the same in the mesh


def flower(img, x, y, r, a0, rng, pal):
    for k in range(5):
        leaf(img, x, y, a0 + k * 2 * np.pi / 5, r, r * 0.42, np.array(pal[rng.integers(len(pal))]) * rng.uniform(0.9, 1.08), "petal", 0.22, True)
    Y, X = np.mgrid[0:int(r), 0:int(r)] - r / 2
    k = np.exp(-(X ** 2 + Y ** 2) / (r * 0.17) ** 2)[..., None]
    ix = np.ix_((Y[:, 0] + y).astype(int) % img.shape[0], (X[0] + x).astype(int) % img.shape[1])
    img[ix] = img[ix] * (1 - k) + np.array((1.0, 0.86, 0.35)) * k


def foliage(pal, style, seed=1):
    """Atlas: 8 tufts on the upper half, from dark to light, dense leaves on the lower half."""
    rng = np.random.default_rng(seed)
    pal = np.array(pal)
    img = np.ones((S, S, 3)) * pal.mean(0) * 0.35
    kind = "thin" if style in ("digit", "fino") else "broad"

    def one(im, x, y, ang, ln, tone):
        c = pal[rng.integers(len(pal))] * tone * rng.uniform(0.88, 1.12)
        if style == "fino":                        # leaf made of many small ones
            n = 11
            for i in range(n):
                t = (i + 1) / n
                px, py = x + np.cos(ang) * ln * t * 0.92, y + np.sin(ang) * ln * t * 0.92
                q = ln * 0.30 * np.sin(np.pi * min(0.16 + t * 0.80, 1)) + 3
                for s in (-1, 1):
                    leaf(im, px, py, ang + s * 1.05, q, max(q * 0.19, 2.2), c * rng.uniform(0.9, 1.1), "broad", 0.18, True)
        else:
            leaf(im, x, y, ang, ln, ln * (0.17 if style == "digit" else 0.27), c, kind, 0.4, True)
    low = np.ones((512, S, 3)) * pal.mean(0) * 0.42
    n = {"fino": 700, "flor": 1500}.get(style, 1500)
    for i in range(n):
        x, y, tone = rng.uniform(0, S), rng.uniform(0, 512), 0.62 + 0.42 * i / n
        if style == "flor":
            flower(low, x, y, rng.uniform(17, 26), rng.uniform(0, 6.3), rng, pal * (tone + 0.12))
        else:
            one(low, x, y, rng.uniform(0, 6.3), rng.uniform(38, 58), tone)
    img[512:] = low
    for k in range(8):
        tone = 0.90 + 0.50 * k / 7
        im = np.ones((256, 256, 3)) * pal.mean(0) * tone * 0.55
        c, R = 128, 124
        if style == "flor":
            for ring, m, r in ((0.72, 12, 34), (0.66, 6, 40), (0.36, 6, 40), (0.0, 1, 42)):
                for i in range(m):
                    a = 2 * np.pi * i / max(m, 1) + rng.uniform(-0.1, 0.1)
                    flower(im, c + np.cos(a) * ring * R, c + np.sin(a) * ring * R, r, rng.uniform(0, 6.3), rng, pal * tone)
        else:
            for off, ln, r0 in ((0.5, 0.74, 0), (0.0, 1.0, 0), (0.25, 0.60, 0), (0.75, 0.42, 0)):
                for i in range(TIPS):
                    a = 2 * np.pi * (i + off) / TIPS + rng.uniform(-0.05, 0.05) * (off > 0)
                    if style != "digit" and style != "fino" and off in (0.0, 0.5):
                        for s in (-1, 1):          # small leaves beside each big one
                            one(im, c + np.cos(a) * R * 0.30, c + np.sin(a) * R * 0.30, a + s * 0.62, R * 0.42 * ln, tone * 0.85)
                    one(im, c, c, a, R * ln, tone * (0.78 if off == 0.5 else 1 if off == 0 else 1.10))
        img[(k // 4) * 256:(k // 4) * 256 + 256, (k % 4) * 256:(k % 4) * 256 + 256] = im
    return np.clip(img, 0, 1)


def blades(pal, fern=False, seed=2):
    """8 columns, each one a long leaf from base (bottom) to tip (top). 6 green, 1 yellow, 1 dry."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:S, 0:128]
    t, s = 1 - y / S, (x - 63.5) / 64
    img = np.zeros((S, S, 3))
    for k in range(8):
        col = np.array(pal[k])
        fib = pn(20 + k, 30, 2, 1.0)[:, :128]
        if fern:                                   # small leaflets on both sides of the rib
            q = (t * 26 - np.abs(s) * 1.3) % 1
            l = 0.62 + 0.50 * sm(0.0, 0.30, q) * (1 - sm(0.72, 1.0, q))
            l = np.where((q > 0.93) | (q < 0.05), 0.42, l)
        else:
            l = 0.92 + 0.10 * np.sign(s) - 0.12 * np.abs(s) ** 2
        l = l + 0.45 * np.exp(-(s / 0.07) ** 2) + 0.22 * (fib - 0.5) + 0.22 * (t - 0.4)
        c = np.clip(col * 1.42, 0, 1) * l[..., None]
        c = lay(c, sm(0.86, 1.0, t + 0.10 * (fib - 0.5)) * 0.45, (0.62, 0.55, 0.22))
        img[:, k * 128:k * 128 + 128] = c
    return np.clip(img, 0, 1)


def save(path, a):
    Image.fromarray((np.clip(a, 0, 1) * 255).round().astype(np.uint8)).save(path)
