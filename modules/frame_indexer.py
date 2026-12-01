"""
Frame Indexing Pipeline.

Connects telemetry recording, frame metadata storage, AI object detection,
consecutive-observation loitering context, event classification, event logging,
and security alert evaluation into a single atomic processing pipeline.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import config
from database.db import get_all_settings, get_db_connection
from modules.alert_engine import AlertEngine
from modules.event_classifier import EventClassifier, parse_timestamp
from modules.object_detector import ObjectDetectorManager
from modules.security_agent import SecurityAnalystAgent
from modules.telemetry_processor import TelemetryProcessor
from modules.vlm_captioner import VLMCaptionerManager

logger = logging.getLogger(__name__)


class FrameIndexer:
    """Processes and indexes individual video frames into SQLite."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        enable_yolo: bool = True,
        enable_blip: bool = False,
    ):
        self.db_path = db_path
        self.telemetry_processor = TelemetryProcessor(db_path=db_path)
        self.detector = ObjectDetectorManager(enable_yolo=enable_yolo)
        self.vlm_captioner = VLMCaptionerManager(enable_blip=enable_blip)
        self.classifier = EventClassifier()
        self.alert_engine = AlertEngine(db_path=db_path)
        self.agent = SecurityAnalystAgent(db_path=db_path)

    def _get_recent_consecutive_person_timestamps(
        self,
        location: str,
        current_timestamp: str,
        exclude_frame_id: Optional[int] = None,
        lookback_limit: int = 10,
    ) -> List[str]:
        """
        Inspect recent frames in SQLite to find consecutive person detections at
        `location` without interruption by another location or non-person gap.
        Returns timestamps of the contiguous streak ending before the current frame.
        """
        current_dt = parse_timestamp(current_timestamp)
        with get_db_connection(self.db_path) as conn:
            if exclude_frame_id is not None:
                rows = conn.execute(
                    """
                    SELECT vf.frame_id, vf.timestamp, vf.location,
                           GROUP_CONCAT(do.object_name) AS objects
                    FROM video_frames vf
                    LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
                    WHERE vf.frame_id < ?
                    GROUP BY vf.frame_id
                    ORDER BY vf.frame_id DESC
                    LIMIT ?
                    """,
                    (exclude_frame_id, lookback_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT vf.frame_id, vf.timestamp, vf.location,
                           GROUP_CONCAT(do.object_name) AS objects
                    FROM video_frames vf
                    LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
                    GROUP BY vf.frame_id
                    ORDER BY vf.frame_id DESC
                    LIMIT ?
                    """,
                    (lookback_limit,),
                ).fetchall()

        streak_timestamps: List[str] = []
        for row in rows:
            if row["location"] != location:
                break
            objects = (row["objects"] or "").split(",")
            if "person" not in objects:
                break
            row_dt = parse_timestamp(row["timestamp"])
            if current_dt is not None and row_dt is not None:
                # Ignore future timestamps or observations > 2 hours old
                delta_min = (current_dt - row_dt).total_seconds() / 60.0
                if delta_min < 0 or delta_min > 120:
                    break
            streak_timestamps.append(row["timestamp"])
        return streak_timestamps

    def process_frame(
        self,
        description: str,
        location: str,
        timestamp: Optional[str] = None,
        drone_id: Optional[str] = None,
        telemetry: Optional[Dict[str, Any]] = None,
        image_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Run the complete analysis pipeline on a single frame and persist all results.
        """
        ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        active_drone_id = drone_id or (
            telemetry.get("drone_id") if telemetry else config.DEFAULT_DRONE_ID
        )
        settings = get_all_settings(self.db_path)

        # 1. Telemetry persistence / correlation
        telemetry_id: Optional[int] = None
        telemetry_payload = dict(telemetry) if telemetry else {
            "drone_id": active_drone_id,
            "timestamp": ts,
            "location": location,
            "altitude": 25.0,
            "speed": 4.5,
            "battery": 85,
            "status": "Flying",
        }
        telemetry_payload.setdefault("drone_id", active_drone_id)
        telemetry_payload.setdefault("timestamp", ts)
        telemetry_payload.setdefault("location", location)
        if "id" in telemetry_payload and telemetry_payload["id"] is not None:
            telemetry_id = int(telemetry_payload["id"])
        else:
            telemetry_id = self.telemetry_processor.record_telemetry(telemetry_payload)

        # 2. Insert video frame record
        with get_db_connection(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO video_frames (
                    timestamp, location, description, image_path, drone_id, telemetry_id
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ts, location, description, image_path, active_drone_id, telemetry_id),
            )
            frame_id = int(cursor.lastrowid)

        # 3. Run AI object detection
        detections = self.detector.detect_frame(
            description=description,
            location=location,
            image_path=image_path,
        )

        # 4. Query consecutive person streak BEFORE inserting current frame detections
        #    (so a single isolated frame never triggers loitering!)
        recent_person_ts = self._get_recent_consecutive_person_timestamps(
            location=location,
            current_timestamp=ts,
            exclude_frame_id=frame_id,
        )

        # 5. Store detected objects
        with get_db_connection(self.db_path) as conn:
            for det in detections:
                conn.execute(
                    """
                    INSERT INTO detected_objects (
                        frame_id, object_name, color, brand, model, activity, confidence
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        frame_id,
                        det.get("object", "unknown"),
                        det.get("color"),
                        det.get("brand"),
                        det.get("model"),
                        det.get("activity"),
                        det.get("confidence"),
                    ),
                )

        # 6. Event Classification
        classification = self.classifier.classify(
            detections=detections,
            location=location,
            timestamp=ts,
            description=description,
            recent_person_timestamps=recent_person_ts,
            settings=settings,
        )
        event_type = classification["event_type"]

        # 7. Store Event Log
        detected_obj_summary = (
            ", ".join(d.get("object", "unknown") for d in detections)
            if detections
            else "none"
        )
        with get_db_connection(self.db_path) as conn:
            log_cursor = conn.execute(
                """
                INSERT INTO event_logs (
                    frame_id, timestamp, location, detected_object, event_type, description
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    frame_id,
                    ts,
                    location,
                    detected_obj_summary,
                    event_type,
                    description,
                ),
            )
            log_id = int(log_cursor.lastrowid)

        # 8. Evaluate Security Rules & Generate Alerts
        alerts = self.alert_engine.evaluate_and_create_alerts(
            frame_id=frame_id,
            timestamp=ts,
            location=location,
            detections=detections,
            classification=classification,
            telemetry=telemetry_payload,
            settings=settings,
        )

        # 9. Generate VLM/Scene Caption, Rolling Context & Agent Recommendation
        caption_res = self.vlm_captioner.generate_caption(
            image_path=image_path,
            description=description,
            location=location,
            detections=detections,
        )
        context_summary = self.agent.context_manager.build_context_summary(
            current_location=location,
            current_event_type=event_type,
            current_frame_id=frame_id,
        )
        recommendation = self.agent.recommend_action(
            event_type=event_type,
            location=location,
            detections=detections,
            alerts=alerts,
            telemetry=telemetry_payload,
        )
        self.agent.persist_frame_insight(
            frame_id=frame_id,
            vlm_caption=caption_res["caption"],
            vlm_backend=caption_res["backend"],
            context_summary=context_summary,
            recommendation=recommendation,
        )

        return {
            "frame_id": frame_id,
            "timestamp": ts,
            "location": location,
            "description": description,
            "image_path": image_path,
            "drone_id": active_drone_id,
            "telemetry_id": telemetry_id,
            "telemetry": telemetry_payload,
            "detections": detections,
            "classification": classification,
            "event_type": event_type,
            "log_id": log_id,
            "alerts": alerts,
            "alert_status": alerts[0]["priority"] if alerts else "NONE",
            "vlm_caption": caption_res["caption"],
            "vlm_backend": caption_res["backend"],
            "context_summary": context_summary,
            "recommendation": recommendation,
        }
