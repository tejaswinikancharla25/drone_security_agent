"""Frame search, frame detail inspection, and event log API routes."""

from flask import Blueprint, current_app, jsonify, request

import config
from modules.search_engine import SearchEngine

search_bp = Blueprint("search", __name__)


def _get_db_path():
    return current_app.config.get("DATABASE_PATH", config.DATABASE_PATH)


@search_bp.route("/api/search", methods=["GET"])
def search_frames():
    """Search indexed video frames with optional filters or preset."""
    engine = SearchEngine(db_path=_get_db_path())
    preset = request.args.get("preset")
    if preset:
        results = engine.quick_preset(preset)
        return jsonify({"results": results, "count": len(results), "preset": preset})

    try:
        limit = max(1, min(500, int(request.args.get("limit", 100))))
    except ValueError:
        limit = 100

    results = engine.search_frames(
        object_name=request.args.get("object"),
        location=request.args.get("location"),
        start_time=request.args.get("start_time"),
        end_time=request.args.get("end_time"),
        event_type=request.args.get("event_type"),
        keyword=request.args.get("keyword"),
        priority=request.args.get("priority"),
        limit=limit,
    )
    return jsonify({"results": results, "count": len(results)})


@search_bp.route("/api/frames/<int:frame_id>", methods=["GET"])
def get_frame_detail(frame_id: int):
    """Return full telemetry, detections, event logs, and alerts for one frame."""
    engine = SearchEngine(db_path=_get_db_path())
    detail = engine.get_frame_details(frame_id)
    if detail is None:
        return jsonify({"error": f"Frame #{frame_id} not found."}), 404
    return jsonify(detail)


@search_bp.route("/api/logs", methods=["GET"])
def get_event_logs():
    """Return chronological event logs with filtering and sorting."""
    engine = SearchEngine(db_path=_get_db_path())
    try:
        limit = max(1, min(500, int(request.args.get("limit", 150))))
    except ValueError:
        limit = 150

    logs = engine.get_event_logs(
        event_type=request.args.get("event_type"),
        location=request.args.get("location"),
        sort_by=request.args.get("sort_by", "log_id"),
        sort_dir=request.args.get("sort_dir", "DESC"),
        limit=limit,
    )
    return jsonify({"logs": logs, "count": len(logs)})
