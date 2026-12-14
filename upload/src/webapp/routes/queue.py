from flask import Blueprint, render_template, jsonify
from datetime import datetime
import time

import store

queue_bp = Blueprint('queue', __name__)


def get_queue_data():
    return [{
        "filename": job["filename"],
        "status": job["status"],
        "user": job["username"],
        "hash": job["hash"],
        "timestamp": datetime.fromtimestamp(job["submitted_at"]).strftime('%Y-%m-%d %H:%M:%S'),
        "timestamp_raw": job["submitted_at"],
    } for job in store.list_jobs()]


@queue_bp.route('/queue')
def monitor():
    jobs = [{'hash': item['hash'], 'username': item['user'], 'filename': item['filename'],
             'status': item['status'], 'timestamp': item['timestamp']} for item in get_queue_data()]
    return render_template('queue.html', jobs=jobs)


@queue_bp.route('/api/queue')
def queue_api():
    return jsonify(get_queue_data())


@queue_bp.route('/stream')
def stream_overlay():
    """OBS overlay showing current and last running user"""
    return render_template('stream_overlay.html')


@queue_bp.route('/stream/code')
def stream_code_overlay():
    """OBS panel: the code running on the tree right now (or the last run)."""
    return render_template('stream_code.html')


@queue_bp.route('/stream/join')
def stream_join_overlay():
    """OBS panel: QR code + how to take part."""
    return render_template('stream_join.html')


@queue_bp.route('/api/stream/code')
def stream_code_api():
    return jsonify({'job': store.stream_code()})


@queue_bp.route('/stream_mobile')
def stream_mobile_overlay():
    """Mobile OBS overlay for vertical streams with stats"""
    return render_template('stream_mobile.html')


@queue_bp.route('/api/stream')
def stream_api():
    """API endpoint for stream overlay data"""
    stats = store.stream_stats()

    uptime_seconds = int(time.time() - stats['start_time'])
    days, hours, minutes = uptime_seconds // 86400, (uptime_seconds % 86400) // 3600, (uptime_seconds % 3600) // 60
    uptime_str = f"{days}d{hours}h" if days > 0 else f"{hours}h{minutes}m"

    return jsonify({
        'current_user': stats['current_user'],
        'last_user': stats['last_user'],
        'uptime': uptime_str,
        'total_jobs': stats['total_jobs'],
        'pending_jobs': stats['pending_jobs'],
        'device_online': stats['device_online'],
        'paused': stats['paused'],
    })
