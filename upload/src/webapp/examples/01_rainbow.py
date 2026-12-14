# Rainbow: every colour at once, sliding along the strip
n = getLEDCount()

def hue(h):
    # h from 0 to 1 -> (r, g, b) on the colour wheel
    h = (h % 1) * 6
    x = 255 * (1 - abs(h % 2 - 1))
    return [(255, x, 0), (x, 255, 0), (0, 255, x), (0, x, 255), (x, 0, 255), (255, 0, x)][int(h)]

for frame in range(900):  # 30 s at 30 fps
    leds = []
    for i in range(n):
        r, g, b = hue(i / n + frame / 450)
        leds.append((r, g, b, 100))
    setLEDs(leds)
    sleep(0.015)  # drawing takes ~18 ms on the Pi, so ~30 fps total
