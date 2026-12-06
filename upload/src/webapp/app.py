from flask import Flask
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import store

def create_app():
    app = Flask(__name__)
    store.init()
    
    from .routes.queue import queue_bp
    from .routes.job import job_bp
    from .routes.editor import editor_bp
    from .routes.device import device_bp
    from .routes.admin import admin_bp
    
    app.register_blueprint(queue_bp)
    app.register_blueprint(job_bp)
    app.register_blueprint(editor_bp)
    app.register_blueprint(device_bp)
    app.register_blueprint(admin_bp)
    
    return app

app = create_app()

