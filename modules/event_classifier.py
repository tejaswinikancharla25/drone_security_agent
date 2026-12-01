"""
Rule-based Event Classification engine.

Distinguishes ordinary daytime detections from security-relevant events such as:
- Restricted Zone Intrusion
- Loitering (requires multiple consecutive observations across >= N minutes; never single-frame)
- Night-Time Activity
- Unauthorized Entry / Suspicious Activity
- Vehicle Detection
- Person Detection
- Normal Activity
"""

import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import config
from modules.object_detector import VEHICLE_OBJECTS

logger = logging.getLogger(__name__)


def parse_timestamp(timestamp_str: str) -> Optional[datetime]:
    """
    Parse timestamps formatted as 'YYYY-MM-DD HH:MM:SS', 'YYYY-MM-DD HH:MM',
    'HH:MM:SS', or 'HH:MM'. Time-only strings default to a fixed reference date
    so consecutive durations can still be compared accurately.
    """
    if not timestamp_str:
        return None
    cleaned = timestamp_str.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            parsed_time = datetime.strptime(cleaned, fmt).time()
            return datetime.combine(datetime(2026, 12, 1).date(), parsed_time)
        except ValueError:
            continue
    return None


def is_night_hour(timestamp_str: str, night_start: int = 22, night_end: int = 5) -> bool:
    """
    Return True if the timestamp hour falls within configured night monitoring hours.
    Handles wrap-around windows like 22:00 -> 05:00 as well as daytime windows.
    """
    dt = parse_timestamp(timestamp_str)
    if dt is None:
        return False
    hour = dt.hour
    if night_start > night_end:
        return hour >= night_start or hour < night_end
    return night_start <= hour < night_end


class EventClassifier:
    """Classifies detected objects and context into security event categories."""

    SUSPICIOUS_KEYWORDS = (
        "climbing",
        "tampering",
        "forced",
        "break-in",
        "suspicious",
        "prowling",
        "cutting",
        "scaling",
    )
    UNAUTHORIZED_KEYWORDS = (
        "unauthorized",
        "trespassing",
        "breach",
        "forced entry",
    )

    def classify(
        self,
        detections: List[Dict[str, Any]],
        location: str,
        timestamp: str,
        description: str = "",
        recent_person_timestamps: Optional[List[str]] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Determine the primary event classification for a frame.

        Args:
            detections: Output from ObjectDetectorManager.
            location: Monitored zone name.
            timestamp: Frame timestamp string.
            description: Frame text description.
            recent_person_timestamps: Timestamps of prior consecutive frames at this
                same location where a person was observed (used for loitering detection).
                Single-frame inputs without prior consecutive observations will NOT
                trigger loitering.
            settings: Active security settings dictionary.
        """
        cfg = settings or config.DEFAULT_SECURITY_SETTINGS
        restricted_areas = set(cfg.get("restricted_areas", ["Restricted Area"]))
        night_start = int(cfg.get("night_start_hour", 22))
        night_end = int(cfg.get("night_end_hour", 5))
        loitering_minutes = float(cfg.get("loitering_duration_minutes", 5))

        object_names = [d.get("object", "") for d in detections]
        has_person = "person" in object_names
        has_vehicle = any(obj in VEHICLE_OBJECTS for obj in object_names)
        lower_desc = (description or "").lower()

        night_active = is_night_hour(timestamp, night_start, night_end)
        loitering_detected = False
        loitering_duration_min = 0.0

        # Loitering check: strictly requires >= 1 prior consecutive observation at the
        # same location spanning at least `loitering_minutes` (never from 1 frame alone).
        if has_person and recent_person_timestamps:
            current_dt = parse_timestamp(timestamp)
            prior_dts = [
                dt
                for ts in recent_person_timestamps
                if (dt := parse_timestamp(ts)) is not None
            ]
            if current_dt is not None and prior_dts:
                earliest_dt = min(prior_dts)
                diff_minutes = (current_dt - earliest_dt).total_seconds() / 60.0
                if diff_minutes >= loitering_minutes:
                    loitering_detected = True
                    loitering_duration_min = round(diff_minutes, 1)

        # Classification priority hierarchy
        if location in restricted_areas and (has_person or has_vehicle):
            event_type = "Restricted Zone Intrusion"
        elif any(re.search(rf"\b{kw}\b", lower_desc) for kw in self.UNAUTHORIZED_KEYWORDS):
            event_type = "Unauthorized Entry"
        elif loitering_detected:
            event_type = "Loitering"
        elif any(re.search(rf"\b{kw}\b", lower_desc) for kw in self.SUSPICIOUS_KEYWORDS):
            event_type = "Suspicious Activity"
        elif night_active and (has_person or has_vehicle):
            event_type = "Night-Time Activity"
        elif has_vehicle and not has_person:
            event_type = "Vehicle Detection"
        elif has_person:
            event_type = "Person Detection"
        else:
            event_type = "Normal Activity"

        return {
            "event_type": event_type,
            "is_night": night_active,
            "is_restricted": location in restricted_areas,
            "loitering_detected": loitering_detected,
            "loitering_duration_minutes": loitering_duration_min,
        }
