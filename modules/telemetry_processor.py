"""
Telemetry processing and location coordinate mapping.
All coordinates are clearly labeled as simulated demo coordinates.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import config
from database.db import get_db_connection

logger = logging.getLogger(__name__)


class TelemetryProcessor:
    """Validates, enriches, persists, and queries simulated drone telemetry."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    @staticmethod
    def get_location_coordinates(location: str) -> Dict[str, Any]:
        """Return demo coordinates and map position for a named property zone."""
        loc_data = config.PROPERTY_LOCATIONS.get(location)
        if loc_data:
            return {
                "latitude": loc_data["latitude"],
                "longitude": loc_data["longitude"],
                "map_x": loc_data["map_x"],
                "map_y": loc_data["map_y"],
                "zone_type": loc_data["zone_type"],
                "is_demo_coordinates": True,
            }
        # Fallback to Main Gate demo coordinates if an unknown zone is supplied
        fallback = config.PROPERTY_LOCATIONS["Main Gate"]
        return {
            "latitude": fallback["latitude"],
            "longitude": fallback["longitude"],
            "map_x": fallback["map_x"],
            "map_y": fallback["map_y"],
            "zone_type": "Monitored Zone",
            "is_demo_coordinates": True,
        }

    def record_telemetry(self, telemetry: Dict[str, Any]) -> int:
        """
        Validate and insert a telemetry record into `drone_telemetry`.
        Returns the generated telemetry row ID.
        """
        location = telemetry.get("location", "Main Gate")
        coords = self.get_location_coordinates(location)

        drone_id = str(telemetry.get("drone_id", config.DEFAULT_DRONE_ID))
        timestamp = str(
            telemetry.get("timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        latitude = float(telemetry.get("latitude", coords["latitude"]))
        longitude = float(telemetry.get("longitude", coords["longitude"]))
        altitude = float(telemetry.get("altitude", 25.0))
        speed = float(telemetry.get("speed", 5.0))
        battery = max(0, min(100, int(telemetry.get("battery", 100))))
        status = str(telemetry.get("status", "Flying"))

        with get_db_connection(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO drone_telemetry (
                    drone_id, timestamp, latitude, longitude,
                    location, altitude, speed, battery, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    drone_id,
                    timestamp,
                    latitude,
                    longitude,
                    location,
                    altitude,
                    speed,
                    battery,
                    status,
                ),
            )
            telemetry_id = cursor.lastrowid
        logger.debug("Recorded telemetry #%s for %s at %s", telemetry_id, drone_id, location)
        return int(telemetry_id)

    def get_latest_telemetry(
        self, drone_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Fetch the most recent telemetry record from SQLite."""
        with get_db_connection(self.db_path) as conn:
            if drone_id:
                row = conn.execute(
                    """
                    SELECT * FROM drone_telemetry
                    WHERE drone_id = ?
                    ORDER BY id DESC LIMIT 1
                    """,
                    (drone_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM drone_telemetry ORDER BY id DESC LIMIT 1"
                ).fetchone()

        if row is None:
            return None

        record = dict(row)
        coords = self.get_location_coordinates(record["location"])
        record["map_x"] = coords["map_x"]
        record["map_y"] = coords["map_y"]
        record["is_demo_coordinates"] = True
        return record

    def get_recent_telemetry(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Return recent telemetry records ordered newest first."""
        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM drone_telemetry ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["is_demo_coordinates"] = True
            results.append(item)
        return results
