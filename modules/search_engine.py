"""
Frame-by-Frame SQL Search Engine & Dashboard Analytics.

All queries are strictly parameterized to prevent SQL injection.
"""

import logging
import re
from typing import Any, Dict, List, Optional

from database.db import get_db_connection
from modules.telemetry_processor import TelemetryProcessor

logger = logging.getLogger(__name__)

TIME_ONLY_RE = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")


def _normalize_time_only(val: str, is_end: bool = False) -> str:
    """Convert 'HH:MM' to 'HH:MM:00' (or 'HH:MM:59' for end bounds)."""
    val = val.strip()
    if len(val) == 5:
        return f"{val}:59" if is_end else f"{val}:00"
    return val


class SearchEngine:
    """Provides indexed SQLite searches, frame detail lookup, and dashboard metrics."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def search_frames(
        self,
        object_name: Optional[str] = None,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        event_type: Optional[str] = None,
        keyword: Optional[str] = None,
        priority: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Search indexed video frames by object, location, timestamp/time-of-day range,
        event classification, keyword, or alert priority.
        """
        query = """
            SELECT
                vf.frame_id,
                vf.timestamp,
                vf.location,
                vf.description,
                vf.image_path,
                vf.drone_id,
                vf.telemetry_id,
                COALESCE(GROUP_CONCAT(DISTINCT do.object_name), 'none') AS detected_objects,
                COALESCE(MAX(el.event_type), 'Normal Activity') AS event_type,
                COALESCE(
                    MAX(CASE sa.priority WHEN 'HIGH' THEN 3 WHEN 'MEDIUM' THEN 2 WHEN 'LOW' THEN 1 ELSE 0 END),
                    0
                ) AS priority_rank,
                CASE
                    WHEN SUM(CASE WHEN sa.status = 'NEW' THEN 1 ELSE 0 END) > 0 THEN 'NEW'
                    WHEN SUM(CASE WHEN sa.status = 'ACKNOWLEDGED' THEN 1 ELSE 0 END) > 0 THEN 'ACKNOWLEDGED'
                    WHEN SUM(CASE WHEN sa.status = 'RESOLVED' THEN 1 ELSE 0 END) > 0 THEN 'RESOLVED'
                    ELSE 'NONE'
                END AS alert_status
            FROM video_frames vf
            LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
            LEFT JOIN event_logs el ON el.frame_id = vf.frame_id
            LEFT JOIN security_alerts sa ON sa.frame_id = vf.frame_id
            WHERE 1=1
        """
        params: List[Any] = []

        if object_name and object_name.strip():
            query += """
                AND EXISTS (
                    SELECT 1 FROM detected_objects d_sub
                    WHERE d_sub.frame_id = vf.frame_id
                    AND LOWER(d_sub.object_name) LIKE LOWER(?)
                )
            """
            params.append(f"%{object_name.strip()}%")

        if location and location.strip():
            query += " AND LOWER(vf.location) = LOWER(?)"
            params.append(location.strip())

        if event_type and event_type.strip():
            query += """
                AND EXISTS (
                    SELECT 1 FROM event_logs el_sub
                    WHERE el_sub.frame_id = vf.frame_id
                    AND LOWER(el_sub.event_type) LIKE LOWER(?)
                )
            """
            params.append(f"%{event_type.strip()}%")

        if priority and priority.strip():
            query += """
                AND EXISTS (
                    SELECT 1 FROM security_alerts sa_sub
                    WHERE sa_sub.frame_id = vf.frame_id
                    AND UPPER(sa_sub.priority) = UPPER(?)
                )
            """
            params.append(priority.strip())

        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            query += """
                AND (
                    LOWER(vf.description) LIKE LOWER(?)
                    OR EXISTS (
                        SELECT 1 FROM detected_objects dk
                        WHERE dk.frame_id = vf.frame_id
                        AND (
                            LOWER(COALESCE(dk.brand, '')) LIKE LOWER(?)
                            OR LOWER(COALESCE(dk.model, '')) LIKE LOWER(?)
                            OR LOWER(COALESCE(dk.color, '')) LIKE LOWER(?)
                        )
                    )
                )
            """
            params.extend([kw, kw, kw, kw])

        # Time range handling: supports both full datetimes and HH:MM time-of-day windows
        start_clean = start_time.strip() if start_time else ""
        end_clean = end_time.strip() if end_time else ""

        if start_clean and end_clean and TIME_ONLY_RE.match(start_clean) and TIME_ONLY_RE.match(end_clean):
            s_t = _normalize_time_only(start_clean, is_end=False)
            e_t = _normalize_time_only(end_clean, is_end=True)
            # Extract HH:MM:SS from either 'YYYY-MM-DD HH:MM:SS' or 'HH:MM:SS'
            time_expr = "CASE WHEN length(vf.timestamp) >= 8 THEN substr(vf.timestamp, -8) ELSE vf.timestamp END"
            if s_t <= e_t:
                query += f" AND ({time_expr}) >= ? AND ({time_expr}) <= ?"
                params.extend([s_t, e_t])
            else:
                # Overnight window such as 22:00 to 05:00
                query += f" AND (({time_expr}) >= ? OR ({time_expr}) <= ?)"
                params.extend([s_t, e_t])
        else:
            if start_clean:
                if TIME_ONLY_RE.match(start_clean):
                    s_t = _normalize_time_only(start_clean, is_end=False)
                    query += " AND (CASE WHEN length(vf.timestamp) >= 8 THEN substr(vf.timestamp, -8) ELSE vf.timestamp END) >= ?"
                    params.append(s_t)
                else:
                    query += " AND vf.timestamp >= ?"
                    params.append(start_clean)
            if end_clean:
                if TIME_ONLY_RE.match(end_clean):
                    e_t = _normalize_time_only(end_clean, is_end=True)
                    query += " AND (CASE WHEN length(vf.timestamp) >= 8 THEN substr(vf.timestamp, -8) ELSE vf.timestamp END) <= ?"
                    params.append(e_t)
                else:
                    query += " AND vf.timestamp <= ?"
                    params.append(end_clean)

        query += """
            GROUP BY vf.frame_id
            ORDER BY vf.timestamp DESC, vf.frame_id DESC
            LIMIT ?
        """
        params.append(limit)

        rank_to_priority = {3: "HIGH", 2: "MEDIUM", 1: "LOW", 0: "NONE"}
        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()

        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            rank = item.pop("priority_rank", 0)
            item["alert_priority"] = rank_to_priority.get(rank, "NONE")
            results.append(item)
        return results

    def quick_preset(self, preset: str) -> List[Dict[str, Any]]:
        """Execute one of the predefined forensic search presets."""
        preset_key = (preset or "").strip().lower()
        if preset_key == "trucks":
            return self.search_frames(object_name="truck")
        if preset_key == "people":
            return self.search_frames(object_name="person")
        if preset_key == "main_gate":
            return self.search_frames(location="Main Gate")
        if preset_key == "midnight":
            return self.search_frames(start_time="00:00", end_time="05:00")
        if preset_key == "high_alerts":
            return self.search_frames(priority="HIGH")
        if preset_key == "restricted_area":
            return self.search_frames(location="Restricted Area")
        return self.search_frames()

    def get_frame_details(self, frame_id: int) -> Optional[Dict[str, Any]]:
        """Retrieve complete correlated data for a single indexed frame."""
        with get_db_connection(self.db_path) as conn:
            frame_row = conn.execute(
                "SELECT * FROM video_frames WHERE frame_id = ?",
                (frame_id,),
            ).fetchone()
            if frame_row is None:
                return None

            frame = dict(frame_row)
            telemetry = None
            if frame.get("telemetry_id"):
                t_row = conn.execute(
                    "SELECT * FROM drone_telemetry WHERE id = ?",
                    (frame["telemetry_id"],),
                ).fetchone()
                if t_row:
                    telemetry = dict(t_row)
                    telemetry["is_demo_coordinates"] = True

            det_rows = conn.execute(
                "SELECT * FROM detected_objects WHERE frame_id = ?",
                (frame_id,),
            ).fetchall()
            log_rows = conn.execute(
                "SELECT * FROM event_logs WHERE frame_id = ?",
                (frame_id,),
            ).fetchall()
            alert_rows = conn.execute(
                "SELECT * FROM security_alerts WHERE frame_id = ?",
                (frame_id,),
            ).fetchall()
            insight_row = conn.execute(
                "SELECT * FROM agent_insights WHERE frame_id = ?",
                (frame_id,),
            ).fetchone()

        return {
            "frame": frame,
            "telemetry": telemetry,
            "detections": [dict(r) for r in det_rows],
            "event_logs": [dict(r) for r in log_rows],
            "alerts": [dict(r) for r in alert_rows],
            "insight": dict(insight_row) if insight_row else None,
            "coordinates": TelemetryProcessor.get_location_coordinates(frame["location"]),
        }

    def get_event_logs(
        self,
        event_type: Optional[str] = None,
        location: Optional[str] = None,
        sort_by: str = "log_id",
        sort_dir: str = "DESC",
        limit: int = 150,
    ) -> List[Dict[str, Any]]:
        """Return chronological event logs with safe column sorting."""
        allowed_sort = {
            "log_id": "log_id",
            "timestamp": "timestamp",
            "location": "location",
            "detected_object": "detected_object",
            "event_type": "event_type",
        }
        col = allowed_sort.get(sort_by, "log_id")
        direction = "ASC" if str(sort_dir).upper() == "ASC" else "DESC"

        query = "SELECT * FROM event_logs WHERE 1=1"
        params: List[Any] = []

        if event_type and event_type.strip():
            query += " AND LOWER(event_type) = LOWER(?)"
            params.append(event_type.strip())
        if location and location.strip():
            query += " AND LOWER(location) = LOWER(?)"
            params.append(location.strip())

        query += f" ORDER BY {col} {direction} LIMIT ?"
        params.append(limit)

        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_dashboard_stats(self) -> Dict[str, Any]:
        """Compute all overview KPIs and Chart.js datasets directly from SQLite."""
        with get_db_connection(self.db_path) as conn:
            total_frames = conn.execute(
                "SELECT COUNT(*) AS cnt FROM video_frames"
            ).fetchone()["cnt"]
            total_objects = conn.execute(
                "SELECT COUNT(*) AS cnt FROM detected_objects"
            ).fetchone()["cnt"]
            total_alerts = conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_alerts"
            ).fetchone()["cnt"]
            high_alerts = conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_alerts WHERE priority = 'HIGH'"
            ).fetchone()["cnt"]
            active_alerts = conn.execute(
                "SELECT COUNT(*) AS cnt FROM security_alerts WHERE status != 'RESOLVED'"
            ).fetchone()["cnt"]
            active_drones = conn.execute(
                "SELECT COUNT(DISTINCT drone_id) AS cnt FROM drone_telemetry"
            ).fetchone()["cnt"]

            latest_tel_row = conn.execute(
                "SELECT * FROM drone_telemetry ORDER BY id DESC LIMIT 1"
            ).fetchone()

            # Object distribution chart
            obj_rows = conn.execute(
                """
                SELECT object_name, COUNT(*) AS cnt
                FROM detected_objects
                GROUP BY object_name
                ORDER BY cnt DESC
                """
            ).fetchall()

            # Alerts by priority chart
            prio_rows = conn.execute(
                """
                SELECT priority, COUNT(*) AS cnt
                FROM security_alerts
                GROUP BY priority
                """
            ).fetchall()

            # Events by location chart
            loc_rows = conn.execute(
                """
                SELECT location, COUNT(*) AS cnt
                FROM video_frames
                GROUP BY location
                ORDER BY cnt DESC
                """
            ).fetchall()

            # Events over time (grouped by HH:00 bucket)
            time_rows = conn.execute(
                """
                SELECT
                    CASE
                        WHEN length(timestamp) >= 8 THEN substr(substr(timestamp, -8), 1, 2) || ':00'
                        ELSE substr(timestamp, 1, 2) || ':00'
                    END AS hour_bucket,
                    COUNT(*) AS cnt
                FROM video_frames
                GROUP BY hour_bucket
                ORDER BY hour_bucket ASC
                """
            ).fetchall()

        latest_telemetry = dict(latest_tel_row) if latest_tel_row else None
        if latest_telemetry:
            latest_telemetry["is_demo_coordinates"] = True

        prio_map = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for row in prio_rows:
            prio_map[row["priority"]] = row["cnt"]

        return {
            "kpis": {
                "total_frames": total_frames,
                "total_objects": total_objects,
                "total_alerts": total_alerts,
                "high_priority_alerts": high_alerts,
                "active_alerts": active_alerts,
                "active_drones": active_drones,
                "current_battery": latest_telemetry["battery"] if latest_telemetry else 100,
            },
            "latest_telemetry": latest_telemetry,
            "charts": {
                "object_distribution": {
                    "labels": [r["object_name"].title() for r in obj_rows],
                    "values": [r["cnt"] for r in obj_rows],
                },
                "alerts_by_priority": {
                    "labels": ["HIGH", "MEDIUM", "LOW"],
                    "values": [prio_map["HIGH"], prio_map["MEDIUM"], prio_map["LOW"]],
                },
                "events_by_location": {
                    "labels": [r["location"] for r in loc_rows],
                    "values": [r["cnt"] for r in loc_rows],
                },
                "events_over_time": {
                    "labels": [r["hour_bucket"] for r in time_rows],
                    "values": [r["cnt"] for r in time_rows],
                },
            },
        }
