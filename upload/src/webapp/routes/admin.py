"""Admin page at /ChippyIsTheGOAT: clear/trim the queue, stop the running
job, pause the tree, reset stats.

The path is in a public repo, so it is not the protection: the page needs
HTTP basic auth with ADMIN_PASSWORD (any username). Unset = page is a 404.
Actions are JSON POSTs with a custom header, which a cross-site form can't
send - so another site can't fire them through a logged-in browser (CSRF).
"""
import hmac
import os

from flask import Blueprint, Response, abort, jsonify, render_template, request

import store

ADMIN_PATH = '/ChippyIsTheGOAT'
PASSWORD = os.environ.get('ADMIN_PASSWORD', '')

admin_bp = Blueprint('admin', __name__, url_prefix=ADMIN_PATH)


@admin_bp.before_request
def authenticate():
    if not PASSWORD:
        abort(404)
    auth = request.authorization
    given = (auth.password or '') if auth else ''
    if not hmac.compare_digest(given.encode(), PASSWORD.encode()):
        return Response('Admin password required', 401,
                        {'WWW-Authenticate': 'Basic realm="CircuitRee admin", charset="UTF-8"'})
    if request.method == 'POST' and request.headers.get('X-Admin-Request') != '1':
        abort(403)


@admin_bp.after_request
def no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Robots-Tag'] = 'noindex'
    return resp


@admin_bp.route('')
@admin_bp.route('/')
def page():
    return render_template('admin.html', admin_path=ADMIN_PATH)


@admin_bp.route('/api/state')
def state():
    return jsonify(store.admin_overview())


@admin_bp.route('/api/<action>', methods=['POST'])
def act(action):
    data = request.get_json(silent=True) or {}
    if action == 'clear-queue':
        return jsonify({'message': f"Removed {store.clear_pending()} waiting job(s)"})
    if action == 'clear-user':
        user = data.get('username')
        if not isinstance(user, str) or not user:
            abort(400)
        return jsonify({'message': f"Removed {store.clear_pending(user)} waiting job(s) by {user}"})
    if action == 'delete-job':
        if not isinstance(data.get('hash'), str):
            abort(400)
        n = store.delete_pending(data['hash'])
        return jsonify({'message': 'Job removed' if n else 'Job was no longer waiting'})
    if action == 'stop-running':
        n = store.stop_running()
        return jsonify({'message': 'Stopping the running job (takes ~2 s)' if n else 'Nothing was running'})
    if action in ('pause', 'resume'):
        store.set_paused(action == 'pause')
        return jsonify({'message': 'Tree paused: jobs wait until you resume' if action == 'pause'
                        else 'Tree resumed'})
    if action == 'reset-stats':
        store.reset_stats()
        return jsonify({'message': 'Stats reset'})
    abort(404)
