"""Red status LED on the hat (D2, GPIO17 through 330R).

  slow blink  - not connected to the web app (starting up / network down)
  off         - connected, waiting for jobs
  fast blink  - running a job
"""
import atexit
import os
import threading

PIN = int(os.environ.get('STATUS_LED_PIN', 17))

OFFLINE, IDLE, RUNNING = 'offline', 'idle', 'running'
# (on seconds, off seconds); on == 0 means steady off
_PATTERNS = {OFFLINE: (0.5, 0.5), IDLE: (0, 1.0), RUNNING: (0.1, 0.1)}

_state = OFFLINE
_wake = threading.Event()
_gpio = None


def _write(on):
    if _gpio:
        _gpio.output(PIN, _gpio.HIGH if on else _gpio.LOW)


def _loop():
    while True:
        on_s, off_s = _PATTERNS[_state]
        if on_s == 0:
            _write(False)
            _wake.wait()  # steady off: sleep until the state changes
            _wake.clear()
            continue
        _write(True)
        if _wake.wait(on_s):
            _wake.clear()
            continue
        _write(False)
        if _wake.wait(off_s):
            _wake.clear()


def set_state(state):
    global _state
    if state != _state:
        _state = state
        _wake.set()


def _off():
    global _gpio
    _write(False)
    _gpio = None


def start():
    global _gpio
    try:
        import RPi.GPIO as GPIO
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(PIN, GPIO.OUT, initial=GPIO.LOW)
        _gpio = GPIO
    except Exception as e:  # not on a Pi / no GPIO access: run without it
        print(f"status LED disabled: {e}", flush=True)
        return
    atexit.register(_off)
    threading.Thread(target=_loop, daemon=True, name='status-led').start()
