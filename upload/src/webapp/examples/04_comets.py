# Comets: a few coloured comets with fading tails, each at its own speed
n = getLEDCount()
pixels = [(0, 0, 0)] * n
# each comet: [position, speed in LEDs per frame, colour]
comets = [[random.uniform(0, n), random.choice([-1, 1]) * random.uniform(0.3, 1.0), random.choice([RED, GREEN, BLUE, YELLOW, MAGENTA])]
          for _ in range(3)]

for frame in range(900):
    pixels = [(r * 0.8, g * 0.8, b * 0.8) for r, g, b in pixels]  # tails fade
    for comet in comets:
        comet[0] = (comet[0] + comet[1]) % n
        r, g, b, _ = comet[2]
        pixels[int(comet[0])] = (r, g, b)
    setLEDs([(r, g, b, 100) for r, g, b in pixels])
    sleep(1 / 30)
