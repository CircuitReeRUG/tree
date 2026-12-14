# Scanner: a red eye bouncing back and forth, with a tail
n = getLEDCount()
pixels = [0.0] * n  # brightness of each LED, 0 to 1
pos, step = 0, 1

for frame in range(900):
    pixels = [p * 0.75 for p in pixels]
    pixels[pos] = 1.0
    pos += step
    if pos == n - 1 or pos == 0:
        step = -step  # bounce at the ends
    setLEDs([(255 * p, 0, 0, 100) for p in pixels])
    sleep(1 / 60)
