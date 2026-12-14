# Breathe: the whole tree slowly breathing, a new colour every breath
n = getLEDCount()
colours = [RED, ORANGE, YELLOW, GREEN, CYAN, BLUE, PURPLE, MAGENTA]

for breath in range(5):  # 5 breaths of 6 s
    r, g, b, _ = random.choice(colours)
    for frame in range(180):
        k = (1 - math.cos(frame / 180 * 2 * math.pi)) / 2  # 0 -> 1 -> 0
        setLEDs([(r, g, b, 5 + 95 * k)] * n)
        sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
