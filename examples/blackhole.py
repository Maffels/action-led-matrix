"""Looping black hole: swirling accretion disk, lensed back side, photon ring, orbiting stars.

Usage:
    python examples/blackhole.py                   # show now
    python examples/blackhole.py --slot 2          # store in slot 2 (survives power loss)
    python examples/blackhole.py --preview bh.gif --no-send
"""
import argparse
import asyncio
import math
import os
import random

from PIL import Image

from ledmatrix import Panel

W = H = 32
T = 48             # frames per seamless loop
FRAME_MS = 80
SS = 3             # supersampling factor
CX = CY = 15.5
TILT = 0.40        # how flat the disk looks (1 = face-on)
SHADOW = 4.0       # radius of the black "event horizon" shadow
R_IN, R_OUT = 4.6, 15.5

rng = random.Random(42)
STARS = [(rng.uniform(7, 24), rng.uniform(0, 2 * math.pi), rng.random(), rng.choice((1, 1, 2)))
         for _ in range(26)]


def disk_color(r, phi, ph):
    """Colour of the disk at radius r, angle phi, loop phase ph (0..1)."""
    if not R_IN <= r <= R_OUT:
        return None
    x = (r - R_IN) / (R_OUT - R_IN)                       # 0 inner .. 1 outer
    # spiral arms that rotate one full turn per loop -> seamless
    swirl = 0.55 + 0.45 * math.sin(3 * phi + 7.0 / (r * 0.35) - 2 * math.pi * ph * 2)
    doppler = 1.0 + 0.55 * math.cos(phi - math.pi)         # left side approaches: brighter
    fall = (1 - x) ** 1.6
    k = 1.7 * fall * swirl * doppler
    hot = (255, 245, 210)
    warm = (255, 140, 30)
    cool = (150, 20, 10)
    base = tuple(hot[i] + (warm[i] - hot[i]) * min(1, x * 2) for i in range(3)) if x < 0.5 else \
        tuple(warm[i] + (cool[i] - warm[i]) * (x - 0.5) * 2 for i in range(3))
    return tuple(c * k for c in base), k


def sample(px, py, ph):
    dx, dy = px - CX, py - CY
    d = math.hypot(dx, dy)
    col = [3, 1, 10]                                      # deep space
    haze = math.exp(-((d - 11) ** 2) / 30) * 0.5
    col = [col[0] + 25 * haze, col[1] + 5 * haze, col[2] + 40 * haze]

    # disk in its own plane
    u, v = dx, dy / TILT
    r, phi = math.hypot(u, v), math.atan2(v, u)
    disk = disk_color(r, phi, ph)
    behind = v < 0                                        # far half of the disk

    # lensed image of the far side, bent up over the top of the shadow
    if dy < 0 and SHADOW < d < SHADOW + 2.4:
        lr = R_IN + (d - SHADOW) * 2.2
        lphi = math.atan2(-1, dx / max(d, 0.1)) + math.pi / 2 * (dx / max(d, 0.1))
        lc = disk_color(lr, -math.pi / 2 + lphi * 0.6, ph)
        if lc:
            a = 1.3 * (1 - (d - SHADOW) / 2.4)
            col = [col[i] + lc[0][i] * a for i in range(3)]

    if disk and behind and d > SHADOW:
        col = [col[i] + disk[0][i] for i in range(3)]

    # photon ring and shadow
    ring = math.exp(-((d - SHADOW - 0.35) ** 2) / 0.12)
    col = [col[i] + (255, 200, 150)[i] * ring * 0.9 for i in range(3)]
    if d < SHADOW:
        col = [0, 0, 0]

    if disk and not behind:                               # near half passes in front
        col = [col[i] + disk[0][i] for i in range(3)]
    return col


def frame(t):
    ph = t / T
    big = Image.new("RGB", (W * SS, H * SS))
    data = []
    for y in range(H * SS):
        for x in range(W * SS):
            c = sample((x + 0.5) / SS - 0.5, (y + 0.5) / SS - 0.5, ph)
            data.append(tuple(max(0, min(255, int(v))) for v in c))
    big.putdata(data)
    img = big.resize((W, H), Image.Resampling.BOX)
    pix = img.load()
    # stars orbit slowly (one revolution per loop for the inner ones) and are lensed outward
    for R, a0, tw, speed in STARS:
        a = a0 + 2 * math.pi * ph * speed               # whole turns per loop -> seamless
        Rl = R + 18 / R
        x, y = CX + Rl * math.cos(a), CY + Rl * math.sin(a) * 0.85
        xi, yi = int(round(x)), int(round(y))
        if 0 <= xi < W and 0 <= yi < H and math.hypot(x - CX, (y - CY) / TILT) > R_OUT * 0.9:
            b = 0.5 + 0.5 * math.sin(2 * math.pi * (ph * 3 + tw))
            old = pix[xi, yi]
            star = (170 + 80 * b, 190 + 60 * b, 255)
            pix[xi, yi] = tuple(int(min(255, old[i] + star[i] * (0.35 + 0.65 * b))) for i in range(3))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--slot", type=int, default=0, help="1-100 stores it on the panel; 0 = show only")
    a = ap.parse_args()
    frames = [frame(t) for t in range(T)]
    if a.preview:
        big = [f.resize((W * 10, H * 10), Image.Resampling.NEAREST) for f in frames]
        big[0].save(a.preview, save_all=True, append_images=big[1:], duration=FRAME_MS, loop=0)
    if not a.no_send:
        async def send():
            async with Panel(os.environ.get("LEDMATRIX_ADDR", "AA:BB:CC:DD:EE:FF")) as p:
                if a.slot:
                    await p.store_animation(frames, FRAME_MS, slot=a.slot)
                else:
                    await p.show_animation(frames, FRAME_MS)
        asyncio.run(send())


if __name__ == "__main__":
    main()
