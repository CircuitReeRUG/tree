"""Job queue + history in one SQLite file, shared by the web app and the worker.

Replaces the old jobs/ + logs/ + archive/ folders and metadata.json/stats.json:
ordering (FCFS by id), atomicity and pruning come from the database instead
of from filenames and hand-rolled file writes.

Only the web app opens the database. The tree itself (the Pi) never touches
it: it claims jobs and reports results over the device API
(webapp/routes/device.py), which calls the "device side" functions below.
"""
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager

DB_PATH = os.environ.get(
    'TREE_DB', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'tree.db'))
JOB_TIMEOUT = int(os.environ.get('JOB_TIMEOUT', 45))
# Every device API call is a heartbeat: ~1/s while idle, every 2 s while a job
# runs. Allow for a claim stuck on the DB lock (busy_timeout 10 s), network
# hiccups and the device's capped retry backoff before calling it offline.
DEVICE_OFFLINE_AFTER = int(os.environ.get('DEVICE_OFFLINE_AFTER', 30))
KEEP_FINISHED = int(os.environ.get('KEEP_FINISHED_JOBS', 500))

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    hash         TEXT NOT NULL UNIQUE,
    username     TEXT NOT NULL,
    filename     TEXT NOT NULL,
    code         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    output       TEXT NOT NULL DEFAULT '',
    submitted_at REAL NOT NULL,
    started_at   REAL,
    finished_at  REAL
);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs (status, id);

-- Counters survive pruning of old rows.
CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value REAL NOT NULL
);
"""


@contextmanager
def _db(write=False):
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA busy_timeout = 10000')
        if write:
            # IMMEDIATE takes the write lock up front, so read-then-update
            # (claiming a job, bumping counters) can't interleave.
            conn.execute('BEGIN IMMEDIATE')
            try:
                yield conn
                conn.execute('COMMIT')
            except BaseException:
                conn.execute('ROLLBACK')
                raise
        else:
            yield conn
    finally:
        conn.close()


def init():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    try:
        conn.execute('PRAGMA journal_mode = WAL')
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR IGNORE INTO counters VALUES ('start_time', ?)", (time.time(),))
        conn.execute("INSERT OR IGNORE INTO counters VALUES ('total_jobs', 0)")
        conn.execute("INSERT OR IGNORE INTO counters VALUES ('total_errors', 0)")
        conn.execute("INSERT OR IGNORE INTO counters VALUES ('device_last_seen', 0)")
        conn.execute("INSERT OR IGNORE INTO counters VALUES ('paused', 0)")
        conn.commit()
    finally:
        conn.close()


# --- web app side ------------------------------------------------------------

def submit(username, filename, code):
    """Queue a job and return its hash."""
    for _ in range(5):
        job_hash = secrets.token_hex(4)
        try:
            with _db(write=True) as conn:
                conn.execute(
                    'INSERT INTO jobs (hash, username, filename, code, submitted_at) VALUES (?, ?, ?, ?, ?)',
                    (job_hash, username, filename, code, time.time()))
            return job_hash
        except sqlite3.IntegrityError:  # hash collision, roll again
            continue
    raise RuntimeError('could not allocate a job hash')


def get_job(job_hash):
    with _db() as conn:
        row = conn.execute('SELECT * FROM jobs WHERE hash = ?', (job_hash,)).fetchone()
    return dict(row) if row else None


def queue_position(job_hash):
    """For a pending job: how many jobs run before it, and a rough wait based
    on how long recent jobs took. None if the job isn't pending."""
    with _db() as conn:
        row = conn.execute("SELECT id FROM jobs WHERE hash = ? AND status = 'pending'", (job_hash,)).fetchone()
        if row is None:
            return None
        ahead = conn.execute(
            "SELECT COUNT(*) FROM jobs WHERE status = 'running' OR (status = 'pending' AND id < ?)",
            (row['id'],)).fetchone()[0]
        avg = conn.execute(
            """SELECT AVG(finished_at - started_at) FROM (
                   SELECT finished_at, started_at FROM jobs
                   WHERE status IN ('completed', 'failed') AND started_at IS NOT NULL
                   ORDER BY id DESC LIMIT 20)""").fetchone()[0]
    per_job = avg if avg is not None else JOB_TIMEOUT / 2
    return {'ahead': ahead, 'eta_seconds': round(ahead * per_job)}


def list_jobs(finished_limit=50):
    """Pending and running jobs, plus the most recent finished ones; newest first."""
    with _db() as conn:
        rows = conn.execute(
            """SELECT hash, username, filename, status, submitted_at FROM jobs
               WHERE status IN ('pending', 'running')
                  OR id IN (SELECT id FROM jobs WHERE status IN ('completed', 'failed')
                            ORDER BY id DESC LIMIT ?)
               ORDER BY id DESC""", (finished_limit,)).fetchall()
    return [dict(r) for r in rows]


def stream_stats():
    with _db() as conn:
        counters = {r['name']: r['value'] for r in conn.execute('SELECT name, value FROM counters')}
        running = conn.execute("SELECT username FROM jobs WHERE status = 'running' LIMIT 1").fetchone()
        last = conn.execute(
            "SELECT username FROM jobs WHERE status IN ('completed', 'failed') ORDER BY id DESC LIMIT 1").fetchone()
        pending = conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'pending'").fetchone()[0]
    return {
        'start_time': counters.get('start_time', time.time()),
        'total_jobs': int(counters.get('total_jobs', 0)),
        'total_errors': int(counters.get('total_errors', 0)),
        'current_user': running['username'] if running else None,
        'last_user': last['username'] if last else None,
        'pending_jobs': pending,
        'device_online': time.time() - counters.get('device_last_seen', 0) < DEVICE_OFFLINE_AFTER,
        'paused': bool(counters.get('paused', 0)),
    }


def stream_code():
    """For the stream's code panel: the running job, else the last finished one."""
    with _db() as conn:
        row = conn.execute(
            """SELECT username, filename, code, status, started_at, finished_at FROM jobs
               WHERE status = 'running'
                  OR id = (SELECT id FROM jobs WHERE status IN ('completed', 'failed') ORDER BY id DESC LIMIT 1)
               ORDER BY status = 'running' DESC, id DESC LIMIT 1""").fetchone()
    if row is None:
        return None
    job = dict(row)
    job['timeout'] = JOB_TIMEOUT
    job['now'] = time.time()
    return job


def device_online():
    with _db() as conn:
        row = conn.execute("SELECT value FROM counters WHERE name = 'device_last_seen'").fetchone()
    return row is not None and time.time() - row[0] < DEVICE_OFFLINE_AFTER


# --- device side (called through the device API) ------------------------------

def heartbeat():
    """Any authenticated device call: the tree is alive."""
    with _db(write=True) as conn:
        conn.execute("UPDATE counters SET value = ? WHERE name = 'device_last_seen'", (time.time(),))


def _fail_running(conn, where, params, reason):
    cur = conn.execute(
        f"""UPDATE jobs SET status = 'failed', finished_at = ?, output = output || ?
            WHERE status = 'running' AND {where}""", (time.time(), f"Error: {reason}", *params))
    if cur.rowcount:
        conn.execute("UPDATE counters SET value = value + ? WHERE name IN ('total_jobs', 'total_errors')",
                     (cur.rowcount,))


def recover():
    """The device (re)started: whatever it was running is gone."""
    with _db(write=True) as conn:
        _fail_running(conn, '1', (), 'the tree restarted while this job was running')


def reap_stale():
    """A job running far past the timeout means the device vanished mid-job."""
    with _db(write=True) as conn:
        _fail_running(conn, 'started_at < ?', (time.time() - JOB_TIMEOUT - 60,),
                      'the tree went offline while running this job')


def has_pending():
    with _db() as conn:
        return conn.execute("SELECT 1 FROM jobs WHERE status = 'pending' LIMIT 1").fetchone() is not None


def claim_next():
    """Atomically mark the oldest pending job as running and return it.
    (The heartbeat is recorded for every device call, in webapp/routes/device.py.)"""
    with _db(write=True) as conn:
        if conn.execute("SELECT 1 FROM jobs WHERE status = 'running' LIMIT 1").fetchone():
            return None  # one job at a time, even if a confused device asks twice
        if conn.execute("SELECT value FROM counters WHERE name = 'paused'").fetchone()[0]:
            return None  # paused by an admin: keep the queue, run nothing
        row = conn.execute(
            "SELECT * FROM jobs WHERE status = 'pending' ORDER BY id LIMIT 1").fetchone()
        if row is None:
            return None
        header = (f"Job: {row['filename']}\nUser: {row['username']}\nHash: {row['hash']}\n"
                  + "=" * 50 + "\n\n")
        conn.execute("UPDATE jobs SET status = 'running', started_at = ?, output = ? WHERE id = ?",
                     (time.time(), header, row['id']))
    job = dict(row)
    job['output'] = header
    return job


def finish(job_hash, result, ok):
    """Record a result. Idempotent: the device retries until it gets an answer,
    so a repeat (or a result for a job already reaped) changes nothing."""
    with _db(write=True) as conn:
        cur = conn.execute(
            "UPDATE jobs SET status = ?, output = output || ?, finished_at = ? WHERE hash = ? AND status = 'running'",
            ('completed' if ok else 'failed', result, time.time(), job_hash))
        if cur.rowcount == 0:
            return False
        conn.execute("UPDATE counters SET value = value + 1 WHERE name = 'total_jobs'")
        if not ok:
            conn.execute("UPDATE counters SET value = value + 1 WHERE name = 'total_errors'")
        conn.execute(
            """DELETE FROM jobs WHERE status IN ('completed', 'failed') AND id NOT IN
                   (SELECT id FROM jobs WHERE status IN ('completed', 'failed') ORDER BY id DESC LIMIT ?)""",
            (KEEP_FINISHED,))
    return True


def is_cancelled(job_hash):
    """Asked by the device while it runs a job: did an admin stop it?"""
    with _db() as conn:
        row = conn.execute('SELECT status FROM jobs WHERE hash = ?', (job_hash,)).fetchone()
    return row is None or row['status'] != 'running'


# --- admin (webapp/routes/admin.py) --------------------------------------------

def admin_overview():
    with _db() as conn:
        jobs = [dict(r) for r in conn.execute(
            """SELECT hash, username, status, submitted_at, started_at FROM jobs
               WHERE status IN ('pending', 'running') ORDER BY id""")]
        last_seen = conn.execute("SELECT value FROM counters WHERE name = 'device_last_seen'").fetchone()[0]
    stats = stream_stats()
    return {'jobs': jobs, 'device_last_seen': last_seen, **stats}


def clear_pending(username=None):
    """Delete waiting jobs (all, or one user's). Returns how many."""
    with _db(write=True) as conn:
        if username is None:
            cur = conn.execute("DELETE FROM jobs WHERE status = 'pending'")
        else:
            cur = conn.execute("DELETE FROM jobs WHERE status = 'pending' AND username = ?", (username,))
        return cur.rowcount


def delete_pending(job_hash):
    with _db(write=True) as conn:
        return conn.execute("DELETE FROM jobs WHERE status = 'pending' AND hash = ?", (job_hash,)).rowcount


def stop_running():
    """Mark the running job failed; the device notices within ~2 s and kills it."""
    with _db(write=True) as conn:
        cur = conn.execute(
            """UPDATE jobs SET status = 'failed', finished_at = ?, output = output || ?
               WHERE status = 'running'""", (time.time(), 'Error: stopped by an admin'))
        if cur.rowcount:
            conn.execute("UPDATE counters SET value = value + 1 WHERE name IN ('total_jobs', 'total_errors')")
        return cur.rowcount


def set_paused(paused):
    with _db(write=True) as conn:
        conn.execute("UPDATE counters SET value = ? WHERE name = 'paused'", (1 if paused else 0,))


def reset_stats():
    with _db(write=True) as conn:
        conn.execute("UPDATE counters SET value = 0 WHERE name IN ('total_jobs', 'total_errors')")
        conn.execute("UPDATE counters SET value = ? WHERE name = 'start_time'", (time.time(),))
