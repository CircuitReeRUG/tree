"""API the tree (Raspberry Pi) uses to pull jobs. The Pi only ever makes
outbound HTTPS calls here - nothing connects to it.

    POST /device/hello   on startup: fail whatever it was running before
    POST /device/claim   next job ({"job": null} when idle)
    POST /device/finish  {"hash", "output", "ok"}
    POST /device/status  {"hash"} while running -> {"cancel": bool} (admin stop)

Auth: `Authorization: Bearer $DEVICE_TOKEN`. Unset token = API disabled.
Every authenticated call is a heartbeat (keeps the tree shown as online),
so a long job - which only calls /status - doesn't look like an outage.
"""
import hmac
import os

from flask import Blueprint, request, jsonify, abort

import store

device_bp = Blueprint('device', __name__, url_prefix='/device')

TOKEN = os.environ.get('DEVICE_TOKEN', '')
MAX_OUTPUT = 64 * 1024


@device_bp.before_request
def authenticate():
    if not TOKEN:
        abort(503, 'device API disabled: DEVICE_TOKEN not set')
    header = request.headers.get('Authorization', '')
    given = header[len('Bearer '):] if header.startswith('Bearer ') else ''
    if not hmac.compare_digest(given.encode(), TOKEN.encode()):
        abort(401)
    store.heartbeat()


@device_bp.route('/hello', methods=['POST'])
def hello():
    store.recover()
    return jsonify({"ok": True, "job_timeout": store.JOB_TIMEOUT})


@device_bp.route('/claim', methods=['POST'])
def claim():
    store.reap_stale()
    job = store.claim_next()
    if job is None:
        return jsonify({"job": None})
    return jsonify({"job": {"hash": job["hash"], "code": job["code"], "username": job["username"]}})


@device_bp.route('/finish', methods=['POST'])
def finish():
    data = request.get_json(silent=True) or {}
    job_hash, output, ok = data.get('hash'), data.get('output'), data.get('ok')
    if not isinstance(job_hash, str) or not isinstance(output, str) or not isinstance(ok, bool):
        abort(400)
    recorded = store.finish(job_hash, output[:MAX_OUTPUT], ok)
    return jsonify({"ok": True, "recorded": recorded})


@device_bp.route('/status', methods=['POST'])
def status():
    data = request.get_json(silent=True) or {}
    if not isinstance(data.get('hash'), str):
        abort(400)
    return jsonify({"cancel": store.is_cancelled(data['hash'])})
