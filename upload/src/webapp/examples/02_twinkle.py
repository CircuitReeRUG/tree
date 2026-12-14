# Twinkle: warm white glow with random sparkles
n = getLEDCount()
glow = [0.0] * n  # how bright each sparkle still is, 0 to 1

for frame in range(900):
    # a few new sparkles each frame
    for _ in range(random.randint(0, 1)):
        glow[random.randrange(n)] = 1.0
    leds = []
    for i in range(n):
        glow[i] = glow[i] * 0.95  # sparkles fade out
        k = 0.12 + 0.88 * glow[i]
        leds.append((255 * k, 140 * k, 40 * k, 100))
    setLEDs(leds)
    sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
