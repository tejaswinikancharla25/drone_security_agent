"""Security Alert API routes."""

from flask import Blueprint, current_app, jsonify, request

import config
from modules.alert_engine import AlertEngine

alert_bp = Blueprint("alerts", __name__)


def _get_db_path():
    return current_app.config.get("DATABASE_PATH", config.DATABASE_PATH)


@alert_bp.route("/api/alerts", methods=["GET"])
def get_alerts():
    """Return security alerts filtered by priority and/or status."""
    priority = request.args.get("priority")
    status = request.args.get("status")
    try:
        limit = max(1, min(500, int(request.args.get("limit", 100))))
    except ValueError:
        limit = 100

    engine = AlertEngine(db_path=_get_db_path())
    alerts = engine.list_alerts(priority=priority, status=status, limit=limit)
    return jsonify({"alerts": alerts, "count": len(alerts)})


@alert_bp.route("/api/alerts/<int:alert_id>/acknowledge", methods=["POST"])
def acknowledge_alert(alert_id: int):
    """Acknowledge an existing security alert."""
    engine = AlertEngine(db_path=_get_db_path())
    updated = engine.acknowledge_alert(alert_id)
    if updated is None:
        return jsonify({"error": f"Alert #{alert_id} not found."}), 404
    return jsonify({"updated": True, "alert": updated})


@alert_bp.route("/api/alerts/<int:alert_id>/resolve", methods=["POST"])
def resolve_alert(alert_id: int):
    """Resolve an existing security alert."""
    engine = AlertEngine(db_path=_get_db_path())
    updated = engine.resolve_alert(alert_id)
    if updated is None:
        return jsonify({"error": f"Alert #{alert_id} not found."}), 404
    return jsonify({"updated": True, "alert": updated})
