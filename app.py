"""
Main Flask Application Entry Point for the Drone Security Analyst Agent.
"""

import logging
import os
from flask import Flask, jsonify

import config
from database.db import get_db_connection, init_db
from modules.drone_simulator import DroneSimulator
from modules.video_processor import seed_sample_data
from routes import agent_bp, alert_bp, dashboard_bp, search_bp, simulation_bp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def create_app(db_path: str | None = None, seed_initial_data: bool = True) -> Flask:
    """Application factory creating and configuring the Flask app."""
    app = Flask(__name__)
    target_db = db_path or config.DATABASE_PATH

    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["DATABASE_PATH"] = target_db
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH
    app.config["UPLOAD_FOLDER"] = config.UPLOAD_FOLDER

    os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(config.EXTRACTED_FRAMES_FOLDER, exist_ok=True)

    # Initialize SQLite schema and seed sample data on first run
    init_db(target_db)
    if seed_initial_data:
        seed_sample_data(target_db)

    # Attach singleton thread-safe DroneSimulator
    app.extensions["drone_simulator"] = DroneSimulator(db_path=target_db)

    # Register blueprints
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(simulation_bp)
    app.register_blueprint(alert_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(agent_bp)

    @app.route("/health", methods=["GET"])
    def health_check():
        """Lightweight liveness/readiness check for cloud deployments."""
        with get_db_connection(target_db) as conn:
            conn.execute("SELECT 1").fetchone()
        return jsonify({"status": "ok"}), 200

    @app.errorhandler(413)
    def file_too_large(_error):
        return (
            jsonify({"error": "Uploaded video exceeds the 50 MB size limit."}),
            413,
        )

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Requested resource was not found."}), 404

    return app


if __name__ == "__main__":
    application = create_app()
    logger.info(
        "Starting Drone Security Analyst Agent on http://%s:%s",
        config.HOST,
        config.PORT,
    )
    application.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
