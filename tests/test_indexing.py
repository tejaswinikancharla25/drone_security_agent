"""Frame-by-frame SQLite indexing test cases (TC07 and idempotent seeding)."""

from database.db import get_db_connection
from modules.frame_indexer import FrameIndexer
from modules.video_processor import seed_sample_data


def test_tc07_frame_indexing_unique_ids_and_timestamps(temp_db):
    """TC07: Store multiple video frames -> unique frame_id and timestamp stored."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False)

    r1 = indexer.process_frame(
        description="Blue Ford F150 truck parked near garage.",
        location="Garage",
        timestamp="2026-12-01 12:00:00",
    )
    r2 = indexer.process_frame(
        description="Person standing near main gate.",
        location="Main Gate",
        timestamp="2026-12-01 12:01:00",
    )
    r3 = indexer.process_frame(
        description="Two people walking near parked vehicles.",
        location="Parking Area",
        timestamp="2026-12-01 14:30:00",
    )

    assert len({r1["frame_id"], r2["frame_id"], r3["frame_id"]}) == 3

    with get_db_connection(temp_db) as conn:
        rows = conn.execute(
            "SELECT frame_id, timestamp, location FROM video_frames ORDER BY frame_id ASC"
        ).fetchall()

    assert len(rows) == 3
    assert rows[0]["timestamp"] == "2026-12-01 12:00:00"
    assert rows[1]["timestamp"] == "2026-12-01 12:01:00"
    assert rows[2]["timestamp"] == "2026-12-01 14:30:00"


def test_sample_data_seeding_is_idempotent(temp_db):
    """Ensure sample seeding creates >= 15 frames once and does not duplicate on restart."""
    first_count = seed_sample_data(temp_db)
    assert first_count >= 15

    second_count = seed_sample_data(temp_db)
    assert second_count == 0
