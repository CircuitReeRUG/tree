from flask import Blueprint, request, render_template, jsonify
import os
import ast
import json
import secrets
import threading
import time

editor_bp = Blueprint('editor', __name__)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'scheduler'))
JOB_DIR = os.path.join(BASE_DIR, "jobs")
METADATA_FILE = os.path.join(BASE_DIR, "metadata.json")
METADATA_KEEP = 500

# Flask serves requests on threads; without this, two submissions at once
# each load the old metadata and the second save drops the first entry.
_metadata_lock = threading.Lock()


def write_atomic(path, text):
    # The worker polls these files: it must never see one half-written.
    tmp = f"{path}.tmp"
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, path)


def load_metadata():
    try:
        with open(METADATA_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def add_metadata(job_hash, entry):
    with _metadata_lock:
        metadata = load_metadata()
        metadata[job_hash] = entry
        if len(metadata) > METADATA_KEEP:
            newest = sorted(metadata.items(), key=lambda kv: kv[1].get("timestamp", 0))
            metadata = dict(newest[-METADATA_KEEP:])
        write_atomic(METADATA_FILE, json.dumps(metadata))


@editor_bp.route("/")
def index():
    return render_template("editor.html")


@editor_bp.route("/editor", methods=["GET", "POST"])
@editor_bp.route("/submit", methods=["POST"])  # old endpoint, same behaviour
def editor_view():
    if request.method != "POST":
        return render_template("editor.html")

    username = request.form.get("username", "anonymous")[:32]
    code = request.form.get("editor_code")

    if not code:
        return jsonify({"error": "No code"}), 400

    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return jsonify({"error": "Invalid Python"}), 400

    job_hash = secrets.token_hex(4)
    # Metadata first, so the worker never runs a job it has no name for.
    add_metadata(job_hash, {"filename": "editor.py", "username": username, "timestamp": time.time()})
    write_atomic(os.path.join(JOB_DIR, f"{job_hash}.py"), code)

    return jsonify({"job_hash": job_hash})
