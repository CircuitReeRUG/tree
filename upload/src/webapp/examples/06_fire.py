# Fire: a little heat simulation, flames rising from both ends
n = getLEDCount()
heat = [0.0] * n
half = n // 2

def flame(h):
    # heat 0..1 -> black, red, orange, yellow
    h = max(0, min(1, h))
    if h < 0.33:
        return (h * 3 * 255, 0, 0)
    if h < 0.66:
        return (255, (h - 0.33) * 3 * 200, 0)
    return (255, 200, (h - 0.66) * 3 * 120)

for frame in range(900):
    # everything cools down a bit
    for i in range(n):
        heat[i] = max(0, heat[i] - random.uniform(0, 0.06))
    # heat drifts from the ends towards the middle
    for i in range(half - 1, 1, -1):
        heat[i] = (heat[i - 1] + heat[i - 2] * 2) / 3
    for i in range(half, n - 2):
        heat[i] = (heat[i + 1] + heat[i + 2] * 2) / 3
    # new sparks at both ends
    for end in [random.randint(0, 4), n - 1 - random.randint(0, 4)]:
        if random.random() < 0.6:
            heat[end] = heat[end] + random.uniform(0.5, 0.9)
    leds = []
    for h in heat:
        r, g, b = flame(h)
        leds.append((r, g, b, 100))
    setLEDs(leds)
    sleep(1 / 30)
