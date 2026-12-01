"""Dashboard view routes and analytics/settings APIs."""

import logging
from flask import Blueprint, current_app, jsonify, render_template, request

import config
from database.db import get_all_settings, set_setting
from modules.object_detector import ObjectDetectorManager
from modules.search_engine import SearchEngine

logger = logging.getLogger(__name__)
dashboard_bp = Blueprint("dashboard", __name__)


def _get_db_path():
    return current_app.config.get("DATABASE_PATH", config.DATABASE_PATH)


@dashboard_bp.route("/")
def index():
    """Overview Dashboard page."""
    return render_template("dashboard.html", active_page="dashboard")


@dashboard_bp.route("/monitoring")
def monitoring():
    """Live Drone Monitoring & Property Map page."""
    return render_template(
        "monitoring.html",
        active_page="monitoring",
        locations=list(config.PROPERTY_LOCATIONS.keys()),
        locations_meta=config.PROPERTY_LOCATIONS,
    )


@dashboard_bp.route("/frames")
def frames():
    """Video Frame Analysis (Simulated Mode A & Real Video Mode B) page."""
    detector_caps = ObjectDetectorManager(enable_yolo=True).get_capabilities()
    return render_template(
        "frames.html",
        active_page="frames",
        locations=list(config.PROPERTY_LOCATIONS.keys()),
        detector_caps=detector_caps,
    )


@dashboard_bp.route("/alerts")
def alerts():
    """Security Alerts management page."""
    return render_template("alerts.html", active_page="alerts")


@dashboard_bp.route("/search")
def search():
    """Frame-by-Frame Index & SQL Search page."""
    return render_template(
        "search.html",
        active_page="search",
        locations=list(config.PROPERTY_LOCATIONS.keys()),
    )


@dashboard_bp.route("/logs")
def logs():
    """Chronological Event Logs page."""
    return render_template(
        "logs.html",
        active_page="logs",
        locations=list(config.PROPERTY_LOCATIONS.keys()),
    )


@dashboard_bp.route("/settings")
def settings_page():
    """Security Rules & Monitoring Settings page."""
    current_settings = get_all_settings(_get_db_path())
    return render_template(
        "settings.html",
        active_page="settings",
        settings=current_settings,
        locations=list(config.PROPERTY_LOCATIONS.keys()),
    )


@dashboard_bp.route("/api/dashboard/stats", methods=["GET"])
def api_dashboard_stats():
    """Return real-time KPIs and Chart.js datasets queried from SQLite."""
    engine = SearchEngine(db_path=_get_db_path())
    stats = engine.get_dashboard_stats()
    sim = current_app.extensions.get("drone_simulator")
    stats["simulation"] = sim.get_status() if sim else {"state": "IDLE"}
    return jsonify(stats)


@dashboard_bp.route("/api/detector/capabilities", methods=["GET"])
def api_detector_capabilities():
    """Report availability of text detector and optional YOLO model."""
    caps = ObjectDetectorManager(enable_yolo=True).get_capabilities()
    return jsonify(caps)


@dashboard_bp.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    """Read or persist configurable security settings."""
    db_path = _get_db_path()
    if request.method == "GET":
        return jsonify(get_all_settings(db_path))

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON payload."}), 400

    try:
        if "night_start_hour" in payload:
            val = int(payload["night_start_hour"])
            if not 0 <= val <= 23:
                return jsonify({"error": "night_start_hour must be 0-23."}), 400
            set_setting("night_start_hour", val, db_path)

        if "night_end_hour" in payload:
            val = int(payload["night_end_hour"])
            if not 0 <= val <= 23:
                return jsonify({"error": "night_end_hour must be 0-23."}), 400
            set_setting("night_end_hour", val, db_path)

        if "loitering_duration_minutes" in payload:
            val = int(payload["loitering_duration_minutes"])
            if val < 1 or val > 120:
                return jsonify({"error": "loitering_duration_minutes must be 1-120."}), 400
            set_setting("loitering_duration_minutes", val, db_path)

        if "battery_warning_threshold" in payload:
            val = int(payload["battery_warning_threshold"])
            if not 5 <= val <= 90:
                return jsonify({"error": "battery_warning_threshold must be 5-90."}), 400
            set_setting("battery_warning_threshold", val, db_path)

        if "restricted_areas" in payload and isinstance(payload["restricted_areas"], list):
            cleaned = [str(item).strip() for item in payload["restricted_areas"] if str(item).strip()]
            set_setting("restricted_areas", cleaned, db_path)

        if "rules_enabled" in payload and isinstance(payload["rules_enabled"], dict):
            current_rules = dict(config.DEFAULT_SECURITY_SETTINGS["rules_enabled"])
            for k, v in payload["rules_enabled"].items():
                if k in current_rules:
                    current_rules[k] = bool(v)
            set_setting("rules_enabled", current_rules, db_path)

    except (ValueError, TypeError) as exc:
        return jsonify({"error": f"Invalid setting value: {exc}"}), 400

    return jsonify({"saved": True, "settings": get_all_settings(db_path)})
