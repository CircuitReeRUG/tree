import time
import sys
import os
import json
import queue
import resource
import traceback
import multiprocessing

from idle_animation import start_idle_animation, stop_idle_animation
from callback import DelayedCallback

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from runner.main import execute_code

JOB_DIR = "jobs"
LOG_DIR = "logs"
ARCHIVE_DIR = "archive"
METADATA_FILE = "metadata.json"
STATS_FILE = "stats.json"
TIMEOUT_SECONDS = int(os.environ.get('JOB_TIMEOUT', 45))
IDLE_DELAY = int(os.environ.get('IDLE_ANIMATION_DELAY', 10))
# Extra address space a job may use on top of what the forked worker already
# maps. The Zero 2 W has 512 MB in total, shared with Flask and the GPU.
JOB_MEMORY_MB = int(os.environ.get('JOB_MEMORY_MB', 150))

os.makedirs(JOB_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(ARCHIVE_DIR, exist_ok=True)

idle_starter = DelayedCallback(IDLE_DELAY, start_idle_animation)

def load_metadata():
    try:
        with open(METADATA_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}

def write_json_atomic(path, data):
    # Readers (the web app) must never see a half-written file.
    tmp = f"{path}.tmp"
    with open(tmp, 'w') as f:
        json.dump(data, f)
    os.replace(tmp, path)

def pending_jobs():
    """Queued job files, oldest first (FCFS - the names are random hashes)."""
    jobs = []
    for f in os.listdir(JOB_DIR):
        if f.endswith(".py") and not f.endswith("_working.py"):
            try:
                jobs.append((os.path.getmtime(os.path.join(JOB_DIR, f)), f))
            except FileNotFoundError:
                pass
    return [f for _, f in sorted(jobs)]

def limit_memory():
    with open('/proc/self/status') as f:
        vm_kb = next(int(l.split()[1]) for l in f if l.startswith('VmSize:'))
    cap = vm_kb * 1024 + JOB_MEMORY_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

def cleanup_old_logs():
    log_files = [f for f in os.listdir(LOG_DIR) if f.endswith(".log")]
    if len(log_files) <= 20:
        return
    
    log_files_sorted = sorted(log_files, key=lambda f: os.path.getmtime(os.path.join(LOG_DIR, f)))
    for log_file in log_files_sorted[:len(log_files) - 20]:
        os.remove(os.path.join(LOG_DIR, log_file))
        job_hash = log_file.replace(".log", "")
        archive_path = os.path.join(ARCHIVE_DIR, f"{job_hash}.py")
        if os.path.exists(archive_path):
            os.remove(archive_path)

def execute_code_wrapper(code, result_queue):
    """Wrapper to run execute_code in a separate process"""
    try:
        limit_memory()
        result = execute_code(code)
        result_queue.put(('success', result))
    except Exception as e:
        result_queue.put(('error', str(e)))

def update_stats(success=True):
    """Update stats file with job completion"""
    try:
        with open(STATS_FILE, 'r') as f:
            stats_data = json.load(f)
    except (FileNotFoundError, ValueError):
        stats_data = {'start_time': time.time(), 'total_jobs': 0, 'total_errors': 0}
    
    stats_data['total_jobs'] = stats_data.get('total_jobs', 0) + 1
    if not success:
        stats_data['total_errors'] = stats_data.get('total_errors', 0) + 1
    
    write_json_atomic(STATS_FILE, stats_data)

def run_job(working_path, log_path, archive_path, meta, job_hash):
    with open(working_path, "r") as f:
        code = f.read()
    
    with open(archive_path, 'w') as archive:
        archive.write(code)
    
    with open(log_path, 'w') as log:
        log.write(f"Job: {meta['filename']}\n")
        log.write(f"User: {meta['username']}\n")
        log.write(f"Hash: {job_hash}\n")
        log.write("=" * 50 + "\n\n")
    
    time.sleep(0.5)
    
    # Create a queue for the result
    result_queue = multiprocessing.Queue()
    
    # Start the process
    process = multiprocessing.Process(target=execute_code_wrapper, args=(code, result_queue))
    process.start()
    
    # Read the result BEFORE joining: a child that put() more than a pipe's
    # worth of output cannot exit until somebody drains the queue, so
    # join-then-get deadlocks and reports a bogus timeout.
    try:
        status, result = result_queue.get(timeout=TIMEOUT_SECONDS)
    except queue.Empty:
        status = None

    process.join(timeout=2)
    stopped_by_us = process.is_alive()
    if stopped_by_us:
        process.terminate()
        process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join()

    if status is None:
        if not stopped_by_us and process.exitcode is not None and process.exitcode < 0:
            result = f"Error: Job was killed (signal {-process.exitcode}) - out of memory?"
        else:
            result = f"Error: Job exceeded {TIMEOUT_SECONDS} second timeout"
        update_stats(success=False)
    elif status == 'error':
        result = f"Error: {result}"
        update_stats(success=False)
    else:
        update_stats(success=True)
    
    with open(log_path, 'a') as log_file:
        log_file.write(result)
    
    os.remove(working_path)

def worker_loop():
    print("Worker started")
    idle_starter.poke()
    
    while True:
        try:
            worker_iteration()
        except Exception:
            # Never let one bad job or a transient FS error kill the worker:
            # start.py would keep the container up with nothing running jobs.
            traceback.print_exc()
            idle_starter.poke()
        time.sleep(2)

def worker_iteration():
    metadata = load_metadata()
    job_files = pending_jobs()

    if job_files:
        # Cancel idle animation immediately when we find jobs
        idle_starter.cancel()
        stop_idle_animation()
        
        job_file = job_files[0]
        job_hash = job_file.replace(".py", "")
        meta = metadata.get(job_hash, {"filename": "unknown", "username": "unknown"})
        
        job_path = os.path.join(JOB_DIR, job_file)
        working_path = job_path.replace(".py", "_working.py")
        log_path = os.path.join(LOG_DIR, f"{job_hash}.log")
        archive_path = os.path.join(ARCHIVE_DIR, f"{job_hash}.py")
        
        os.rename(job_path, working_path)
        print(f"Running: {job_hash}")

        try:
            run_job(working_path, log_path, archive_path, meta, job_hash)
        finally:
            # A job stuck as *_working.py would show "running" forever.
            if os.path.exists(working_path):
                os.remove(working_path)
        cleanup_old_logs()

        # Only poke idle animation if queue is empty now
        if not pending_jobs():
            idle_starter.poke()

if __name__ == "__main__":
    worker_loop()
