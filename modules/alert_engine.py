"""
Configurable Security Alert Engine.

Evaluates security rules after object detection and event classification,
creates deduplicated alerts in SQLite, and supports alert acknowledgement/resolution.
"""

import logging
from typing import Any, Dict, List, Optional

import config
from database.db import get_all_settings, get_db_connection
from modules.event_classifier import is_night_hour, parse_timestamp
from modules.object_detector import VEHICLE_OBJECTS

logger = logging.getLogger(__name__)


class AlertEngine:
    """Evaluates security rules and manages alert lifecycle."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    @staticmethod
    def _format_hhmm(timestamp_str: str) -> str:
        dt = parse_timestamp(timestamp_str)
        return dt.strftime("%H:%M") if dt else str(timestamp_str)

    def _alert_exists(
        self,
        conn,
        frame_id: Optional[int],
        title: str,
        location: str,
        timestamp: str,
        dedup_active_by_title_loc: bool = False,
    ) -> bool:
        """Prevent duplicate alerts for the same frame, event, or ongoing operational state."""
        if frame_id is not None:
            row = conn.execute(
                """
                SELECT 1 FROM security_alerts
                WHERE frame_id = ? AND title = ?
                LIMIT 1
                """,
                (frame_id, title),
            ).fetchone()
            if row is not None:
                return True

        # Exact timestamp + title + location check
        row = conn.execute(
            """
            SELECT 1 FROM security_alerts
            WHERE timestamp = ? AND title = ? AND location = ?
            LIMIT 1
            """,
            (timestamp, title, location),
        ).fetchone()
        if row is not None:
            return True

        if dedup_active_by_title_loc:
            active_row = conn.execute(
                """
                SELECT 1 FROM security_alerts
                WHERE title = ? AND location = ? AND status IN ('NEW', 'ACKNOWLEDGED')
                LIMIT 1
                """,
                (title, location),
            ).fetchone()
            if active_row is not None:
                return True

        return False

    def _insert_alert(
        self,
        conn,
        frame_id: Optional[int],
        timestamp: str,
        title: str,
        description: str,
        location: str,
        priority: str,
        detected_object: str,
        dedup_active_by_title_loc: bool = False,
    ) -> Optional[Dict[str, Any]]:
        if self._alert_exists(
            conn,
            frame_id=frame_id,
            title=title,
            location=location,
            timestamp=timestamp,
            dedup_active_by_title_loc=dedup_active_by_title_loc,
        ):
            return None

        cursor = conn.execute(
            """
            INSERT INTO security_alerts (
                frame_id, timestamp, title, description,
                location, priority, status, detected_object
            ) VALUES (?, ?, ?, ?, ?, ?, 'NEW', ?)
            """,
            (
                frame_id,
                timestamp,
                title,
                description,
                location,
                priority,
                detected_object,
            ),
        )
        alert_id = int(cursor.lastrowid)
        logger.warning("[%s] %s - %s", priority, title, description)
        return {
            "alert_id": alert_id,
            "frame_id": frame_id,
            "timestamp": timestamp,
            "title": title,
            "description": description,
            "location": location,
            "priority": priority,
            "status": "NEW",
            "detected_object": detected_object,
        }

    def evaluate_and_create_alerts(
        self,
        frame_id: Optional[int],
        timestamp: str,
        location: str,
        detections: List[Dict[str, Any]],
        classification: Dict[str, Any],
        telemetry: Optional[Dict[str, Any]] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Evaluate all enabled security rules and store any triggered alerts.
        Returns a list of newly created alert dictionaries.
        """
        cfg = settings or get_all_settings(self.db_path)
        rules_enabled = cfg.get("rules_enabled", {})
        restricted_areas = set(cfg.get("restricted_areas", ["Restricted Area"]))
        night_start = int(cfg.get("night_start_hour", 22))
        night_end = int(cfg.get("night_end_hour", 5))
        battery_threshold = int(cfg.get("battery_warning_threshold", 20))

        object_names = [d.get("object", "") for d in detections]
        has_person = "person" in object_names
        vehicles = [obj for obj in object_names if obj in VEHICLE_OBJECTS]
        has_vehicle = len(vehicles) > 0
        primary_obj = object_names[0] if object_names else "unknown"
        hhmm = self._format_hhmm(timestamp)
        night_active = is_night_hour(timestamp, night_start, night_end)

        created_alerts: List[Dict[str, Any]] = []
        restricted_triggered = False

        with get_db_connection(self.db_path) as conn:
            # RULE 1: RESTRICTED AREA INTRUSION (HIGH)
            if (
                rules_enabled.get("restricted_area_intrusion", True)
                and location in restricted_areas
                and (has_person or has_vehicle)
            ):
                subject = "vehicle" if has_vehicle and not has_person else primary_obj
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Restricted Area Intrusion",
                    description=(
                        f"Unauthorized {subject} detected in {location} at {hhmm}."
                    ),
                    location=location,
                    priority="HIGH",
                    detected_object=primary_obj,
                )
                if alert:
                    created_alerts.append(alert)
                restricted_triggered = True

            # RULE 2: PERSON AT MAIN GATE DURING NIGHT (MEDIUM)
            if (
                rules_enabled.get("night_person_main_gate", True)
                and location == "Main Gate"
                and has_person
                and night_active
            ):
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Person at Main Gate During Night",
                    description=(
                        f"Person detected at Main Gate during restricted hours ({hhmm})."
                    ),
                    location=location,
                    priority="MEDIUM",
                    detected_object="person",
                )
                if alert:
                    created_alerts.append(alert)

            # RULE 3: LOITERING DETECTION (HIGH) - requires multi-frame duration >= threshold
            if (
                rules_enabled.get("loitering_detection", True)
                and classification.get("loitering_detected")
            ):
                duration = classification.get("loitering_duration_minutes", 5)
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Possible Loitering Detected",
                    description=(
                        f"Possible loitering detected near {location} "
                        f"(observed over {duration} minutes)."
                    ),
                    location=location,
                    priority="HIGH",
                    detected_object="person",
                    dedup_active_by_title_loc=True,
                )
                if alert:
                    created_alerts.append(alert)

            # RULE 4: NIGHT-TIME VEHICLE ACTIVITY (MEDIUM)
            if (
                rules_enabled.get("night_vehicle_activity", True)
                and has_vehicle
                and night_active
                and not restricted_triggered
            ):
                vehicle_name = vehicles[0]
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Night-Time Vehicle Activity",
                    description=(
                        f"Vehicle ({vehicle_name}) detected at {location} "
                        f"between night monitoring hours ({hhmm})."
                    ),
                    location=location,
                    priority="MEDIUM",
                    detected_object=vehicle_name,
                )
                if alert:
                    created_alerts.append(alert)

            # Unauthorized / Suspicious non-restricted keywords
            event_type = classification.get("event_type")
            if event_type == "Unauthorized Entry" and not restricted_triggered:
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Unauthorized Entry Detected",
                    description=(
                        f"Unauthorized {primary_obj} activity detected at {location} ({hhmm})."
                    ),
                    location=location,
                    priority="HIGH",
                    detected_object=primary_obj,
                )
                if alert:
                    created_alerts.append(alert)
            elif event_type == "Suspicious Activity":
                alert = self._insert_alert(
                    conn,
                    frame_id=frame_id,
                    timestamp=timestamp,
                    title="Suspicious Activity Detected",
                    description=(
                        f"Suspicious {primary_obj} behavior observed at {location} ({hhmm})."
                    ),
                    location=location,
                    priority="MEDIUM",
                    detected_object=primary_obj,
                )
                if alert:
                    created_alerts.append(alert)

            # RULE 5: LOW DRONE BATTERY (HIGH operational alert)
            if rules_enabled.get("low_drone_battery", True) and telemetry is not None:
                battery = telemetry.get("battery")
                if battery is not None and int(battery) < battery_threshold:
                    drone_id = telemetry.get("drone_id", config.DEFAULT_DRONE_ID)
                    alert = self._insert_alert(
                        conn,
                        frame_id=frame_id,
                        timestamp=timestamp,
                        title="Drone Battery Critically Low",
                        description=(
                            f"Drone {drone_id} battery critically low at {battery}% "
                            f"(below {battery_threshold}% threshold)."
                        ),
                        location=location,
                        priority="HIGH",
                        detected_object="drone_battery",
                        dedup_active_by_title_loc=False,
                    )
                    if alert:
                        created_alerts.append(alert)

        return created_alerts

    def list_alerts(
        self,
        priority: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Retrieve security alerts filtered by priority and/or status."""
        query = "SELECT * FROM security_alerts WHERE 1=1"
        params: List[Any] = []
        if priority and priority.upper() in {"HIGH", "MEDIUM", "LOW"}:
            query += " AND priority = ?"
            params.append(priority.upper())
        if status and status.upper() in {"NEW", "ACKNOWLEDGED", "RESOLVED"}:
            query += " AND status = ?"
            params.append(status.upper())

        query += " ORDER BY alert_id DESC LIMIT ?"
        params.append(limit)

        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def update_alert_status(self, alert_id: int, new_status: str) -> Optional[Dict[str, Any]]:
        """Update an alert's status to ACKNOWLEDGED or RESOLVED."""
        allowed = {"NEW", "ACKNOWLEDGED", "RESOLVED"}
        normalized = new_status.strip().upper()
        if normalized not in allowed:
            raise ValueError(f"Invalid alert status: {new_status}")

        with get_db_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE security_alerts SET status = ? WHERE alert_id = ?",
                (normalized, alert_id),
            )
            row = conn.execute(
                "SELECT * FROM security_alerts WHERE alert_id = ?",
                (alert_id,),
            ).fetchone()
        return dict(row) if row else None

    def acknowledge_alert(self, alert_id: int) -> Optional[Dict[str, Any]]:
        """Mark an alert as ACKNOWLEDGED."""
        return self.update_alert_status(alert_id, "ACKNOWLEDGED")

    def resolve_alert(self, alert_id: int) -> Optional[Dict[str, Any]]:
        """Mark an alert as RESOLVED."""
        return self.update_alert_status(alert_id, "RESOLVED")
