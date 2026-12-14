# Breathe: the whole tree slowly breathing, a new colour every breath
n = getLEDCount()
colours = [RED, ORANGE, YELLOW, GREEN, CYAN, BLUE, PURPLE, MAGENTA]

for breath in range(8):  # 8 breaths of 4 s
    r, g, b, _ = random.choice(colours)
    for frame in range(120):
        k = (1 - math.cos(frame / 120 * 2 * math.pi)) / 2  # 0 -> 1 -> 0
        setLEDs([(r, g, b, 5 + 95 * k)] * n)
        sleep(1 / 30)
