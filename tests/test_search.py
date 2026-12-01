"""Indexed SQL search test cases (TC08, TC09, TC10, and frame detail lookup)."""

from modules.search_engine import SearchEngine
from modules.video_processor import seed_sample_data


def test_tc08_truck_search(temp_db):
    """TC08: Search for truck -> all truck-related frames returned."""
    seed_sample_data(temp_db)
    engine = SearchEngine(db_path=temp_db)
    results = engine.search_frames(object_name="truck")

    assert len(results) >= 2
    assert all("truck" in r["detected_objects"].lower() for r in results)


def test_tc09_location_search(temp_db):
    """TC09: Search for Main Gate -> only Main Gate events returned."""
    seed_sample_data(temp_db)
    engine = SearchEngine(db_path=temp_db)
    results = engine.search_frames(location="Main Gate")

    assert len(results) >= 2
    assert all(r["location"] == "Main Gate" for r in results)


def test_tc10_midnight_search(temp_db):
    """TC10: Search for events between 00:00 and 05:00 -> matching frames returned."""
    seed_sample_data(temp_db)
    engine = SearchEngine(db_path=temp_db)
    results = engine.search_frames(start_time="00:00", end_time="05:00")

    assert len(results) >= 3
    for row in results:
        hhmm = row["timestamp"][-8:-3]
        assert "00:00" <= hhmm <= "05:00"


def test_frame_details_and_presets(temp_db):
    """Verify full correlated frame details and preset queries."""
    seed_sample_data(temp_db)
    engine = SearchEngine(db_path=temp_db)

    restricted = engine.quick_preset("restricted_area")
    assert len(restricted) >= 1
    assert all(r["location"] == "Restricted Area" for r in restricted)

    detail = engine.get_frame_details(restricted[0]["frame_id"])
    assert detail is not None
    assert detail["telemetry"]["is_demo_coordinates"] is True
    assert len(detail["detections"]) >= 1
