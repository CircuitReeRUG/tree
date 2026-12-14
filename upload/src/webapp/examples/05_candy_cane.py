# Candy cane: red and white stripes sliding along the strip
n = getLEDCount()
stripe = 5  # LEDs per stripe

for frame in range(900):
    shift = frame // 3  # move one LED every 3 frames
    leds = []
    for i in range(n):
        if ((i + shift) // stripe) % 2 == 0:
            leds.append(RED)
        else:
            leds.append(WHITE)
    setLEDs(leds)
    sleep(1 / 30)
