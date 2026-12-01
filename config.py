"""
Configuration settings for the Drone Security Analyst Agent.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Database configuration
DATABASE_DIR = os.path.join(BASE_DIR, "database")
DATABASE_PATH = os.environ.get(
    "DRONE_DB_PATH", os.path.join(DATABASE_DIR, "drone_security.db")
)

# Upload configuration
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "videos")
EXTRACTED_FRAMES_FOLDER = os.path.join(BASE_DIR, "static", "extracted_frames")
ALLOWED_VIDEO_EXTENSIONS = {"mp4", "avi", "mov", "mkv"}
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB upload limit
DEFAULT_FRAME_INTERVAL_SECONDS = 2

# Flask configuration
SECRET_KEY = os.environ.get("SECRET_KEY", "drone-security-analyst-dev-key")
HOST = os.environ.get(
    "FLASK_HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
)
PORT = int(os.environ.get("PORT", os.environ.get("FLASK_PORT", 5000)))
DEBUG = os.environ.get("FLASK_DEBUG", "False").lower() == "true"

# Simulation configuration
SIMULATION_TICK_SECONDS = 3.0
DEFAULT_DRONE_ID = "DRONE_001"

# Simulated demo GPS coordinates for monitored property zones
# NOTE: These are simulated demo coordinates for prototype visualization only.
PROPERTY_LOCATIONS = {
    "Main Gate": {
        "latitude": 17.4401,
        "longitude": 78.3489,
        "map_x": 18,
        "map_y": 78,
        "zone_type": "Access Point",
    },
    "Parking Area": {
        "latitude": 17.4406,
        "longitude": 78.3495,
        "map_x": 45,
        "map_y": 74,
        "zone_type": "Open Lot",
    },
    "Garage": {
        "latitude": 17.4410,
        "longitude": 78.3501,
        "map_x": 76,
        "map_y": 68,
        "zone_type": "Vehicle Bay",
    },
    "Building Entrance": {
        "latitude": 17.4413,
        "longitude": 78.3492,
        "map_x": 48,
        "map_y": 46,
        "zone_type": "Facility Entry",
    },
    "Warehouse": {
        "latitude": 17.4418,
        "longitude": 78.3504,
        "map_x": 80,
        "map_y": 30,
        "zone_type": "Storage",
    },
    "Restricted Area": {
        "latitude": 17.4422,
        "longitude": 78.3484,
        "map_x": 20,
        "map_y": 24,
        "zone_type": "High Security",
    },
    "Perimeter Boundary": {
        "latitude": 17.4425,
        "longitude": 78.3498,
        "map_x": 52,
        "map_y": 14,
        "zone_type": "Outer Fence",
    },
}

# Default security engine settings (persisted and editable via Settings UI)
DEFAULT_SECURITY_SETTINGS = {
    "night_start_hour": 22,
    "night_end_hour": 5,
    "restricted_areas": ["Restricted Area"],
    "loitering_duration_minutes": 5,
    "battery_warning_threshold": 20,
    "rules_enabled": {
        "restricted_area_intrusion": True,
        "night_person_main_gate": True,
        "loitering_detection": True,
        "night_vehicle_activity": True,
        "low_drone_battery": True,
    },
}
