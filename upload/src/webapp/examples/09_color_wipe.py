# Colour wipe: fill the tree one LED at a time, then do it again in the next colour
n = getLEDCount()
colours = [RED, GREEN, BLUE, YELLOW, MAGENTA, CYAN, WHITE]
leds = [OFF] * n

for colour in colours:
    for i in range(n):
        leds[i] = colour
        setLEDs(leds)
        sleep(0.03)
