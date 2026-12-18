"""Looping sci-fi scene: ringed planet, orbiting moon, parallax stars, nebula, meteor.

Usage:
    python examples/space.py              # send to the panel
    python examples/space.py --preview out.gif   # also write an upscaled preview
    python examples/space.py --slot 1     # store in slot 1 (survives power loss)
"""
import argparse
import asyncio
import math
import os
import random

from PIL import Image

from ledmatrix import Panel

W = H = 32
T = 64            # frames per loop (all motion is periodic in T -> seamless loop)
FRAME_MS = 70

rng = random.Random(7)


def clamp(v):
    return max(0, min(255, int(v)))


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# --- static background: dark gradient + two nebula clouds -----------------
def nebula():
    blobs = [(6, 8, 9, (70, 10, 90)), (26, 26, 10, (0, 50, 80)), (12, 27, 6, (60, 0, 60))]
    bg = []
    for y in range(H):
        row = []
        for x in range(W):
            c = (2, 2, 10 + y // 4)
            for bx, by, r, col in blobs:
                d = ((x - bx) ** 2 + (y - by) ** 2) / (r * r)
                k = math.exp(-d) * (0.75 + 0.25 * math.sin(x * 0.9 + y * 0.6))
                c = tuple(c[i] + col[i] * k for i in range(3))
            row.append(c)
        bg.append(row)
    return bg


BG = nebula()
# two parallax layers: far stars move 32px per loop, near stars 64px per loop
STARS = [(rng.uniform(0, W), rng.randrange(H), 1, rng.random()) for _ in range(22)] + \
        [(rng.uniform(0, W), rng.randrange(H), 2, rng.random()) for _ in range(8)]

PX, PY, PR = 19.5, 15.5, 7.6          # planet
RING_IN, RING_OUT, TILT = 9.5, 13.0, 0.32
LIGHT = (-0.65, -0.45, 0.62)
ln = math.sqrt(sum(v * v for v in LIGHT))
LIGHT = tuple(v / ln for v in LIGHT)


def ring_pixel(x, y):
    """Return (front?, intensity) if (x, y) lies on the ring, else None."""
    dx, dy = x - PX, y - PY
    # rotate a little so the ring is tilted
    a = -0.35
    rx = dx * math.cos(a) - dy * math.sin(a)
    ry = (dx * math.sin(a) + dy * math.cos(a)) / TILT
    d = math.hypot(rx, ry)
    if RING_IN <= d <= RING_OUT:
        band = 0.6 + 0.4 * math.sin(d * 3.1)
        return ry > 0, band
    return None


def frame(t):
    ph = t / T
    img = [[list(BG[y][x]) for x in range(W)] for y in range(H)]

    def put(x, y, col, alpha=1.0):
        x, y = int(round(x)), int(round(y))
        if 0 <= x < W and 0 <= y < H:
            img[y][x] = list(mix(img[y][x], col, alpha))

    # stars with twinkle and parallax drift
    for sx, sy, layer, p in STARS:
        x = (sx - ph * W * layer) % W
        tw = 0.55 + 0.45 * math.sin(2 * math.pi * (ph * (2 + layer) + p))
        col = (200, 210, 255) if layer == 1 else (255, 240, 200)
        put(x, sy, col, tw * (0.55 if layer == 1 else 1.0))

    # moon orbit (behind the planet in the back half)
    ang = 2 * math.pi * ph
    mx, my = PX + 14 * math.cos(ang), PY + 5.5 * math.sin(ang) - 2 * math.cos(ang) * 0.6
    moon_front = math.sin(ang) > 0

    def draw_moon():
        for oy in range(-1, 2):
            for ox in range(-1, 2):
                if abs(ox) + abs(oy) <= 1:
                    shade = 1.0 if ox <= 0 else 0.55
                    put(mx + ox, my + oy, (190 * shade, 200 * shade, 220 * shade))

    if not moon_front:
        draw_moon()

    # back half of ring
    ring_cache = {}
    for y in range(H):
        for x in range(W):
            r = ring_pixel(x, y)
            ring_cache[(x, y)] = r
            if r and not r[0]:
                put(x, y, (220, 190, 150), 0.55 * r[1])

    # planet with rotating cloud bands and lighting
    for y in range(H):
        for x in range(W):
            dx, dy = (x - PX) / PR, (y - PY) / PR
            rr = dx * dx + dy * dy
            if rr > 1:
                continue
            dz = math.sqrt(1 - rr)
            lam = max(0.0, dx * LIGHT[0] + dy * LIGHT[1] + dz * LIGHT[2])
            lon = math.atan2(dx, dz) + 2 * math.pi * ph
            band = math.sin(dy * 9 + 0.6 * math.sin(lon * 2))
            base = mix((235, 120, 40), (255, 210, 140), 0.5 + 0.5 * band)
            if abs(dy - 0.25) < 0.12 and math.cos(lon - 1.0) > 0.6:   # storm spot
                base = (200, 50, 40)
            k = 0.12 + 0.95 * lam
            rim = 1 - dz
            col = (base[0] * k + 40 * rim, base[1] * k + 10 * rim, base[2] * k + 120 * rim)
            put(x, y, col, 1.0 if rr < 0.85 else 0.85)

    # front half of ring
    for (x, y), r in ring_cache.items():
        if r and r[0]:
            put(x, y, (235, 205, 165), 0.75 * r[1])

    if moon_front:
        draw_moon()

    # meteor streak in the first part of each loop
    if 8 <= t < 24:
        k = (t - 8) / 16
        hx, hy = 2 + k * 18, 2 + k * 9
        for i in range(6):
            put(hx - i * 1.0, hy - i * 0.5, (180, 240, 255), max(0, 1 - i / 6))

    out = Image.new("RGB", (W, H))
    out.putdata([tuple(clamp(v) for v in img[y][x]) for y in range(H) for x in range(W)])
    return out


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
