"""A 10-scene space voyage, stored in panel slots 1-10 and played in turn.

    1 Earth-rise      2 Launch          3 Warp jump      4 Nebula drift
    5 Ringed planet   6 Asteroid field  7 Black hole     8 Spiral galaxy
    9 Alien aurora   10 Supernova

Usage:
    python examples/voyage.py                          # store slots 1-10, playlist 1..10
    python examples/voyage.py --preview-dir previews --no-send
"""
import argparse
import asyncio
import math
import os
import random
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
import blackhole  # noqa: E402
import space      # noqa: E402
from ledmatrix import Panel  # noqa: E402

W = H = 32
CX = CY = 15.5
TAU = 2 * math.pi


# ------------------------------------------------------------------ helpers
class Canvas:
    def __init__(self, bg=(0, 0, 0)):
        self.px = [[list(bg) for _ in range(W)] for _ in range(H)]

    def add(self, x, y, col, a=1.0):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W and 0 <= y < H:
            p = self.px[y][x]
            for i in range(3):
                p[i] += col[i] * a

    def set(self, x, y, col, a=1.0):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W and 0 <= y < H:
            p = self.px[y][x]
            for i in range(3):
                p[i] = p[i] + (col[i] - p[i]) * a

    def image(self):
        img = Image.new("RGB", (W, H))
        img.putdata([tuple(max(0, min(255, int(v))) for v in self.px[y][x])
                     for y in range(H) for x in range(W)])
        return img


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def ramp(stops, t):
    """Colour from a list of (pos, rgb) stops."""
    t = max(0.0, min(1.0, t))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            return lerp(c0, c1, (t - p0) / max(p1 - p0, 1e-6))
    return stops[-1][1]


def starfield(seed, n=30):
    r = random.Random(seed)
    return [(r.uniform(0, W), r.uniform(0, H), r.random(), r.choice((0.5, 0.8, 1.0))) for _ in range(n)]


def draw_stars(cv, stars, ph, dx=0.0, dy=0.0, twinkle=3):
    for x, y, p, b in stars:
        k = b * (0.45 + 0.55 * (0.5 + 0.5 * math.sin(TAU * (ph * twinkle + p))))
        cv.add((x + dx) % W, (y + dy) % H, (200, 210, 255), k)


# ------------------------------------------------------------------ 1 Earth-rise
def earthrise(t, T=64):
    ph = t / T
    cv = Canvas((1, 1, 6))
    draw_stars(cv, starfield(1, 26), ph)
    pr, pcx, pcy = 30.0, 15.5, 47.0
    sun = (4.0, 17.0)
    for y in range(H):
        for x in range(W):
            dx, dy = (x - pcx) / pr, (y - pcy) / pr
            rr = dx * dx + dy * dy
            d = math.sqrt(rr) * pr
            if rr <= 1:
                dz = math.sqrt(1 - rr)
                lon = math.atan2(dx, dz) + TAU * ph
                lat = dy
                land = math.sin(3 * lon + 2 * math.sin(lat * 6)) + math.sin(5 * lon - lat * 9) * 0.6
                ocean = (10, 50, 140)
                col = (40, 110, 40) if land > 0.6 else ocean
                if math.sin(5 * lon + 1.3) * math.sin(lat * 11 + 2 * math.sin(3 * lon)) > 0.45:
                    col = (220, 230, 240)          # clouds
                light = max(0.0, -dx * 0.8 - dy * 0.3 + dz * 0.5)
                k = 0.08 + 0.95 * light
                cv.set(x, y, tuple(c * k for c in col))
                cv.add(x, y, (40, 120, 255), (1 - dz) * 0.8)
            elif d < pr + 2.2:                       # atmosphere glow
                cv.add(x, y, (60, 140, 255), (1 - (d - pr) / 2.2) * 0.9)
    pulse = 0.75 + 0.25 * math.sin(TAU * ph)
    for y in range(H):                               # sun glare on the horizon
        for x in range(W):
            d = math.hypot(x - sun[0], (y - sun[1]) * 1.6)
            cv.add(x, y, (255, 220, 160), math.exp(-d * d / (10 * pulse)) * 1.3 * pulse)
            if abs(y - sun[1]) < 0.6:
                cv.add(x, y, (255, 200, 140), math.exp(-abs(x - sun[0]) / 8) * 0.5 * pulse)
    return cv.image()


# ------------------------------------------------------------------ 2 Launch
ROCKET = [
    "...R...",
    "..RRR..",
    "..WWW..",
    ".WWBWW.",
    ".WWWWW.",
    ".WWWWW.",
    ".WWWWW.",
    "RWWWWWR",
    "RRWWWRR",
    "R.G.G.R",
]
ROCKET_COLS = {"R": (220, 40, 40), "W": (225, 225, 235), "B": (60, 160, 255), "G": (120, 120, 130)}


def launch(t, T=48):
    ph = t / T
    cv = Canvas((2, 2, 12))
    stars = starfield(2, 34)
    draw_stars(cv, stars, ph, dy=ph * H * 2, twinkle=2)       # stars stream downward
    for x, y, p, b in stars[:10]:                              # speed lines
        yy = (y + ph * H * 2) % H
        for i in range(1, 3):
            cv.add(x, yy - i, (150, 170, 255), b * 0.35 / i)
    ox = 12 + round(1.2 * math.sin(TAU * ph))          # whole pixels: the sprite stays crisp
    oy = 6 + round(0.8 * math.sin(TAU * ph * 2))
    for ry, row in enumerate(ROCKET):
        for rx, ch in enumerate(row):
            if ch in ROCKET_COLS:
                cv.set(ox + rx, oy + ry, ROCKET_COLS[ch])
    rnd = random.Random(t)
    flame_len = 7 + 3 * math.sin(TAU * ph * 4) + rnd.random() * 2
    for i in range(int(flame_len) + 1):
        k = i / flame_len
        col = ramp([(0, (255, 255, 220)), (0.35, (255, 200, 60)), (0.7, (255, 90, 20)), (1, (120, 20, 40))], k)
        half = 1.6 * (1 - k * 0.6) + rnd.random() * 0.6
        for dx in range(-2, 3):
            if abs(dx) <= half:
                cv.add(ox + 3 + dx, oy + 10 + i, col, 1 - k * 0.7)
    return cv.image()


# ------------------------------------------------------------------ 3 Warp jump
WARP = [(random.Random(i).uniform(-1, 1), random.Random(i * 7 + 1).uniform(-1, 1), random.Random(i * 13).random())
        for i in range(70)]


def warp(t, T=40):
    ph = t / T
    cv = Canvas((1, 0, 6))
    for y in range(H):
        for x in range(W):
            d = math.hypot(x - CX, y - CY)
            cv.add(x, y, (80, 40, 160), math.exp(-d * d / 18) * (0.6 + 0.3 * math.sin(TAU * ph * 2)))
    for sx, sy, z0 in WARP:
        z = ((z0 - ph) % 1.0) * 0.97 + 0.03                    # one pass per loop -> seamless
        for trail in range(5):
            zz = z + trail * 0.025
            px_, py_ = CX + sx / zz * 4, CY + sy / zz * 4
            k = (1 - z) ** 1.5 * (1 - trail / 5)
            col = lerp((120, 160, 255), (255, 255, 255), 1 - z)
            cv.add(px_, py_, col, k * 1.4)
    return cv.image()


# ------------------------------------------------------------------ 4 Nebula drift
def nebula(t, T=64):
    ph = t / T
    a = TAU * ph
    cv = Canvas()
    stops = [(0, (2, 0, 8)), (0.35, (60, 0, 80)), (0.55, (200, 30, 120)), (0.7, (255, 140, 90)),
             (0.82, (60, 200, 220)), (1, (230, 255, 255))]
    for y in range(H):
        for x in range(W):
            v = (math.sin(x * 0.28 + a) + math.sin(y * 0.23 - a)
                 + math.sin((x + y) * 0.17 + 2 * a)
                 + math.sin(math.hypot(x - 16 - 7 * math.cos(a), y - 16 - 7 * math.sin(a)) * 0.38))
            v = (v + 4) / 8
            cv.set(x, y, ramp(stops, v ** 1.6))
    draw_stars(cv, starfield(4, 22), ph, twinkle=2)
    return cv.image()


# ------------------------------------------------------------------ 6 Asteroid field
ROCKS = [(random.Random(i).uniform(0, 44), random.Random(i + 50).uniform(2, 29),
          random.Random(i + 90).uniform(1.6, 4.2), random.Random(i + 130).choice((1, 2)),
          random.Random(i + 170).random() * TAU) for i in range(9)]


def asteroids(t, T=64):
    ph = t / T
    cv = Canvas((1, 1, 6))
    draw_stars(cv, starfield(6, 30), ph, dx=-ph * W)           # far stars drift one screen per loop
    span = 44
    for x0, y0, r, speed, rot0 in sorted(ROCKS, key=lambda k: k[2]):
        cx = (x0 - ph * span * speed) % span - 6
        rot = rot0 + TAU * ph * speed
        for y in range(int(y0 - r - 2), int(y0 + r + 3)):
            for x in range(int(cx - r - 2), int(cx + r + 3)):
                dx, dy = x - cx, y - y0
                d = math.hypot(dx, dy)
                th = math.atan2(dy, dx)
                edge = r * (1 + 0.22 * math.sin(3 * th + rot) + 0.12 * math.sin(5 * th - rot * 2))
                if d <= edge:
                    light = 0.25 + 0.75 * max(0.0, (-dx - dy) / (edge * 1.4) + 0.5)
                    crater = 0.7 if math.sin(dx * 1.7 + rot) * math.sin(dy * 1.9) > 0.55 else 1.0
                    base = (150, 120, 95) if r > 2.5 else (125, 115, 110)
                    cv.set(x, y, tuple(c * light * crater for c in base))
    return cv.image()


# ------------------------------------------------------------------ 8 Spiral galaxy
def galaxy(t, T=64):
    ph = t / T
    cv = Canvas((1, 0, 5))
    draw_stars(cv, starfield(8, 20), ph, twinkle=2)
    for y in range(H):
        for x in range(W):
            dx, dy = x - CX, (y - CY) / 0.62
            r = math.hypot(dx, dy)
            th = math.atan2(dy, dx)
            arm = (0.5 + 0.5 * math.cos(2 * th - 3.0 * math.log(r + 1) - TAU * ph)) ** 3
            disk = math.exp(-r / 8.0)
            k = arm * disk * 2.2
            col = ramp([(0, (255, 240, 200)), (0.3, (180, 200, 255)), (1, (90, 110, 255))], r / 14)
            cv.add(x, y, col, k)
            if arm > 0.75 and math.sin(r * 3 + th * 5) > 0.92:
                cv.add(x, y, (255, 90, 170), 0.8 * disk * 2)          # pink star-forming knots
            cv.add(x, y, (255, 230, 170), math.exp(-r * r / 5) * 1.4)  # bright core
    return cv.image()


# ------------------------------------------------------------------ 9 Alien aurora
HILLS = [24 + 2.5 * math.sin(x * 0.45) + 1.5 * math.sin(x * 1.3 + 1) for x in range(W)]


def aurora(t, T=64):
    ph = t / T
    a = TAU * ph
    cv = Canvas()
    for y in range(H):
        for x in range(W):
            cv.set(x, y, lerp((2, 2, 14), (10, 40, 45), (y / H) ** 2.5))
    draw_stars(cv, starfield(9, 26), ph)
    for mx, my, mr, mc in ((24, 5, 3.2, (230, 200, 170)), (8, 9, 1.6, (170, 210, 240))):  # two moons
        for y in range(int(my - mr - 1), int(my + mr + 2)):
            for x in range(int(mx - mr - 1), int(mx + mr + 2)):
                d = math.hypot(x - mx, y - my)
                if d <= mr:
                    cv.set(x, y, tuple(c * (0.55 + 0.45 * ((mx - x) / mr * 0.5 + 0.5)) for c in mc))
                elif d < mr + 1.5:
                    cv.add(x, y, mc, 0.15)
    for x in range(W):
        yc = 10 + 3 * math.sin(x * 0.22 + a) + 1.5 * math.sin(x * 0.5 - 2 * a)
        rays = 0.55 + 0.45 * math.sin(x * 0.9 + 3 * a) * math.sin(x * 0.37 - a)
        for y in range(H):
            if y >= HILLS[x]:
                break
            off = y - yc
            k = math.exp(-(off / 4.0) ** 2) if off > 0 else math.exp(-(off / 7.0) ** 2)
            col = ramp([(0, (200, 60, 255)), (0.6, (60, 255, 140)), (1, (180, 255, 120))], (off + 8) / 12)
            cv.add(x, y, col, k * rays * 1.1)
    for x in range(W):                                         # silhouette hills
        top = int(round(HILLS[x]))
        for y in range(top, H):
            cv.set(x, y, (0, 0, 0))
        cv.set(x, top, (20, 70, 55))                            # aurora light on the ridge
    return cv.image()


# ------------------------------------------------------------------ 10 Supernova
def supernova(t, T=64):
    ph = t / T
    cv = Canvas((1, 0, 6))
    draw_stars(cv, starfield(10, 26), ph, twinkle=2)
    if ph < 0.3:                                               # star swells and pulses
        k = ph / 0.3
        size = 1.5 + 2.5 * k
        bright = 0.7 + 0.3 * math.sin(TAU * ph * 12) + k
        for y in range(H):
            for x in range(W):
                d = math.hypot(x - CX, y - CY)
                cv.add(x, y, lerp((255, 160, 80), (255, 255, 230), k), math.exp(-(d / size) ** 2) * bright)
    else:
        e = (ph - 0.3) / 0.7                                   # explosion progress 0..1
        flash = math.exp(-e * 18) * 3
        R = 1 + 22 * (1 - (1 - e) ** 2)
        fade = (1 - e) ** 1.2
        for y in range(H):
            for x in range(W):
                d = math.hypot(x - CX, y - CY)
                th = math.atan2(y - CY, x - CX)
                fil = 0.55 + 0.45 * math.sin(9 * th + 3 * math.sin(4 * th) + d * 0.5)
                shell = math.exp(-((d - R) / 1.6) ** 2) * fil * fade * 1.8
                col = ramp([(0, (255, 255, 255)), (0.3, (120, 220, 255)), (0.6, (230, 80, 220)), (1, (255, 120, 40))],
                           e + (d / 30))
                cv.add(x, y, col, shell)
                inner = math.exp(-((d - R * 0.6) / 3.0) ** 2) * fade * 0.35
                cv.add(x, y, (255, 120, 60), inner)
                cv.add(x, y, (255, 255, 255), flash * math.exp(-d * d / 60))
        rem = math.exp(-((ph - 0.3) * 40)) + 0.8 * (0.5 + 0.5 * math.sin(TAU * ph * 16))   # pulsar remnant
        cv.add(CX, CY, (180, 220, 255), rem)
    return cv.image()


# ------------------------------------------------------------------ sequence
def scenes():
    """[(name, frames, frame_ms), ...] in playlist order."""
    def run(fn, T, ms):
        return [fn(t, T) for t in range(T)], ms
    seq = [
        ("earthrise", *run(earthrise, 64, 90)),
        ("launch", *run(launch, 48, 70)),
        ("warp", *run(warp, 40, 60)),
        ("nebula", *run(nebula, 64, 90)),
        ("ringed planet", [space.frame(t) for t in range(space.T)], space.FRAME_MS),
        ("asteroids", *run(asteroids, 64, 70)),
        ("black hole", [blackhole.frame(t) for t in range(blackhole.T)], blackhole.FRAME_MS),
        ("galaxy", *run(galaxy, 64, 80)),
        ("aurora", *run(aurora, 64, 90)),
        ("supernova", *run(supernova, 64, 70)),
    ]
    return seq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-dir")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--first-slot", type=int, default=1)
    ap.add_argument("--colors", type=int, default=128)
    a = ap.parse_args()
    seq = scenes()
    if a.preview_dir:
        os.makedirs(a.preview_dir, exist_ok=True)
        allf, alld = [], []
        for i, (name, frames, ms) in enumerate(seq, a.first_slot):
            big = [f.resize((W * 8, H * 8), Image.Resampling.NEAREST) for f in frames]
            big[0].save(os.path.join(a.preview_dir, f"{i:02d}_{name.replace(' ', '_')}.gif"),
                        save_all=True, append_images=big[1:], duration=ms, loop=0)
            allf += big
            alld += [ms] * len(big)
        allf[0].save(os.path.join(a.preview_dir, "voyage_all.gif"), save_all=True,
                     append_images=allf[1:], duration=alld, loop=0)
    if not a.no_send:
        async def send():
            async with Panel(os.environ.get("LEDMATRIX_ADDR", "AA:BB:CC:DD:EE:FF")) as p:
                names = {a.first_slot + i: s[0] for i, s in enumerate(seq)}
                await p.store_sequence([(f, ms) for _, f, ms in seq], a.first_slot, colors=a.colors,
                                       progress=lambda s, n: print(f"slot {s:2d} {names[s]:<14} {n / 1024:5.1f} KB stored",
                                                                   flush=True))
        asyncio.run(send())


if __name__ == "__main__":
    main()
