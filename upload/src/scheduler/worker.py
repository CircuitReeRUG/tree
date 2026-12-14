"""The tree itself: pulls jobs from the web app (WEB_URL) and runs them on
the LEDs. Outbound HTTPS only - see webapp/routes/device.py for the API."""
import json
import time
import sys
import os
import queue
import urllib.error
import urllib.request
import resource
import traceback
import multiprocessing
import signal

from idle_animation import start_idle_animation, stop_idle_animation
from callback import DelayedCallback
import status_led

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from runner.main import execute_code

TIMEOUT_SECONDS = int(os.environ.get('JOB_TIMEOUT', 45))
IDLE_DELAY = int(os.environ.get('IDLE_ANIMATION_DELAY', 10))
POLL_SECONDS = 1
# Retry backoff cap. Keep it well under the web app's DEVICE_OFFLINE_AFTER
# (30 s), or one network blip shows the tree as off long after it's back.
MAX_RETRY_SECONDS = 5
CANCEL_CHECK_SECONDS = 2
WEB_URL = os.environ.get('WEB_URL', 'https://tree.cartof.io').rstrip('/')
DEVICE_TOKEN = os.environ.get('DEVICE_TOKEN', '')
# Extra address space a job may use on top of what the forked worker already
# maps. The Zero 2 W has 512 MB in total, shared with Flask and the GPU.
JOB_MEMORY_MB = int(os.environ.get('JOB_MEMORY_MB', 150))

idle_starter = DelayedCallback(IDLE_DELAY, start_idle_animation)


class ApiError(Exception):
    pass


def api(path, payload=None, timeout=15):
    req = urllib.request.Request(
        f"{WEB_URL}/device/{path}", method='POST',
        data=json.dumps(payload or {}).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {DEVICE_TOKEN}',
                 'User-Agent': 'circuitree-device'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ApiError(f"{path}: {e}") from e


def until_ok(fn, what):
    """Retry a call to the web app until it works (network down, web app
    restarting...), backing off up to MAX_RETRY_SECONDS."""
    delay = 1
    while True:
        try:
            return fn()
        except ApiError as e:
            print(f"{what} failed ({e}); retrying in {delay}s", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, MAX_RETRY_SECONDS)


def limit_memory():
    with open('/proc/self/status') as f:
        vm_kb = next(int(l.split()[1]) for l in f if l.startswith('VmSize:'))
    cap = vm_kb * 1024 + JOB_MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))


def execute_code_wrapper(code, result_queue):
    """Runs in the forked child."""
    signal.signal(signal.SIGTERM, signal.SIG_DFL)  # terminate() must kill the job outright
    try:
        limit_memory()
        output, ok = execute_code(code)
        result_queue.put((output, ok))
    except Exception as e:
        result_queue.put((f"Error: {e}", False))


def run_job(job):
    result_queue = multiprocessing.Queue()
    process = multiprocessing.Process(target=execute_code_wrapper, args=(job['code'], result_queue))
    process.start()

    # Read the result BEFORE joining: a child that put() more than a pipe's
    # worth of output cannot exit until somebody drains the queue, so
    # join-then-get deadlocks and reports a bogus timeout.
    output, ok, cancelled = None, False, False
    deadline = time.monotonic() + TIMEOUT_SECONDS
    next_check = time.monotonic() + CANCEL_CHECK_SECONDS
    while time.monotonic() < deadline:
        try:
            output, ok = result_queue.get(timeout=min(0.5, max(0.01, deadline - time.monotonic())))
            break
        except queue.Empty:
            pass
        if time.monotonic() >= next_check:
            next_check = time.monotonic() + CANCEL_CHECK_SECONDS
            try:
                if api('status', {'hash': job['hash']}, timeout=3).get('cancel'):
                    cancelled = True
                    break
            except ApiError:
                pass  # can't reach the web app: just keep running the job

    process.join(timeout=0 if cancelled else 2)
    stopped_by_us = process.is_alive()
    if stopped_by_us:
        process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join()

    if cancelled:
        output, ok = "Error: stopped by an admin", False
    elif output is None:
        if not stopped_by_us and process.exitcode is not None and process.exitcode < 0:
            output = f"Error: Job was killed (signal {-process.exitcode}) - out of memory?"
        else:
            output = f"Error: Job exceeded {TIMEOUT_SECONDS} second timeout"
    return output, ok


def worker_iteration():
    job = api('claim')['job']
    if job is None:
        return False

    # Cancel idle animation immediately when we find jobs
    idle_starter.cancel()
    stop_idle_animation()
    print(f"Running: {job['hash']}", flush=True)
    status_led.set_state(status_led.RUNNING)

    try:
        output, ok = run_job(job)
    except Exception:
        output, ok = f"Error: the tree failed to run this job\n\n{traceback.format_exc()}", False
    # Never drop a result: keep retrying until the web app has it.
    until_ok(lambda: api('finish', {'hash': job['hash'], 'output': output, 'ok': ok}), 'reporting result')
    status_led.set_state(status_led.IDLE)

    idle_starter.poke()  # cancelled again at once if the next claim finds work
    return True


def worker_loop():
    if not DEVICE_TOKEN:
        sys.exit("DEVICE_TOKEN is not set (put it in the .env next to compose.yml)")
    print(f"Tree device starting, web app: {WEB_URL}", flush=True)
    # docker stop sends SIGTERM: exit cleanly so atexit turns the LED off
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    status_led.start()
    idle_starter.poke()
    until_ok(lambda: api('hello'), 'hello')
    print("Connected, waiting for jobs", flush=True)
    status_led.set_state(status_led.IDLE)

    delay = POLL_SECONDS
    while True:
        try:
            if worker_iteration():
                delay = POLL_SECONDS
                continue  # straight on to the next queued job
            delay = POLL_SECONDS
            status_led.set_state(status_led.IDLE)
        except ApiError as e:
            # Web app unreachable: keep the idle animation going, back off.
            print(f"poll failed: {e}", flush=True)
            status_led.set_state(status_led.OFFLINE)
            delay = min(delay * 2, MAX_RETRY_SECONDS)
        except Exception:
            # Never let one bad job kill the worker.
            traceback.print_exc()
            status_led.set_state(status_led.IDLE)
            idle_starter.poke()
        time.sleep(delay)


if __name__ == "__main__":
    worker_loop()
