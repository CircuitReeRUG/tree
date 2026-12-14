"""What the tree does when nobody's code is running: a random playlist of
effects, each for 20-40 s, with a short fade between them.

Every effect is a class: __init__(n) sets it up, frame(t, dt) returns n
(r, g, b) tuples (0-255 floats are fine) for time t seconds into the effect.
Keep them cheap - this runs at 30 fps on a Pi Zero 2 W.
"""
import colorsys
import math
import os
import random
import sys
import threading
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from runner.exposed import setLEDs, getLEDCount

FPS = 30
FADE = 0.8  # seconds of fade out / fade in between effects
MIN_SECONDS, MAX_SECONDS = 20, 40


def hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (r * 255, g * 255, b * 255)


def add(a, b):
    return (min(255, a[0] + b[0]), min(255, a[1] + b[1]), min(255, a[2] + b[2]))


def scale(c, k):
    return (c[0] * k, c[1] * k, c[2] * k)


class Wave:
    """The original: a slow purple-blue wave."""
    def __init__(self, n):
        self.n = n
        self.color = random.choice([(80, 50, 200), (20, 120, 200), (200, 40, 120)])

    def frame(self, t, dt):
        return [scale(self.color, math.sin(i / self.n * 4 * math.pi + t * 3) * 0.5 + 0.5)
                for i in range(self.n)]


class Rainbow:
    def __init__(self, n):
        self.n = n
        self.speed = random.choice([-1, 1]) * random.uniform(0.1, 0.3)
        self.stretch = random.choice([0.5, 1, 2])

    def frame(self, t, dt):
        return [hsv(i / self.n * self.stretch + t * self.speed) for i in range(self.n)]


class Twinkle:
    """Warm white glow with random sparkles."""
    def __init__(self, n):
        self.n = n
        self.level = [0.0] * n
        self.base = random.choice([(255, 140, 40), (255, 200, 120), (120, 160, 255)])

    def frame(self, t, dt):
        decay = math.exp(-dt * 3)
        for _ in range(random.randint(0, 3)):
            self.level[random.randrange(self.n)] = 1.0
        out = []
        for i in range(self.n):
            self.level[i] *= decay
            out.append(scale(self.base, 0.12 + 0.88 * self.level[i]))
        return out


class Confetti:
    """Random coloured dots popping up and fading."""
    def __init__(self, n):
        self.n = n
        self.px = [(0.0, 0.0, 0.0)] * n

    def frame(self, t, dt):
        decay = math.exp(-dt * 2.5)
        self.px = [scale(c, decay) for c in self.px]
        for _ in range(random.randint(0, 2)):
            i = random.randrange(self.n)
            self.px[i] = hsv(random.random())
        return self.px


class Comets:
    """A few coloured comets with fading tails, at different speeds."""
    def __init__(self, n):
        self.n = n
        self.comets = [[random.uniform(0, n), random.choice([-1, 1]) * random.uniform(8, 30), hsv(random.random())]
                       for _ in range(random.randint(2, 4))]
        self.px = [(0.0, 0.0, 0.0)] * n

    def frame(self, t, dt):
        decay = math.exp(-dt * 6)
        self.px = [scale(c, decay) for c in self.px]
        for c in self.comets:
            c[0] = (c[0] + c[1] * dt) % self.n
            i = int(c[0])
            self.px[i] = add(self.px[i], c[2])
        return self.px


class CandyCane:
    """Red and white stripes sliding along the strip."""
    def __init__(self, n):
        self.n = n
        self.width = random.choice([3, 5, 8])
        self.speed = random.choice([-1, 1]) * random.uniform(4, 12)
        self.colors = random.choice([[(255, 0, 0), (255, 255, 255)],
                                     [(255, 0, 0), (0, 160, 0)],
                                     [(255, 0, 0), (0, 160, 0), (255, 255, 255)]])

    def frame(self, t, dt):
        k = len(self.colors)
        return [self.colors[int((i + t * self.speed) // self.width) % k] for i in range(self.n)]


class Fire:
    """Fire2012-style heat simulation, rising from both ends."""
    def __init__(self, n):
        self.n = n
        self.heat = [0.0] * n
        self.cool = random.uniform(0.04, 0.08)

    @staticmethod
    def color(h):
        h = max(0.0, min(1.0, h))
        if h < 0.33:
            return (h * 3 * 255, 0, 0)
        if h < 0.66:
            return (255, (h - 0.33) * 3 * 200, 0)
        return (255, 200, (h - 0.66) * 3 * 120)

    def frame(self, t, dt):
        n, heat = self.n, self.heat
        for i in range(n):
            heat[i] = max(0.0, heat[i] - random.uniform(0, self.cool))
        half = n // 2
        # heat drifts away from both ends towards the middle
        for i in range(half - 1, 1, -1):
            heat[i] = (heat[i - 1] + heat[i - 2] * 2) / 3
        for i in range(half, n - 2):
            heat[i] = (heat[i + 1] + heat[i + 2] * 2) / 3
        for end in (random.randint(0, 4), n - 1 - random.randint(0, 4)):
            if random.random() < 0.6:
                heat[end] = min(1.0, heat[end] + random.uniform(0.5, 0.9))
        return [self.color(h) for h in heat]


class Breathe:
    """The whole tree slowly breathing, a new colour every breath."""
    def __init__(self, n):
        self.n = n
        self.period = random.uniform(3, 5)
        self.hue = random.random()
        self.cycle = 0

    def frame(self, t, dt):
        cycle = int(t / self.period)
        if cycle != self.cycle:
            self.cycle = cycle
            self.hue = (self.hue + random.uniform(0.2, 0.8)) % 1
        v = (1 - math.cos(t / self.period * 2 * math.pi)) / 2
        return [hsv(self.hue, 1, 0.05 + 0.95 * v)] * self.n


class Scanner:
    """A bouncing eye with a tail (Larson scanner)."""
    def __init__(self, n):
        self.n = n
        self.color = random.choice([(255, 0, 0), (0, 255, 80), (255, 0, 200), (0, 120, 255)])
        self.speed = random.uniform(0.4, 0.8)  # sweeps per second
        self.px = [(0.0, 0.0, 0.0)] * n

    def frame(self, t, dt):
        decay = math.exp(-dt * 8)
        self.px = [scale(c, decay) for c in self.px]
        phase = (t * self.speed) % 2
        pos = phase if phase < 1 else 2 - phase
        self.px[min(self.n - 1, int(pos * self.n))] = self.color
        return self.px


class Wipe:
    """Colour wipes: fill the strip one LED at a time, then the next colour."""
    def __init__(self, n):
        self.n = n
        self.speed = random.uniform(25, 50)  # LEDs per second
        self.colors = [hsv(random.random()) for _ in range(6)]

    def frame(self, t, dt):
        done = t * self.speed
        k = int(done // self.n)
        edge = done % self.n
        new, old = self.colors[k % 6], self.colors[(k - 1) % 6]
        return [new if i < edge else old for i in range(self.n)]


EFFECTS = [Wave, Rainbow, Twinkle, Confetti, Comets, CandyCane, Fire, Breathe, Scanner, Wipe]

idle_running = False
idle_thread = None


def _show(pixels, k):
    """k = overall fade factor 0..1."""
    setLEDs([(r * k, g * k, b * k, 100) for r, g, b in pixels])


def idle_animation():
    n = getLEDCount()
    last = None
    frame_time = 1 / FPS
    while idle_running:
        effect_cls = random.choice([e for e in EFFECTS if e is not last])
        last = effect_cls
        effect = effect_cls(n)
        length = random.uniform(MIN_SECONDS, MAX_SECONDS)
        start = prev = time.monotonic()
        while idle_running:
            now = time.monotonic()
            t = now - start
            if t >= length:
                break
            fade = min(1.0, t / FADE, (length - t) / FADE)
            try:
                _show(effect.frame(t, max(1e-3, now - prev)), max(0.0, fade))
            except Exception as e:  # a broken effect shouldn't kill the idle thread
                print(f"idle effect {effect_cls.__name__} failed: {e}", flush=True)
                break
            prev = now
            time.sleep(max(0.0, frame_time - (time.monotonic() - now)))


def start_idle_animation():
    global idle_running, idle_thread
    if not idle_running:
        idle_running = True
        idle_thread = threading.Thread(target=idle_animation, daemon=True)
        idle_thread.start()


def stop_idle_animation():
    global idle_running
    if idle_running:
        idle_running = False
        if idle_thread:
            idle_thread.join(timeout=1)
