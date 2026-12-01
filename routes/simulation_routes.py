"""Simulation control, custom frame injection, and real video upload routes."""

import logging
import os
import uuid
from datetime import datetime
from flask import Blueprint, current_app, jsonify, request
from werkzeug.utils import secure_filename

import config
from modules.frame_indexer import FrameIndexer
from modules.video_processor import RealVideoProcessor

logger = logging.getLogger(__name__)
simulation_bp = Blueprint("simulation", __name__)


def _get_simulator():
    return current_app.extensions["drone_simulator"]


def _get_db_path():
    return current_app.config.get("DATABASE_PATH", config.DATABASE_PATH)


@simulation_bp.route("/api/simulation/status", methods=["GET"])
def simulation_status():
    """Return current drone simulation state, telemetry, and coordinates."""
    return jsonify(_get_simulator().get_status())


@simulation_bp.route("/api/simulation/start", methods=["POST"])
def simulation_start():
    """Start the background drone simulation."""
    result = _get_simulator().start()
    return jsonify(result)


@simulation_bp.route("/api/simulation/pause", methods=["POST"])
def simulation_pause():
    """Pause the running simulation."""
    result = _get_simulator().pause()
    return jsonify(result)


@simulation_bp.route("/api/simulation/resume", methods=["POST"])
def simulation_resume():
    """Resume a paused simulation."""
    result = _get_simulator().resume()
    return jsonify(result)


@simulation_bp.route("/api/simulation/stop", methods=["POST"])
def simulation_stop():
    """Stop the drone simulation."""
    result = _get_simulator().stop()
    return jsonify(result)


@simulation_bp.route("/api/simulation/step", methods=["POST"])
def simulation_step():
    """Execute a single simulation step immediately."""
    result = _get_simulator().step()
    return jsonify({"stepped": True, "result": result})


@simulation_bp.route("/api/frames/simulate", methods=["POST"])
def inject_simulated_frame():
    """Process a user-entered simulated video frame description."""
    payload = request.get_json(silent=True) or {}
    description = str(payload.get("description", "")).strip()
    location = str(payload.get("location", "Main Gate")).strip()
    timestamp = str(payload.get("timestamp", "")).strip() or datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    battery_raw = payload.get("battery")

    if not description:
        return jsonify({"error": "Frame description is required."}), 400
    if location not in config.PROPERTY_LOCATIONS:
        return jsonify({"error": f"Unknown location: {location}"}), 400

    battery = 85
    if battery_raw is not None and str(battery_raw).strip() != "":
        try:
            battery = max(0, min(100, int(battery_raw)))
        except ValueError:
            return jsonify({"error": "Battery must be an integer between 0 and 100."}), 400

    indexer = FrameIndexer(db_path=_get_db_path(), enable_yolo=False)
    result = indexer.process_frame(
        description=description,
        location=location,
        timestamp=timestamp,
        drone_id=config.DEFAULT_DRONE_ID,
        telemetry={
            "drone_id": config.DEFAULT_DRONE_ID,
            "timestamp": timestamp,
            "location": location,
            "altitude": 25.0,
            "speed": 4.5,
            "battery": battery,
            "status": "Flying",
        },
    )
    return jsonify({"processed": True, "result": result}), 201


@simulation_bp.route("/api/frames/upload-video", methods=["POST"])
def upload_real_video():
    """Mode B: Upload an MP4/AVI video file and extract + index frames using OpenCV."""
    if "video" not in request.files:
        return jsonify({"error": "No video file provided in request."}), 400

    file = request.files["video"]
    if not file or not file.filename:
        return jsonify({"error": "No selected video file."}), 400

    if not RealVideoProcessor.is_allowed_file(file.filename):
        return jsonify(
            {
                "error": "Unsupported file type. Allowed formats: MP4, AVI, MOV, MKV."
            }
        ), 400

    location = str(request.form.get("location", "Main Gate")).strip()
    if location not in config.PROPERTY_LOCATIONS:
        location = "Main Gate"

    try:
        interval_seconds = max(1, min(60, int(request.form.get("interval", 2))))
    except ValueError:
        interval_seconds = 2

    os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)
    safe_name = secure_filename(file.filename)
    unique_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    save_path = os.path.join(config.UPLOAD_FOLDER, unique_name)
    file.save(save_path)

    try:
        processor = RealVideoProcessor(db_path=_get_db_path())
        summary = processor.process_video_file(
            video_path=save_path,
            location=location,
            interval_seconds=interval_seconds,
            max_frames=10,
        )
    except Exception as exc:
        logger.exception("Failed to process uploaded video: %s", exc)
        return jsonify({"error": f"Failed to process video: {exc}"}), 500
    finally:
        if os.path.exists(save_path):
            try:
                os.remove(save_path)
            except OSError:
                logger.warning("Could not remove temporary upload: %s", save_path)

    return jsonify({"uploaded": True, "filename": safe_name, **summary}), 201
