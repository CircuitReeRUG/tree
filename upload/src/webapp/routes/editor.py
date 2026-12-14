from flask import Blueprint, request, render_template, jsonify
import ast
import os

import store

editor_bp = Blueprint('editor', __name__)


def _load_examples():
    """webapp/examples/NN_slug.py; first line is '# Title: description'."""
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'examples')
    examples = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.py'):
            continue
        with open(os.path.join(folder, name)) as f:
            code = f.read()
        title, _, desc = code.split('\n', 1)[0].lstrip('# ').partition(':')
        examples.append({'slug': name[3:-3], 'title': title.strip(), 'desc': desc.strip(), 'code': code})
    return examples


EXAMPLES = _load_examples()

def _render_editor():
    # /editor?from=<job hash>: open that job's code (the queue's Edit button)
    # /editor?example=<slug>: open one of the examples
    job = store.get_job(request.args.get('from', ''))
    example = next((e for e in EXAMPLES if e['slug'] == request.args.get('example')), None)
    code = job["code"] if job else example["code"] if example else None
    return render_template("editor.html", job_timeout=store.JOB_TIMEOUT, from_code=code)


@editor_bp.route("/examples")
def examples():
    return render_template("examples.html", examples=EXAMPLES)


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
