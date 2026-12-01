"""
Video Frame Simulation, Sample Data Seeder, and Real Video (OpenCV) Processor.

Supports:
- MODE A: Simulated Video Mode (default, offline-safe, 16+ rich sample scenarios)
- MODE B: Real Video Mode (MP4/AVI upload with OpenCV frame extraction and optional YOLO)
"""

import logging
import os
import uuid
from typing import Any, Dict, List, Optional

import cv2

import config
from database.db import reset_and_seed_check
from modules.frame_indexer import FrameIndexer

logger = logging.getLogger(__name__)

# 16+ curated sample frames demonstrating every location, object type,
# daytime vs. night-time activity, restricted area intrusion, loitering sequence,
# and low battery warning.
SAMPLE_SCENARIO_FRAMES: List[Dict[str, Any]] = [
    {
        "timestamp": "2026-12-01 12:00:00",
        "location": "Garage",
        "description": "Blue Ford F150 truck parked near the garage.",
        "battery": 94,
        "altitude": 24.0,
        "speed": 4.8,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 12:01:00",
        "location": "Main Gate",
        "description": "A person standing near the main gate.",
        "battery": 91,
        "altitude": 25.0,
        "speed": 5.2,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 12:06:30",
        "location": "Main Gate",
        "description": "A person remaining near the main gate for several minutes.",
        "battery": 88,
        "altitude": 22.0,
        "speed": 1.2,
        "status": "Hovering",
    },
    {
        "timestamp": "2026-12-01 14:30:00",
        "location": "Parking Area",
        "description": "Two people walking near parked vehicles.",
        "battery": 84,
        "altitude": 28.0,
        "speed": 6.1,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 15:10:00",
        "location": "Parking Area",
        "description": "Silver Toyota Camry car parked in visitor lane.",
        "battery": 80,
        "altitude": 26.0,
        "speed": 4.5,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 16:45:00",
        "location": "Warehouse",
        "description": "White delivery truck unloading near warehouse bay.",
        "battery": 75,
        "altitude": 30.0,
        "speed": 5.0,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 18:00:00",
        "location": "Building Entrance",
        "description": "Red Honda motorcycle parked near the building entrance.",
        "battery": 71,
        "altitude": 21.0,
        "speed": 3.8,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 18:30:00",
        "location": "Perimeter Boundary",
        "description": "Person riding a bicycle along the perimeter boundary path.",
        "battery": 66,
        "altitude": 27.0,
        "speed": 7.2,
        "status": "Patrolling",
    },
    {
        "timestamp": "2026-12-01 19:15:00",
        "location": "Building Entrance",
        "description": "Shuttle bus stopped briefly outside building entrance.",
        "battery": 60,
        "altitude": 25.0,
        "speed": 4.0,
        "status": "Flying",
    },
    {
        "timestamp": "2026-12-01 23:45:00",
        "location": "Warehouse",
        "description": "A person walking near the warehouse entrance.",
        "battery": 54,
        "altitude": 23.0,
        "speed": 3.5,
        "status": "Night Patrol",
    },
    {
        "timestamp": "2026-12-01 23:55:00",
        "location": "Parking Area",
        "description": "Dark Chevrolet sedan driving slowly through parking area.",
        "battery": 49,
        "altitude": 26.0,
        "speed": 5.8,
        "status": "Night Patrol",
    },
    {
        "timestamp": "2026-12-02 00:01:00",
        "location": "Main Gate",
        "description": "A person standing near the main gate during late night hours.",
        "battery": 43,
        "altitude": 22.0,
        "speed": 1.5,
        "status": "Hovering",
    },
    {
        "timestamp": "2026-12-02 00:05:00",
        "location": "Restricted Area",
        "description": "A black car entering the restricted area.",
        "battery": 38,
        "altitude": 20.0,
        "speed": 8.4,
        "status": "Alert Tracking",
    },
    {
        "timestamp": "2026-12-02 01:20:00",
        "location": "Restricted Area",
        "description": "Person walking inside restricted area perimeter.",
        "battery": 31,
        "altitude": 19.0,
        "speed": 6.0,
        "status": "Alert Tracking",
    },
    {
        "timestamp": "2026-12-02 02:10:00",
        "location": "Garage",
        "description": "Red pickup truck exiting garage lane after midnight.",
        "battery": 24,
        "altitude": 24.0,
        "speed": 5.0,
        "status": "Night Patrol",
    },
    {
        "timestamp": "2026-12-02 02:18:00",
        "location": "Perimeter Boundary",
        "description": "Person patrolling along outer perimeter boundary.",
        "battery": 15,
        "altitude": 18.0,
        "speed": 3.2,
        "status": "Returning to Base",
    },
]


def seed_sample_data(db_path: Optional[str] = None) -> int:
    """
    Populate the SQLite database with initial sample telemetry, frames, detections,
    event logs, and alerts ONLY when the database has no existing frames.
    Returns the number of frames seeded (0 if already populated).
    """
    if not reset_and_seed_check(db_path):
        logger.info("Database already contains frame records; skipping sample seed.")
        return 0

    indexer = FrameIndexer(db_path=db_path, enable_yolo=False)
    seeded_count = 0
    for item in SAMPLE_SCENARIO_FRAMES:
        telemetry = {
            "drone_id": config.DEFAULT_DRONE_ID,
            "timestamp": item["timestamp"],
            "location": item["location"],
            "altitude": item["altitude"],
            "speed": item["speed"],
            "battery": item["battery"],
            "status": item["status"],
        }
        indexer.process_frame(
            description=item["description"],
            location=item["location"],
            timestamp=item["timestamp"],
            drone_id=config.DEFAULT_DRONE_ID,
            telemetry=telemetry,
        )
        seeded_count += 1

    logger.info("Seeded %d initial simulated drone frames into SQLite.", seeded_count)
    return seeded_count


class RealVideoProcessor:
    """
    Processes uploaded MP4/AVI videos using OpenCV frame extraction,
    saves extracted thumbnails, and runs object detection + indexing.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self.indexer = FrameIndexer(db_path=db_path, enable_yolo=True)

    @staticmethod
    def is_allowed_file(filename: str) -> bool:
        return (
            "." in filename
            and filename.rsplit(".", 1)[1].lower() in config.ALLOWED_VIDEO_EXTENSIONS
        )

    def process_video_file(
        self,
        video_path: str,
        location: str = "Main Gate",
        interval_seconds: int = config.DEFAULT_FRAME_INTERVAL_SECONDS,
        max_frames: int = 12,
        start_timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Extract frames at `interval_seconds` from `video_path` using OpenCV,
        run detection (YOLO if available, otherwise OpenCV frame metadata fallback),
        and index every extracted frame in SQLite.
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError(f"Unable to open video file: {video_path}")

        os.makedirs(config.EXTRACTED_FRAMES_FOLDER, exist_ok=True)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if fps <= 0:
            fps = 25.0
        frame_step = max(1, int(round(fps * max(1, interval_seconds))))

        capabilities = self.indexer.detector.get_capabilities()
        yolo_ready = capabilities["yolo_available"]

        from datetime import datetime, timedelta

        base_dt = (
            datetime.strptime(start_timestamp, "%Y-%m-%d %H:%M:%S")
            if start_timestamp
            else datetime.now()
        )

        extracted_results: List[Dict[str, Any]] = []
        frame_idx = 0
        saved_count = 0

        try:
            while saved_count < max_frames:
                ret, frame = cap.read()
                if not ret:
                    break

                if frame_idx % frame_step == 0:
                    offset_sec = int(round(frame_idx / fps))
                    frame_ts = (base_dt + timedelta(seconds=offset_sec)).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                    filename = f"frame_{uuid.uuid4().hex[:10]}.jpg"
                    abs_img_path = os.path.join(config.EXTRACTED_FRAMES_FOLDER, filename)
                    rel_img_path = f"extracted_frames/{filename}"

                    cv2.imwrite(abs_img_path, frame)

                    # Compute basic OpenCV brightness/resolution diagnostic for fallback clarity
                    height, width = frame.shape[:2]
                    mean_brightness = float(frame.mean())
                    brightness_note = (
                        "low-light scene" if mean_brightness < 70 else "daylight/lit scene"
                    )

                    if yolo_ready:
                        desc = (
                            f"Uploaded video frame #{saved_count + 1} ({width}x{height}, "
                            f"{brightness_note}) analyzed by YOLOv8 at {location}."
                        )
                    else:
                        desc = (
                            f"Uploaded video frame #{saved_count + 1} ({width}x{height}, "
                            f"{brightness_note}) extracted via OpenCV at {location}. "
                            f"YOLO unavailable; frame indexed without vision detections."
                        )

                    # Pass absolute path so YOLO can inspect the saved JPEG if available;
                    # store web-relative path for Flask static serving.
                    detections = self.indexer.detector.detect_frame(
                        description=desc if yolo_ready else "",
                        location=location,
                        image_path=abs_img_path,
                    )

                    # Index frame via indexer using web path, preserving any YOLO detections
                    result = self._index_extracted_frame(
                        description=desc,
                        location=location,
                        timestamp=frame_ts,
                        rel_img_path=rel_img_path,
                        detections=detections,
                    )
                    extracted_results.append(result)
                    saved_count += 1

                frame_idx += 1
        finally:
            cap.release()

        return {
            "frames_processed": len(extracted_results),
            "yolo_available": yolo_ready,
            "yolo_status": capabilities["yolo_status"],
            "results": extracted_results,
        }

    def _index_extracted_frame(
        self,
        description: str,
        location: str,
        timestamp: str,
        rel_img_path: str,
        detections: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Persist extracted real-video frame and precomputed detections."""
        from database.db import get_all_settings, get_db_connection

        settings = get_all_settings(self.db_path)
        telemetry = {
            "drone_id": config.DEFAULT_DRONE_ID,
            "timestamp": timestamp,
            "location": location,
            "altitude": 25.0,
            "speed": 0.0,
            "battery": 90,
            "status": "Video Upload Analysis",
        }
        telemetry_id = self.indexer.telemetry_processor.record_telemetry(telemetry)

        with get_db_connection(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO video_frames (
                    timestamp, location, description, image_path, drone_id, telemetry_id
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    location,
                    description,
                    rel_img_path,
                    config.DEFAULT_DRONE_ID,
                    telemetry_id,
                ),
            )
            frame_id = int(cursor.lastrowid)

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

        recent_person_ts = self.indexer._get_recent_consecutive_person_timestamps(
            location=location,
            current_timestamp=timestamp,
            exclude_frame_id=frame_id,
        )
        classification = self.indexer.classifier.classify(
            detections=detections,
            location=location,
            timestamp=timestamp,
            description=description,
            recent_person_timestamps=recent_person_ts,
            settings=settings,
        )
        event_type = classification["event_type"]
        detected_summary = (
            ", ".join(d.get("object", "unknown") for d in detections)
            if detections
            else "none"
        )

        with get_db_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO event_logs (
                    frame_id, timestamp, location, detected_object, event_type, description
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    frame_id,
                    timestamp,
                    location,
                    detected_summary,
                    event_type,
                    description,
                ),
            )

        alerts = self.indexer.alert_engine.evaluate_and_create_alerts(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            detections=detections,
            classification=classification,
            telemetry=telemetry,
            settings=settings,
        )

        abs_img_path = os.path.join(config.BASE_DIR, "static", rel_img_path)
        caption_res = self.indexer.vlm_captioner.generate_caption(
            image_path=abs_img_path,
            description=description,
            location=location,
            detections=detections,
        )
        context_summary = self.indexer.agent.context_manager.build_context_summary(
            current_location=location,
            current_event_type=event_type,
            current_frame_id=frame_id,
        )
        recommendation = self.indexer.agent.recommend_action(
            event_type=event_type,
            location=location,
            detections=detections,
            alerts=alerts,
            telemetry=telemetry,
        )
        self.indexer.agent.persist_frame_insight(
            frame_id=frame_id,
            vlm_caption=caption_res["caption"],
            vlm_backend=caption_res["backend"],
            context_summary=context_summary,
            recommendation=recommendation,
        )

        return {
            "frame_id": frame_id,
            "timestamp": timestamp,
            "location": location,
            "description": description,
            "image_path": rel_img_path,
            "detections": detections,
            "event_type": event_type,
            "alerts": alerts,
            "vlm_caption": caption_res["caption"],
            "vlm_backend": caption_res["backend"],
            "context_summary": context_summary,
            "recommendation": recommendation,
        }
