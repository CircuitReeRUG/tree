import inspect
import time
from . import leds

SIZE = leds.SIZE
current_leds = [(0, 0, 0, 0)] * SIZE 

def getLEDCount():
    return SIZE
    
def _clamp(v, hi):
    return max(0, min(hi, int(v)))

def setLEDs(new_leds):
    global current_leds
    if len(new_leds) != SIZE:
        raise ValueError(f"setLEDs needs exactly {SIZE} LEDs, got {len(new_leds)}")

    payload = bytearray()
    for i, led in enumerate(new_leds):
        try:
            r, g, b, l = led
            # Floats are fine (int() them); out-of-range values are clamped
            # rather than blowing up deep inside bytearray/neopixel.
            payload += bytes((_clamp(r, 255), _clamp(g, 255), _clamp(b, 255), _clamp(l, 100)))
        except (TypeError, ValueError):
            raise ValueError(f"LED {i} must be (R, G, B, L) numbers, got {led!r}") from None
    current_leds = list(new_leds)
    leds.set_framebuf(bytes(payload))
    return True

def clearLEDs():
    setLEDs([(0, 0, 0, 0)] * SIZE)

def sleep(seconds):
    if seconds > 10:
        raise ValueError("sleep max 10s")
    time.sleep(seconds)

def get_exposed_functions():
    current_module = inspect.getmembers(inspect.getmodule(inspect.currentframe()))
    exposed = {}
    
    for name, obj in current_module:
        if callable(obj) and not name.startswith('_') and name != 'get_exposed_functions':
            exposed[name] = obj
    
    return exposed