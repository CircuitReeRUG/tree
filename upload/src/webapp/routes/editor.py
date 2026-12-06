from flask import Blueprint, request, render_template, jsonify
import ast

import store

editor_bp = Blueprint('editor', __name__)

@editor_bp.route("/")
def index():
    return render_template("editor.html", job_timeout=store.JOB_TIMEOUT)


@editor_bp.route("/editor", methods=["GET", "POST"])
@editor_bp.route("/submit", methods=["POST"])  # old endpoint, same behaviour
def editor_view():
    if request.method != "POST":
        return render_template("editor.html", job_timeout=store.JOB_TIMEOUT)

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
