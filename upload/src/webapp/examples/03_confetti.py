# Confetti: random coloured dots popping up and fading away
n = getLEDCount()
pixels = [(0, 0, 0)] * n

for frame in range(900):
    # fade everything a little
    pixels = [(r * 0.96, g * 0.96, b * 0.96) for r, g, b in pixels]
    # and drop a couple of new dots
    if random.random() < 0.4:
        pixels[random.randrange(n)] = random.choice(
            [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)])
    setLEDs([(r, g, b, 100) for r, g, b in pixels])
    sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
