"""
CinemaGuard AI — Flask Application Factory
"""

import os
from flask import Flask
from .routes import dashboard_bp

try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config


def create_app() -> Flask:
    cfg = get_config()
    base_dir = os.path.dirname(os.path.abspath(__file__))
    template_dir = os.path.join(base_dir, "templates")
    static_dir = os.path.join(base_dir, "static")

    app = Flask(
        __name__,
        template_folder=template_dir,
        static_folder=static_dir,
        static_url_path="/static"
    )

    app.config["SECRET_KEY"] = cfg.get("dashboard.secret_key", "cinemaguard-secret-key")
    app.register_blueprint(dashboard_bp)

    return app
