from flask import Blueprint, render_template, jsonify, abort

import store

job_bp = Blueprint('job', __name__)


@job_bp.route('/job/<job_hash>')
def job_view(job_hash):
    job = store.get_job(job_hash)
    if job is None:
        abort(404)
    return render_template("job.html", job_hash=job_hash, filename=job["filename"],
                           username=job["username"], status=job["status"], output=job["output"],
                           code=job["code"])


@job_bp.route('/api/job/<job_hash>')
def job_api(job_hash):
    job = store.get_job(job_hash)
    if job is None:
        return jsonify({"error": "unknown job"}), 404
    return jsonify({"status": job["status"], "output": job["output"],
                    "queue": store.queue_position(job_hash)})
