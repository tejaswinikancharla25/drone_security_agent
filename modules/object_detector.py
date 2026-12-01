"""
Modular AI Object Detection engine.

Supports:
1. RuleBasedTextDetector (default offline-safe simulated video text detector;
   never invents numerical confidence scores).
2. YOLOObjectDetector (optional Ultralytics YOLOv8 detector for real video frames;
   stores actual model confidence scores).
3. ObjectDetectorManager (extensible orchestrator supporting future models).
"""

import logging
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Canonical object categories required by the system
SUPPORTED_OBJECTS = {"person", "car", "truck", "motorcycle", "bicycle", "bus"}
VEHICLE_OBJECTS = {"car", "truck", "motorcycle", "bicycle", "bus"}

# COCO class name mapping for YOLO
YOLO_CLASS_MAP = {
    "person": "person",
    "bicycle": "bicycle",
    "car": "car",
    "motorcycle": "motorcycle",
    "bus": "bus",
    "truck": "truck",
}

KNOWN_COLORS = [
    "blue",
    "red",
    "black",
    "white",
    "silver",
    "gray",
    "grey",
    "green",
    "yellow",
    "orange",
    "brown",
    "dark",
    "navy",
]

KNOWN_BRANDS = {
    "ford": "Ford",
    "toyota": "Toyota",
    "honda": "Honda",
    "chevrolet": "Chevrolet",
    "chevy": "Chevrolet",
    "bmw": "BMW",
    "tesla": "Tesla",
    "volvo": "Volvo",
    "mercedes": "Mercedes",
    "hyundai": "Hyundai",
    "nissan": "Nissan",
    "kia": "Kia",
    "jeep": "Jeep",
    "yamaha": "Yamaha",
    "kawasaki": "Kawasaki",
    "suzuki": "Suzuki",
}

KNOWN_MODELS = {
    "f150": "F150",
    "f-150": "F150",
    "camry": "Camry",
    "corolla": "Corolla",
    "civic": "Civic",
    "accord": "Accord",
    "silverado": "Silverado",
    "model 3": "Model 3",
    "model y": "Model Y",
    "mustang": "Mustang",
    "hilux": "Hilux",
    "sprinter": "Sprinter",
    "ninja": "Ninja",
}

ACTIVITY_KEYWORDS = [
    ("remaining", "remaining"),
    ("loitering", "loitering"),
    ("standing", "standing"),
    ("walking", "walking"),
    ("running", "running"),
    ("entering", "entering"),
    ("exiting", "exiting"),
    ("driving", "driving"),
    ("parked", "parked"),
    ("stopped", "stopped"),
    ("cycling", "cycling"),
    ("riding", "riding"),
    ("climbing", "climbing"),
    ("waiting", "waiting"),
]


class BaseObjectDetector(ABC):
    """Abstract base class so additional AI detectors can be plugged in easily."""

    name: str = "base"

    @abstractmethod
    def detect(
        self,
        description: Optional[str] = None,
        location: Optional[str] = None,
        image_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return a list of structured detection dictionaries."""


class RuleBasedTextDetector(BaseObjectDetector):
    """
    Rule-driven text parser for simulated video frame descriptions.
    Never fabricates numerical confidence scores (confidence is always None).
    """

    name = "rule_based_text"

    # Ordered patterns so specific vehicle types (truck, motorcycle, bicycle, bus)
    # take precedence over generic terms like "vehicle".
    OBJECT_PATTERNS = [
        ("truck", [r"\btrucks?\b", r"\bpickup\b", r"\blorry\b", r"\bf-?150\b", r"\bsilverado\b"]),
        ("motorcycle", [r"\bmotorcycles?\b", r"\bmotorbikes?\b", r"\bscooters?\b"]),
        ("bicycle", [r"\bbicycles?\b", r"\bbikes?\b", r"\bcyclists?\b"]),
        ("bus", [r"\bbuses\b", r"\bbus\b", r"\bcoach\b"]),
        ("car", [r"\bcars?\b", r"\bsedans?\b", r"\bsuvs?\b", r"\bhatchbacks?\b", r"\bvans?\b"]),
        ("person", [r"\bpersons?\b", r"\bpeople\b", r"\bpedestrians?\b", r"\bindividuals?\b", r"\bman\b", r"\bwoman\b", r"\bintruder\b", r"\bguard\b", r"\bdriver\b"]),
    ]

    def detect(
        self,
        description: Optional[str] = None,
        location: Optional[str] = None,
        image_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not description:
            return []

        text = description.strip()
        lower = text.lower()

        # Ignore passive background mentions such as "near parked vehicles" when a
        # primary subject (e.g., "Two people walking...") is described.
        primary_text = re.split(r"\bnear\b|\bby\b|\bbehind\b|\boutside\b", lower, maxsplit=1)[0]

        detected_types: List[str] = []
        for obj_name, patterns in self.OBJECT_PATTERNS:
            if any(re.search(pattern, primary_text) for pattern in patterns):
                if obj_name not in detected_types:
                    detected_types.append(obj_name)

        # Fallback: scan full sentence if primary clause had no direct object noun
        if not detected_types:
            for obj_name, patterns in self.OBJECT_PATTERNS:
                if any(re.search(pattern, lower) for pattern in patterns):
                    if obj_name not in detected_types:
                        detected_types.append(obj_name)

        # Generic "vehicle" fallback when no specific vehicle noun was matched
        if not detected_types and re.search(r"\bvehicles?\b", lower):
            detected_types.append("car")

        color = self._extract_color(lower)
        brand = self._extract_brand(lower)
        model = self._extract_model(lower)
        activity = self._extract_activity(lower)

        results: List[Dict[str, Any]] = []
        for obj_name in detected_types:
            item: Dict[str, Any] = {
                "object": obj_name,
                "location": location,
                "confidence": None,  # Never invent confidence for simulated text
            }
            if obj_name in VEHICLE_OBJECTS:
                item["vehicle_type"] = obj_name
                if color:
                    item["color"] = color
                if brand:
                    item["brand"] = brand
                if model:
                    item["model"] = model
            if activity:
                item["activity"] = activity
            results.append(item)

        return results

    @staticmethod
    def _extract_color(lower: str) -> Optional[str]:
        for color in KNOWN_COLORS:
            if re.search(rf"\b{re.escape(color)}\b", lower):
                return "gray" if color == "grey" else color
        return None

    @staticmethod
    def _extract_brand(lower: str) -> Optional[str]:
        for key, canonical in KNOWN_BRANDS.items():
            if re.search(rf"\b{re.escape(key)}\b", lower):
                return canonical
        return None

    @staticmethod
    def _extract_model(lower: str) -> Optional[str]:
        for key, canonical in KNOWN_MODELS.items():
            if re.search(rf"\b{re.escape(key)}\b", lower):
                return canonical
        return None

    @staticmethod
    def _extract_activity(lower: str) -> Optional[str]:
        for keyword, activity in ACTIVITY_KEYWORDS:
            if re.search(rf"\b{re.escape(keyword)}\b", lower):
                return activity
        return None


class YOLOObjectDetector(BaseObjectDetector):
    """
    Optional Ultralytics YOLOv8 detector for real image/video frames.
    Gracefully disables itself when `ultralytics` or model weights are unavailable.
    """

    name = "yolo_v8n"

    def __init__(self, model_name: str = "yolov8n.pt"):
        self.model_name = model_name
        self.model = None
        self.available = False
        self.status_message = "YOLO not initialized."
        self._try_load_model()

    def _try_load_model(self) -> None:
        try:
            from ultralytics import YOLO  # type: ignore

            self.model = YOLO(self.model_name)
            self.available = True
            self.status_message = f"YOLO model '{self.model_name}' loaded."
            logger.info(self.status_message)
        except ImportError:
            self.available = False
            self.status_message = (
                "Ultralytics YOLO package is not installed. "
                "Running in offline-safe simulated/OpenCV fallback mode."
            )
            logger.info(self.status_message)
        except Exception as exc:
            self.available = False
            self.status_message = (
                f"YOLO model unavailable ({exc}). Using fallback detection."
            )
            logger.warning(self.status_message)

    def detect(
        self,
        description: Optional[str] = None,
        location: Optional[str] = None,
        image_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if not self.available or not self.model or not image_path:
            return []

        detections: List[Dict[str, Any]] = []
        try:
            predictions = self.model(image_path, verbose=False)
            for pred in predictions:
                names = pred.names
                for box in pred.boxes:
                    cls_id = int(box.cls[0])
                    raw_name = str(names.get(cls_id, "")).lower()
                    mapped = YOLO_CLASS_MAP.get(raw_name)
                    if mapped:
                        conf = round(float(box.conf[0]), 4)
                        entry: Dict[str, Any] = {
                            "object": mapped,
                            "location": location,
                            "activity": "detected_in_video",
                            "confidence": conf,
                        }
                        if mapped in VEHICLE_OBJECTS:
                            entry["vehicle_type"] = mapped
                        detections.append(entry)
        except Exception as exc:
            logger.error("YOLO inference failed on %s: %s", image_path, exc)
        return detections


class ObjectDetectorManager:
    """
    Modular AI detection facade.
    Uses YOLO when real image frames are provided and YOLO is available;
    falls back cleanly to RuleBasedTextDetector for simulated descriptions or offline runs.
    """

    def __init__(self, enable_yolo: bool = True):
        self.text_detector = RuleBasedTextDetector()
        self.yolo_detector = YOLOObjectDetector() if enable_yolo else None
        self.custom_detectors: List[BaseObjectDetector] = []

    def register_detector(self, detector: BaseObjectDetector) -> None:
        """Register an additional future AI detector."""
        self.custom_detectors.append(detector)

    def get_capabilities(self) -> Dict[str, Any]:
        """Return detector availability info for the dashboard and diagnostics."""
        yolo_available = bool(self.yolo_detector and self.yolo_detector.available)
        yolo_msg = (
            self.yolo_detector.status_message
            if self.yolo_detector
            else "YOLO disabled by configuration."
        )
        return {
            "text_detector_available": True,
            "yolo_available": yolo_available,
            "yolo_status": yolo_msg,
            "custom_detectors": [d.name for d in self.custom_detectors],
        }

    def detect_frame(
        self,
        description: Optional[str] = None,
        location: Optional[str] = None,
        image_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run object detection on a video frame (real image or simulated description).
        """
        if image_path and self.yolo_detector and self.yolo_detector.available:
            yolo_results = self.yolo_detector.detect(
                description=description, location=location, image_path=image_path
            )
            if yolo_results:
                return yolo_results

        # Simulated mode or fallback when YOLO is unavailable / detects nothing
        detections = self.text_detector.detect(
            description=description, location=location, image_path=image_path
        )

        # Allow any registered future detectors to contribute
        for detector in self.custom_detectors:
            extra = detector.detect(
                description=description, location=location, image_path=image_path
            )
            detections.extend(extra)

        return detections
