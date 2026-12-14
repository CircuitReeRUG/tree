# Confetti: random coloured dots popping up and fading away
n = getLEDCount()
pixels = [(0, 0, 0)] * n

for frame in range(900):
    # fade everything a little
    pixels = [(r * 0.92, g * 0.92, b * 0.92) for r, g, b in pixels]
    # and drop a couple of new dots
    for _ in range(random.randint(0, 2)):
        pixels[random.randrange(n)] = random.choice(
            [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)])
    setLEDs([(r, g, b, 100) for r, g, b in pixels])
    sleep(1 / 30)
