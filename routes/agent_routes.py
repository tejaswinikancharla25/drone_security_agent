"""AI Security Analyst Agent routes: VLM captions, video summarization, context & Q&A."""

from flask import Blueprint, current_app, jsonify, render_template, request

import config
from modules.security_agent import SecurityAnalystAgent
from modules.vlm_captioner import VLMCaptionerManager

agent_bp = Blueprint("agent", __name__)


def _get_db_path():
    return current_app.config.get("DATABASE_PATH", config.DATABASE_PATH)


@agent_bp.route("/analyst")
def analyst_page():
    """AI Security Analyst Agent page (Video Summarization, Context & Follow-Up Q&A)."""
    agent = SecurityAnalystAgent(db_path=_get_db_path())
    vlm_caps = VLMCaptionerManager(enable_blip=False).get_capabilities()
    return render_template(
        "analyst.html",
        active_page="analyst",
        locations=list(config.PROPERTY_LOCATIONS.keys()),
        agent_caps=agent.get_capabilities(),
        vlm_caps=vlm_caps,
    )


@agent_bp.route("/api/agent/capabilities", methods=["GET"])
def api_agent_capabilities():
    """Report VLM captioner and Agent reasoning capabilities."""
    agent = SecurityAnalystAgent(db_path=_get_db_path())
    vlm_caps = VLMCaptionerManager(enable_blip=False).get_capabilities()
    return jsonify({**agent.get_capabilities(), **vlm_caps})


@agent_bp.route("/api/agent/summary", methods=["GET"])
def api_agent_summary():
    """Generate a 1-sentence executive summary and breakdown across indexed frames."""
    agent = SecurityAnalystAgent(db_path=_get_db_path())
    summary = agent.summarize_video_or_patrol(
        location=request.args.get("location") or None,
        start_time=request.args.get("start_time") or None,
        end_time=request.args.get("end_time") or None,
    )
    return jsonify(summary)


@agent_bp.route("/api/agent/context", methods=["GET"])
def api_agent_context():
    """Return recent frames with VLM captions, rolling context, and recommendations."""
    try:
        limit = max(1, min(100, int(request.args.get("limit", 15))))
    except ValueError:
        limit = 15
    agent = SecurityAnalystAgent(db_path=_get_db_path())
    insights = agent.get_recent_insights(limit=limit)
    return jsonify({"insights": insights, "count": len(insights)})


@agent_bp.route("/api/agent/ask", methods=["POST"])
def api_agent_ask():
    """Answer a natural-language follow-up question grounded in indexed SQLite data."""
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question", "")).strip()
    if not question:
        return jsonify({"error": "Please enter a question."}), 400

    agent = SecurityAnalystAgent(db_path=_get_db_path())
    response = agent.answer_followup_question(question)
    return jsonify(response)
