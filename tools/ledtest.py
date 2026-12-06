#!/usr/bin/env python3
"""Bring-up test for the tree LEDs. Run with:  sudo python3 tools/ledtest.py [num_leds]
Stop the container first (cd ~/tree && docker compose down) -- only one thing may drive GPIO18.

What you should see, in order (2 s each):
  1. RED     -> if you see GREEN instead, the strip is GRB: change pixel_order in
                upload/src/runner/leds.py from neopixel.RGB to neopixel.GRB
  2. GREEN
  3. BLUE
  4. dim WHITE on every LED -> checks that the data reaches the end of the strip
  5. a chaser running up the strip until Ctrl+C
"""
import sys
import time
import rpi_ws281x as ws

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
# count, GPIO18 (PWM0), 800 kHz, DMA 10, not inverted, brightness 64/255, channel 0
strip = ws.PixelStrip(N, 18, 800000, 10, False, 64, 0, strip_type=ws.WS2811_STRIP_RGB)
strip.begin()

def fill(r, g, b):
    for i in range(N):
        strip.setPixelColor(i, ws.Color(r, g, b))
    strip.show()

try:
    for name, c in [("RED", (255, 0, 0)), ("GREEN", (0, 255, 0)), ("BLUE", (0, 0, 255)), ("dim WHITE", (40, 40, 40))]:
        print(f"Showing {name} (sent as R,G,B = {c})")
        fill(*c)
        time.sleep(2)
    print("Chaser -- Ctrl+C to stop")
    i = 0
    while True:
        fill(0, 0, 0)
        strip.setPixelColor(i % N, ws.Color(255, 255, 255))
        strip.show()
        i += 1
        time.sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    fill(0, 0, 0)
    print("off")
