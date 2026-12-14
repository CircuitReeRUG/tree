from flask import Blueprint, request, render_template, jsonify
import ast

import store

editor_bp = Blueprint('editor', __name__)

def _render_editor():
    # /editor?from=<job hash>: open that job's code (the queue's Edit button)
    job = store.get_job(request.args.get('from', ''))
    return render_template("editor.html", job_timeout=store.JOB_TIMEOUT,
                           from_code=job["code"] if job else None)


@editor_bp.route("/")
def index():
    return _render_editor()


@editor_bp.route("/editor", methods=["GET", "POST"])
@editor_bp.route("/submit", methods=["POST"])  # old endpoint, same behaviour
def editor_view():
    if request.method != "POST":
        return _render_editor()

    username = request.form.get("username", "anonymous")[:32]
    code = request.form.get("editor_code")

    if not code:
        return jsonify({"error": "No code"}), 400

    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return jsonify({"error": "Invalid Python"}), 400

    job_hash = store.submit(username, "editor.py", code)

    return jsonify({"job_hash": job_hash})
