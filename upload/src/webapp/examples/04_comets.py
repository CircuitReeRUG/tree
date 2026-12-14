# Comets: a few coloured comets with fading tails, each at its own speed
n = getLEDCount()
pixels = [(0, 0, 0)] * n
# each comet: [position, speed in LEDs per frame, colour]
comets = [[random.uniform(0, n), random.choice([-1, 1]) * random.uniform(0.1, 0.35), random.choice([RED, GREEN, BLUE, YELLOW, MAGENTA])]
          for _ in range(3)]

for frame in range(900):
    pixels = [(r * 0.88, g * 0.88, b * 0.88) for r, g, b in pixels]  # tails fade
    for comet in comets:
        comet[0] = (comet[0] + comet[1]) % n
        r, g, b, _ = comet[2]
        pixels[int(comet[0])] = (r, g, b)
    setLEDs([(r, g, b, 100) for r, g, b in pixels])
    sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
