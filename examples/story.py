""""First Contact": one continuous 64-second story told across panel slots 1-10.

The whole story is a single function of time, rendered at 10 fps and cut into
ten 6.4-second chapters (64 frames each). The panel repeats a slot until at
least ~5 s have passed, so 6.4 s chapters play exactly once and each slot picks
up where the previous one stopped. The last frame leads back into the first.

    1 Home        2 Liftoff    3 Leaving Earth   4 Warp       5 Asteroids
    6 Arrival     7 Landing    8 Contact         9 Farewell  10 Homecoming

Usage:
    python examples/story.py                        # store slots 1-10
    python examples/story.py --preview story.gif --no-send
"""
import argparse
import asyncio
import math
import os
import random

from PIL import Image

from ledmatrix import Panel

W = H = 32
FPS = 10
CHAPTER = 6.4                      # seconds per slot (> the panel's ~5 s minimum)
CHAPTERS = 10
TOTAL = CHAPTER * CHAPTERS
FRAME_MS = 1000 // FPS
TAU = 2 * math.pi


# ------------------------------------------------------------------ helpers
def clamp01(v):
    return max(0.0, min(1.0, v))


def sm(a, b, x):
    """Smoothstep from 0 at a to 1 at b."""
    t = clamp01((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    if isinstance(a, tuple):
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(len(a)))
    return a + (b - a) * t


def ramp(stops, t):
    t = clamp01(t)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            return lerp(c0, c1, (t - p0) / max(p1 - p0, 1e-6))
    return stops[-1][1]


def chap(g, n):
    """Progress 0..1 through chapter n (1-based)."""
    return clamp01((g - (n - 1) * CHAPTER) / CHAPTER)


class Canvas:
    def __init__(self):
        self.px = [[[0.0, 0.0, 0.0] for _ in range(W)] for _ in range(H)]

    def add(self, x, y, col, a=1.0):
        x, y = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
        if 0 <= x < W and 0 <= y < H and a > 0:
            p = self.px[y][x]
            for i in range(3):
                p[i] += col[i] * a

    def set(self, x, y, col, a=1.0):
        x, y = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
        if 0 <= x < W and 0 <= y < H and a > 0:
            p = self.px[y][x]
            a = min(1.0, a)
            for i in range(3):
                p[i] += (col[i] - p[i]) * a

    def image(self):
        img = Image.new("RGB", (W, H))
        img.putdata([tuple(max(0, min(255, int(v))) for v in self.px[y][x]) for y in range(H) for x in range(W)])
        return img


DIGITS = {  # 3x5 font
    "1": [".#.", "##.", ".#.", ".#.", "###"],
    "2": ["##.", "..#", ".#.", "#..", "###"],
    "3": ["##.", "..#", ".#.", "..#", "##."],
}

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

ALIEN = [  # two arm poses
    [".#...#.", "..#.#..", ".#####.", "##O.O##", ".#####.", ".#...#.", "##...##"],
    [".#...#.", "..#.#..", ".#####.", "#.O.O.#", "#######", ".#...#.", "##...##"],
]
HEART = [".#.#.", "#####", "#####", ".###.", "..#.."]

STARS = [(random.Random(i).uniform(0, W), random.Random(i + 500).uniform(0, H),
          random.Random(i + 900).random(), random.Random(i + 1300).choice((0.5, 0.75, 1.0))) for i in range(36)]


# ------------------------------------------------------------------ the timeline
def thrust(g):
    """Rocket engine 0..1."""
    if g < 5.6:
        return 0.0
    if g < 6.4:
        return 0.35 * sm(5.6, 6.2, g)                              # ignition on the pad
    if g < 38.4 + 0.47 * CHAPTER:
        if g < 8.0:
            return 0.35 + 0.65 * sm(6.4, 7.4, g)                    # throttle up after ignition
        return 1.0 if g < 32 else 0.7                               # cruise / braking
    if g < 51.2 + 0.18 * CHAPTER:
        return 0.0                                                  # on the alien planet
    if g < 57.6 + 0.72 * CHAPTER:
        return 0.4 + 0.6 * sm(51.2 + 0.18 * CHAPTER, 51.2 + 0.3 * CHAPTER, g)
    return 0.0


def star_speed(g):
    """Downward star speed in px/s (0 on the ground)."""
    if g < 8.0:
        return 0.0
    if g < 12.8:
        return 18 * sm(8.0, 11.0, g)
    if g < 19.2:
        return 18.0
    if g < 25.6:                                                    # warp
        return 18 + 230 * math.sin(math.pi * chap(g, 4)) ** 2
    if g < 32.0:
        return 14 + 4 * (1 - chap(g, 5))
    if g < 38.4:
        return lerp(14, 3, chap(g, 6))
    if g < 44.8:
        return 3 * (1 - sm(0, 0.45, chap(g, 7)))
    if g < 51.2:
        return 0.0
    if g < 57.6:
        return 18 * sm(0.45, 0.9, chap(g, 9))
    return 18 * (1 - sm(0.15, 0.5, chap(g, 10)))


def rocket_pos(g):
    """Top-left of the rocket sprite."""
    x, y = 13, 9
    if g < 6.4:
        y = 15
    elif g < 12.8:
        y = lerp(15, 9, sm(6.6, 8.4, g))
    elif 19.2 <= g < 25.6:                                          # warp shake
        s = math.sin(math.pi * chap(g, 4)) ** 4
        x += round(s * math.sin(g * 47))
    elif 25.6 <= g < 32.0:                                          # dodge the asteroids
        u = chap(g, 5)
        x += round(6 * math.sin(TAU * u * 1.5) * math.sin(math.pi * u))
    elif 38.4 <= g < 51.2:
        y = lerp(9, 12, sm(0, 0.45, chap(g, 7))) if g < 44.8 else 12
    elif 51.2 <= g < 57.6:
        y = lerp(12, 9, sm(0.25, 0.45, chap(g, 9)))
    elif g >= 57.6:
        y = lerp(9, 15, sm(0.45, 0.7, chap(g, 10)))
    return x, round(y)


def home_ground(g):
    """y of the home horizon (26 = rocket on the pad), None when far away."""
    if g < 8.0:
        return 26.0
    if g < 12.8:
        return 26 + 0.5 * 5 * (g - 8.0) ** 2
    if g >= 57.6:
        u = chap(g, 10)
        if u >= 0.45:
            return lerp(29.7, 26, sm(0.45, 0.68, u))
    return None


def alien_ground(g):
    if 38.4 <= g < 44.8:
        return lerp(29.7, 22, sm(0, 0.45, chap(g, 7)))
    if 44.8 <= g < 51.2:
        return 22.0
    if 51.2 <= g < 57.6:
        u = chap(g, 9)
        return 22 + 0.5 * 90 * max(0.0, u - 0.4) ** 2 * 6.4 ** 2 / 2
    return None


def globe(g):
    """(kind, radius, y_top, ground_blend) for a planet seen from space."""
    if 12.8 <= g < 19.2:
        u = chap(g, 3)
        return "earth", 48 - 40 * u, 34 - 16 * math.sin(math.pi * u), 0.0
    if 32.0 <= g < 38.4:
        u = chap(g, 6)
        return "alien", 6 + 134 * u ** 2.2, 34 - 14 * math.sin(math.pi * u * 0.9), 0.0
    if 38.4 <= g < 44.8:
        u = chap(g, 7)
        return "alien", 140 + 3000 * u, alien_ground(g), sm(0.0, 0.3, u)
    if g >= 57.6:
        u = chap(g, 10)
        r = 6 + 134 * sm(0, 0.45, u) ** 2.2
        y = 34 - 14 * math.sin(math.pi * min(u / 0.45, 1) * 0.9) if u < 0.45 else home_ground(g)
        return "earth", r if u < 0.45 else 140 + 3000 * (u - 0.45), y, sm(0.4, 0.62, u)
    return None


# ------------------------------------------------------------------ drawing
def draw_sky(cv, g):
    home = 1 - sm(9, 12, g) if g < 12.8 else sm(0.4, 0.68, chap(g, 10)) if g >= 57.6 else 0.0
    alien = 0.0
    if 38.4 <= g < 44.8:
        alien = sm(0.0, 0.4, chap(g, 7))
    elif 44.8 <= g < 51.2:
        alien = 1.0
    elif 51.2 <= g < 57.6:
        alien = 1 - sm(0.5, 0.85, chap(g, 9))
    for y in range(H):
        space = (1, 1, 6)
        hs = lerp((4, 8, 30), (20, 35, 80), (y / H) ** 1.5)
        al = lerp((40, 10, 70), (220, 110, 160), (y / H) ** 1.8)
        col = lerp(lerp(space, hs, home), al, alien)
        for x in range(W):
            cv.set(x, y, col)
    return home, alien


def draw_stars(cv, g, offset, speed, vis):
    streak = speed * 0.05
    warmth = clamp01((speed - 40) / 150)
    for sx, sy, p, b in STARS:
        y = (sy + offset) % H
        k = b * vis * (0.5 + 0.5 * math.sin(TAU * (g * 26 / TOTAL + p)))   # whole cycles per story
        if streak < 1:
            cv.add(sx, y, (200, 210, 255), k + 0.2 * vis * b)
        else:
            col = lerp((180, 200, 255), (255, 255, 255), warmth)
            n = int(streak) + 1
            for i in range(n):
                cv.add(sx, y - i, col, b * vis * (1 - i / (n + 1)) * 0.9)


def draw_moons(cv, home, alien):
    if home > 0:
        for y in range(1, 8):
            for x in range(1, 8):
                d = math.hypot(x - 4, y - 4)
                if d <= 2.6 and math.hypot(x - 5.2, y - 3.2) > 2.2:
                    cv.set(x, y, (240, 230, 190), home)                  # crescent
    if alien > 0:
        for mx, my, r, c in ((24, 5, 3.0, (255, 220, 200)), (7, 8, 1.6, (170, 230, 255))):
            for y in range(int(my - r - 1), int(my + r + 2)):
                for x in range(int(mx - r - 1), int(mx + r + 2)):
                    if math.hypot(x - mx, y - my) <= r:
                        cv.set(x, y, c, alien * (0.6 + 0.4 * ((mx - x) / r * 0.5 + 0.5)))


def draw_globe(cv, g):
    gl = globe(g)
    if not gl:
        return
    kind, r, ytop, blend = gl
    cy = ytop + r
    glow = (60, 140, 255) if kind == "earth" else (230, 120, 255)
    for y in range(max(0, int(ytop) - 3), H):
        for x in range(W):
            dx, dy = (x - 15.5) / r, (y - cy) / r
            rr = dx * dx + dy * dy
            d = math.sqrt(rr) * r
            if rr <= 1:
                dz = math.sqrt(1 - rr)
                lon = math.atan2(dx, dz) + TAU * g / TOTAL
                if kind == "earth":
                    land = math.sin(3 * lon + 2 * math.sin(dy * 6)) + 0.6 * math.sin(5 * lon - dy * 9) > 0.6
                    base = (40, 110, 40) if land else (15, 55, 150)
                    if math.sin(5 * lon + 1.3) * math.sin(dy * 11 + 2 * math.sin(3 * lon)) > 0.45:
                        base = (220, 230, 240)
                    glow = (60, 140, 255)
                else:
                    band = math.sin(dy * 14 + math.sin(lon * 3) * 1.5)
                    base = lerp((60, 170, 160), (150, 70, 190), 0.5 + 0.5 * band)
                    glow = (230, 120, 255)
                light = 0.25 + 0.75 * clamp01(-dx * 0.6 - dy * 0.5 + dz * 0.6)
                col = tuple(c * light for c in base)
                cv.set(x, y, col, 1 - blend)
                cv.add(x, y, glow, (1 - dz) * 0.6 * (1 - blend))
            elif d < r + 2.5:
                cv.add(x, y, glow, (1 - (d - r) / 2.5) * 0.7 * (1 - blend))


HOUSE = ["..##..", ".####.", "######", "#Y##Y#", "#Y##Y#", "######"]


def draw_home_ground(cv, g, gy, a):
    if gy is None or gy > H + 8 or a <= 0:
        return
    for x in range(W):
        top = gy + 1.2 * math.sin(x * 0.25)
        for y in range(int(math.floor(top)), H):
            cv.set(x, y, lerp((15, 45, 20), (5, 20, 10), clamp01((y - top) / 6)), a)
    for ry, row in enumerate(HOUSE):                                    # house with lit windows
        for rx, ch in enumerate(row):
            if ch != ".":
                lit = 0.75 + 0.25 * math.sin(TAU * g / 3.2 + rx)
                cv.set(1 + rx, gy - 6 + ry, (255, 200, 80) if ch == "Y" else (70, 50, 60), a * (lit if ch == "Y" else 1))
    for y in range(int(gy - 9), int(gy)):                               # tree
        cv.set(28, y, (60, 35, 20), a)
    for dy in range(-3, 2):
        for dx in range(-2, 3):
            if abs(dx) + abs(dy) <= 3:
                cv.set(28 + dx, gy - 10 + dy, (20, 70, 30), a)
    for x in range(10, 23):                                             # launch pad and tower
        cv.set(x, gy - 1, (110, 110, 120), a)
    for y in range(int(gy - 12), int(gy - 1)):
        cv.set(22, y, (140, 90, 60), a)
        if y % 2 == 0:
            cv.set(21, y, (100, 70, 50), a)
    if g < 6.4:                                                          # pad lights blink
        on = (g * 2) % 1 < 0.5
        cv.set(10, gy - 2, (255, 40, 40) if on else (60, 10, 10), a)
        cv.set(22, gy - 13, (255, 40, 40) if not on else (60, 10, 10), a)


CRYSTALS = [(4, 6, (190, 80, 255)), (9, 3, (120, 220, 255)), (27, 7, (190, 80, 255)), (30, 4, (255, 120, 200))]


def draw_alien_ground(cv, g, gy, a):
    if gy is None or gy > H + 8 or a <= 0:
        return
    for x in range(W):
        top = gy + 0.8 * math.sin(x * 0.6 + 1)
        for y in range(int(math.floor(top)), H):
            cv.set(x, y, lerp((40, 120, 110), (15, 50, 60), clamp01((y - top) / 6)), a)
    for cx, h, col in CRYSTALS:
        for i in range(h):
            w = 1 if i < h - 2 else 0
            for dx in range(-w, w + 1):
                shine = 1.0 if dx <= 0 else 0.6
                cv.set(cx + dx, gy - h + i, tuple(c * shine for c in col), a)


def draw_alien(cv, g, gy):
    if gy is None:
        return
    if 44.8 <= g < 51.2:
        u = chap(g, 8)
        if u < 0.1:
            return
        peek = sm(0.1, 0.25, u)
        x = lerp(27, 21, sm(0.3, 0.55, u))
        hop = abs(math.sin(TAU * 2 * (u - 0.3))) * 3 if 0.3 < u < 0.55 else 0
        y = gy - 7 + (1 - peek) * 7 - hop
        wave = int(g * 4) % 2 if u > 0.55 else 0
    elif 51.2 <= g < 57.6:
        x, y, wave = 21, gy - 7, int(g * 4) % 2
    else:
        return
    for ry, row in enumerate(ALIEN[wave]):
        for rx, ch in enumerate(row):
            if ch == "#":
                cv.set(x - 3 + rx, y + ry, (90, 230, 90))
            elif ch == "O":
                cv.set(x - 3 + rx, y + ry, (255, 255, 255))
    if 44.8 <= g < 51.2:                                                 # the heart
        u = chap(g, 8)
        if 0.6 < u < 0.97:
            k = sm(0.6, 0.68, u) * (1 - sm(0.88, 0.97, u))
            hy = gy - 10 - (u - 0.6) * 14
            for ry, row in enumerate(HEART):
                for rx, ch in enumerate(row):
                    if ch == "#":
                        cv.set(16 + rx, hy + ry, (255, 80, 140), k)


ROCKS = []
for i in range(8):
    r = random.Random(i * 31 + 7)
    t_pass = 25.6 + 0.6 + i * 0.7                                        # when the rock passes the rocket
    ROCKS.append((t_pass, r.uniform(1.6, 3.4), r.random() * TAU, r.choice((-1, 1)), r.uniform(7.5, 11)))


def draw_asteroids(cv, g):
    if not 25.6 <= g < 33.5:
        return
    for t_pass, size, rot0, side, gap in ROCKS:
        speed = 16
        y = 14 + (g - t_pass) * speed
        if y < -6 or y > H + 6:
            continue
        rx, _ = rocket_pos(t_pass)
        x = rx + 3 + side * gap
        rot = rot0 + g * 2
        for yy in range(int(y - size - 2), int(y + size + 3)):
            for xx in range(int(x - size - 2), int(x + size + 3)):
                dx, dy = xx - x, yy - y
                th = math.atan2(dy, dx)
                edge = size * (1 + 0.25 * math.sin(3 * th + rot))
                if math.hypot(dx, dy) <= edge:
                    light = 0.3 + 0.7 * clamp01((-dx - dy) / (edge * 1.4) + 0.5)
                    cv.set(xx, yy, (150 * light, 120 * light, 95 * light))


def puffs(cv, g, t0, t1, bx, by, col):
    """Smoke/dust clouds from the rocket's base between t0 and t1."""
    for k in range(14):
        born = t0 + k * (t1 - t0) / 14
        age = g - born
        if age < 0 or age > 1.6:
            continue
        side = -1 if k % 2 else 1
        x = bx + side * (1 + age * 5)
        y = by - age * 1.5
        r = 1 + age * 1.6
        a = (1 - age / 1.6) * 0.7
        for yy in range(int(y - r), int(y + r) + 1):
            for xx in range(int(x - r), int(x + r) + 1):
                if math.hypot(xx - x, yy - y) <= r:
                    cv.set(xx, yy, col, a)


def draw_rocket(cv, g):
    x, y = rocket_pos(g)
    th = thrust(g)
    if th > 0:
        rnd = random.Random(int(g * FPS))
        length = (2 + 7 * th) * (0.85 + 0.3 * rnd.random())
        for i in range(int(length) + 1):
            k = i / max(length, 1)
            col = ramp([(0, (255, 255, 220)), (0.35, (255, 200, 60)), (0.7, (255, 90, 20)), (1, (120, 20, 40))], k)
            half = 1.5 * (1 - 0.6 * k) + rnd.random() * 0.5
            for dx in range(-2, 3):
                if abs(dx) <= half:
                    cv.add(x + 3 + dx, y + 10 + i, col, 1 - 0.7 * k)
    for ry, row in enumerate(ROCKET):
        for rx, ch in enumerate(row):
            if ch in ROCKET_COLS:
                cv.set(x + rx, y + ry, ROCKET_COLS[ch])


def draw_countdown(cv, g):
    for t, d in ((1.6, "3"), (2.8, "2"), (4.0, "1")):
        if t <= g < t + 1.0:
            a = 1 - sm(t + 0.7, t + 1.0, g)
            for ry, row in enumerate(DIGITS[d]):
                for rx, ch in enumerate(row):
                    if ch == "#":
                        cv.set(26 + rx, 2 + ry, (255, 230, 120), a)


# ------------------------------------------------------------------ render
def render_all():
    n = int(round(TOTAL * FPS))
    dt = 1 / FPS
    speeds = [star_speed(i * dt) for i in range(n)]
    total = sum(speeds) * dt
    scale = (round(total / H) * H / total) if total else 1.0                # loop the stars seamlessly
    frames, offset = [], 0.0
    for i in range(n):
        g = i * dt
        cv = Canvas()
        home, alien = draw_sky(cv, g)
        speed = speeds[i] * scale
        vis = 1 - 0.85 * max(home * 0.4, alien)
        draw_stars(cv, g, offset, speed, vis)
        offset += speed * dt
        if 19.2 <= g < 25.6:                                              # warp glow
            s = math.sin(math.pi * chap(g, 4)) ** 2
            for y in range(H):
                for x in range(W):
                    d = math.hypot(x - 15.5, y - 6)
                    cv.add(x, y, (80, 60, 200), math.exp(-d * d / 40) * s * 0.8)
        draw_moons(cv, home, alien)
        draw_globe(cv, g)
        hg = home_ground(g)
        draw_home_ground(cv, g, hg, 1.0 if g < 12.8 else sm(0.4, 0.62, chap(g, 10)))
        ag = alien_ground(g)
        draw_alien_ground(cv, g, ag, 1.0 if g >= 44.8 else sm(0.0, 0.3, chap(g, 7)))
        draw_alien(cv, g, ag)
        draw_asteroids(cv, g)
        rx, ry = rocket_pos(g)
        if hg is not None:
            puffs(cv, g, 5.2, 7.6, rx + 3, hg - 1, (150, 150, 160))           # launch smoke
            if g >= 57.6:
                puffs(cv, g, 57.6 + 0.67 * CHAPTER, 57.6 + 0.7 * CHAPTER, rx + 3, hg - 1, (150, 150, 160))
        if ag is not None:
            puffs(cv, g, 38.4 + 0.38 * CHAPTER, 38.4 + 0.5 * CHAPTER, rx + 3, ag - 1, (200, 150, 180))
            puffs(cv, g, 51.2 + 0.2 * CHAPTER, 51.2 + 0.35 * CHAPTER, rx + 3, ag - 1, (200, 150, 180))
        draw_rocket(cv, g)
        draw_countdown(cv, g)
        if 19.2 <= g < 25.6:                                              # warp flash
            f = math.exp(-((chap(g, 4) - 0.5) / 0.035) ** 2) * 0.8
            for y in range(H):
                for x in range(W):
                    cv.set(x, y, (230, 240, 255), f)
        frames.append(cv.image())
    return frames


def chapters(frames):
    per = len(frames) // CHAPTERS
    return [frames[i * per:(i + 1) * per] for i in range(CHAPTERS)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview")
    ap.add_argument("--no-send", action="store_true")
    ap.add_argument("--colors", type=int, default=96)
    a = ap.parse_args()
    frames = render_all()
    if a.preview:
        big = [f.resize((W * 8, H * 8), Image.Resampling.NEAREST) for f in frames]
        big[0].save(a.preview, save_all=True, append_images=big[1:], duration=FRAME_MS, loop=0)
    if not a.no_send:
        names = ["home", "liftoff", "leaving Earth", "warp", "asteroids",
                 "arrival", "landing", "contact", "farewell", "homecoming"]

        async def send():
            async with Panel(os.environ.get("LEDMATRIX_ADDR", "AA:BB:CC:DD:EE:FF")) as p:
                await p.store_sequence([(c, FRAME_MS) for c in chapters(frames)], 1, colors=a.colors,
                                       progress=lambda s, n: print(f"slot {s:2d} {names[s - 1]:<14} {n / 1024:5.1f} KB",
                                                                   flush=True))
        asyncio.run(send())


if __name__ == "__main__":
    main()
