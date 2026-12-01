"""Flask blueprint registration for Drone Security Analyst Agent."""

from routes.agent_routes import agent_bp
from routes.alert_routes import alert_bp
from routes.dashboard_routes import dashboard_bp
from routes.search_routes import search_bp
from routes.simulation_routes import simulation_bp

__all__ = ["dashboard_bp", "simulation_bp", "alert_bp", "search_bp", "agent_bp"]
