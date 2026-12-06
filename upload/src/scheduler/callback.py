import time
import threading


class DelayedCallback:
    """Calls `callback` once `delay` seconds have passed since the last poke().

    Each poke() pushes the deadline back. cancel() disarms it until the next
    poke(). One timer thread at most; it re-reads the deadline after every
    sleep, so a poke() that lands while it is sleeping is never lost.
    """

    def __init__(self, delay, callback):
        self.delay = delay
        self.callback = callback
        self._lock = threading.Lock()
        self._deadline = None  # None = disarmed
        self._running = False  # guarded by _lock, unlike Thread.is_alive()

    def poke(self):
        with self._lock:
            self._deadline = time.monotonic() + self.delay
            if not self._running:
                self._running = True
                threading.Thread(target=self._wait, daemon=True).start()

    def cancel(self):
        with self._lock:
            self._deadline = None

    def _wait(self):
        while True:
            with self._lock:
                if self._deadline is None:
                    self._running = False
                    return
                remaining = self._deadline - time.monotonic()
                if remaining <= 0:
                    self._deadline = None
                    self._running = False
                    break
            time.sleep(remaining)
        self.callback()
