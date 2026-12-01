"""Drone simulation lifecycle, Flask dashboard/API, and OpenCV video tests."""

import time
import cv2
import numpy as np

from modules.drone_simulator import DroneSimulator
from modules.video_processor import RealVideoProcessor


def test_simulation_lifecycle_and_steps(temp_db):
    """Verify single-step, start, pause, resume, and stop operations."""
    sim = DroneSimulator(db_path=temp_db, tick_seconds=0.2)

    step_result = sim.step(
        custom_description="Blue Ford F150 truck parked near garage.",
        custom_location="Garage",
    )
    assert step_result["frame_id"] == 1
    assert step_result["location"] == "Garage"

    start_res = sim.start()
    assert start_res["started"] is True
    time.sleep(0.35)

    pause_res = sim.pause()
    assert pause_res["paused"] is True
    assert sim.get_status()["state"] == "PAUSED"

    resume_res = sim.resume()
    assert resume_res["resumed"] is True
    assert sim.get_status()["state"] == "RUNNING"

    stop_res = sim.stop()
    assert stop_res["stopped"] is True
    assert sim.get_status()["state"] == "STOPPED"


def test_flask_pages_and_api_endpoints(test_client):
    """Verify all dashboard pages and core API routes return HTTP 200/201 cleanly."""
    for path in ["/", "/monitoring", "/frames", "/alerts", "/search", "/logs", "/settings"]:
        resp = test_client.get(path)
        assert resp.status_code == 200, f"Page {path} failed with {resp.status_code}"

    stats_resp = test_client.get("/api/dashboard/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.get_json()
    assert stats["kpis"]["total_frames"] >= 15

    # Inject a simulated restricted-area frame via API
    inject_resp = test_client.post(
        "/api/frames/simulate",
        json={
            "location": "Restricted Area",
            "timestamp": "2026-12-01 16:00:00",
            "description": "Black car entering restricted area.",
            "battery": 78,
        },
    )
    assert inject_resp.status_code == 201
    injected = inject_resp.get_json()["result"]
    assert injected["alerts"][0]["priority"] == "HIGH"

    # Resolve that alert via API
    alert_id = injected["alerts"][0]["alert_id"]
    resolve_resp = test_client.post(f"/api/alerts/{alert_id}/resolve")
    assert resolve_resp.status_code == 200
    assert resolve_resp.get_json()["alert"]["status"] == "RESOLVED"


def test_real_video_opencv_extraction(tmp_path, temp_db):
    """Verify Mode B OpenCV frame extraction on a synthetic AVI video."""
    video_path = str(tmp_path / "sample_patrol.avi")
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(video_path, fourcc, 5.0, (160, 120))
    for i in range(15):
        frame = np.full((120, 160, 3), fill_value=(i * 15) % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    processor = RealVideoProcessor(db_path=temp_db)
    summary = processor.process_video_file(
        video_path=video_path,
        location="Parking Area",
        interval_seconds=1,
        max_frames=3,
    )
    assert summary["frames_processed"] == 3
    assert len(summary["results"]) == 3

    # Clean up extracted test thumbnails from static/extracted_frames
    import os
    import config

    for item in summary["results"]:
        rel = item.get("image_path")
        if rel:
            full = os.path.join(config.BASE_DIR, "static", rel)
            if os.path.exists(full):
                os.remove(full)
