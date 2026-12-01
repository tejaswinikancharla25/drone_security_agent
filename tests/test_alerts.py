"""Security alert rule engine test cases (TC03, TC04, TC05, TC06, TC11, TC12)."""

from modules.alert_engine import AlertEngine
from modules.frame_indexer import FrameIndexer


def test_tc03_restricted_area_intrusion(temp_db):
    """TC03: Vehicle entering restricted area -> HIGH priority alert."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="A black car entering the restricted area.",
        location="Restricted Area",
        timestamp="2026-12-01 15:00:00",
    )

    assert result["event_type"] == "Restricted Zone Intrusion"
    assert len(result["alerts"]) == 1
    assert result["alerts"][0]["priority"] == "HIGH"
    assert result["alerts"][0]["location"] == "Restricted Area"


def test_tc04_night_time_activity(temp_db):
    """TC04: Person at main gate at 00:01 -> MEDIUM priority alert."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="A person standing near the main gate.",
        location="Main Gate",
        timestamp="2026-12-02 00:01:00",
    )

    assert result["event_type"] == "Night-Time Activity"
    assert len(result["alerts"]) == 1
    assert result["alerts"][0]["priority"] == "MEDIUM"


def test_tc05_loitering_requires_consecutive_observations(temp_db):
    """
    TC05: Person remaining at the same location for >= 5 minutes -> HIGH priority alert.
    Single isolated frame must NOT trigger loitering.
    """
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)

    # First observation (single frame): should NOT trigger loitering
    first = indexer.process_frame(
        description="A person standing near the main gate.",
        location="Main Gate",
        timestamp="2026-12-01 12:01:00",
    )
    assert first["classification"]["loitering_detected"] is False
    assert len(first["alerts"]) == 0

    # Second observation 5+ minutes later at same location: triggers HIGH loitering alert
    second = indexer.process_frame(
        description="A person remaining near the main gate for 5 minutes.",
        location="Main Gate",
        timestamp="2026-12-01 12:06:30",
    )
    assert second["classification"]["loitering_detected"] is True
    assert second["event_type"] == "Loitering"
    assert any(a["priority"] == "HIGH" and "Loitering" in a["title"] for a in second["alerts"])


def test_tc06_normal_activity_no_alert(temp_db):
    """TC06: Blue truck at garage at 12:00 -> log created without security alert."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="Blue Ford F150 truck parked near the garage.",
        location="Garage",
        timestamp="2026-12-01 12:00:00",
    )

    assert result["event_type"] == "Vehicle Detection"
    assert result["log_id"] > 0
    assert result["alerts"] == []


def test_tc11_low_drone_battery(temp_db):
    """TC11: Drone battery = 15% -> HIGH operational alert generated."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="Routine perimeter check.",
        location="Perimeter Boundary",
        timestamp="2026-12-01 13:00:00",
        telemetry={
            "drone_id": "DRONE_001",
            "location": "Perimeter Boundary",
            "battery": 15,
            "altitude": 20.0,
            "speed": 4.0,
            "status": "Returning",
        },
    )

    assert len(result["alerts"]) == 1
    assert result["alerts"][0]["priority"] == "HIGH"
    assert "Battery" in result["alerts"][0]["title"]


def test_tc12_alert_acknowledgement_and_resolution(temp_db):
    """TC12: Resolve an existing alert -> status changes to RESOLVED."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)
    result = indexer.process_frame(
        description="Black car entering restricted area.",
        location="Restricted Area",
        timestamp="2026-12-01 14:00:00",
    )
    alert_id = result["alerts"][0]["alert_id"]

    engine = AlertEngine(db_path=temp_db)
    acked = engine.acknowledge_alert(alert_id)
    assert acked["status"] == "ACKNOWLEDGED"

    resolved = engine.resolve_alert(alert_id)
    assert resolved["status"] == "RESOLVED"
