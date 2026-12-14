# Wave: a slow purple wave rolling along the strip (the tree's old idle animation)
n = getLEDCount()

for frame in range(900):
    leds = []
    for i in range(n):
        wave = math.sin(i / n * 4 * math.pi + frame / 25)  # -1 to 1
        brightness = (wave * 0.5 + 0.5) * 100              # 0 to 100
        leds.append((80, 50, 200, brightness))
    setLEDs(leds)
    sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
