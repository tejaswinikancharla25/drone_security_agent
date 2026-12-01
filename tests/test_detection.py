"""Object detection test cases (TC01, TC02, and multi-class detection)."""

from modules.frame_indexer import FrameIndexer
from modules.object_detector import ObjectDetectorManager


def test_tc01_truck_detection(temp_db):
    """TC01: Blue Ford F150 truck at garage -> truck detected with attributes and logged."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="Blue Ford F150 truck parked near garage",
        location="Garage",
        timestamp="2026-12-01 12:00:00",
    )

    assert len(result["detections"]) >= 1
    det = result["detections"][0]
    assert det["object"] == "truck"
    assert det["vehicle_type"] == "truck"
    assert det["color"] == "blue"
    assert det["brand"] == "Ford"
    assert det["model"] == "F150"
    assert det["location"] == "Garage"
    assert det["confidence"] is None
    assert result["log_id"] > 0


def test_tc02_person_detection(temp_db):
    """TC02: Person standing near main gate -> person detected without fake confidence."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="Person standing near main gate",
        location="Main Gate",
        timestamp="2026-12-01 12:01:00",
    )

    assert len(result["detections"]) == 1
    det = result["detections"][0]
    assert det["object"] == "person"
    assert det["activity"] == "standing"
    assert det["location"] == "Main Gate"
    assert det["confidence"] is None


def test_supported_vehicle_types():
    """Verify detection of car, motorcycle, bicycle, and bus."""
    manager = ObjectDetectorManager(enable_yolo=False)
    assert manager.detect_frame("A black car entering the restricted area", "Restricted Area")[0]["object"] == "car"
    assert manager.detect_frame("Red Honda motorcycle parked at entrance", "Building Entrance")[0]["object"] == "motorcycle"
    assert manager.detect_frame("Cyclist riding a bicycle along perimeter", "Perimeter Boundary")[0]["object"] == "bicycle"
    assert manager.detect_frame("Shuttle bus stopped at building entrance", "Building Entrance")[0]["object"] == "bus"
