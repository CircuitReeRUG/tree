#!/usr/bin/env python3
"""Runs the web app and the worker. If either dies, stops the other and exits
non-zero, so Docker's restart policy brings the whole container back instead
of leaving a site that accepts jobs nobody runs."""
import os
import signal
import subprocess
import sys
import time

processes = []


def stop_all():
    for proc in processes:
        if proc.poll() is None:
            proc.terminate()
    deadline = time.time() + 5
    for proc in processes:
        try:
            proc.wait(timeout=max(0, deadline - time.time()))
        except subprocess.TimeoutExpired:
            proc.kill()


def on_sigterm(signum, frame):
    # We are PID 1 in the container: without a handler `docker stop` waits
    # its full 10 s and then SIGKILLs everything.
    stop_all()
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, on_sigterm)
    print("Starting Chippy Tree services...")

    processes.append(subprocess.Popen(
        ["python", "-m", "flask", "run", "--host=0.0.0.0", "--port=5000"],
        cwd="webapp",
        env={**os.environ, "FLASK_APP": "app.py"},
    ))
    print("Flask server started on http://localhost:5000")

    processes.append(subprocess.Popen(["python", "worker.py"], cwd="scheduler"))
    print("Worker scheduler started")

    try:
        while True:
            for proc in processes:
                if proc.poll() is not None:
                    print(f"{proc.args} exited with {proc.returncode}, restarting container", flush=True)
                    stop_all()
                    sys.exit(1)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down services...")
        stop_all()


if __name__ == "__main__":
    main()
