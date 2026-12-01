"""Tests for VLM captioner, context management, video summarization, Q&A, and scalability."""

import time
import cv2
import numpy as np

from modules.frame_indexer import FrameIndexer
from modules.search_engine import SearchEngine
from modules.security_agent import SecurityAnalystAgent
from modules.video_processor import seed_sample_data
from modules.vlm_captioner import VLMCaptionerManager


def test_vlm_captioner_offline_and_opencv(tmp_path):
    """Verify simulated scene captioning and real OpenCV visual heuristic captioning."""
    manager = VLMCaptionerManager(enable_blip=False)
    caps = manager.get_capabilities()
    assert caps["active_backend"] == "offline_scene_captioner"

    sim_cap = manager.generate_caption(
        description="Blue Ford F150 truck parked near garage",
        location="Garage",
        detections=[{"object": "truck", "color": "blue", "brand": "Ford", "model": "F150"}],
    )
    assert sim_cap["backend"] == "simulated_scene_captioner"
    assert "Garage" in sim_cap["caption"]
    assert "Ford F150 truck" in sim_cap["caption"]

    # Real OpenCV image caption test
    img_path = str(tmp_path / "night_frame.jpg")
    dark_img = np.full((120, 160, 3), 25, dtype=np.uint8)
    cv2.imwrite(img_path, dark_img)

    cv_cap = manager.generate_caption(
        image_path=img_path,
        location="Restricted Area",
        detections=[{"object": "car"}],
    )
    assert cv_cap["backend"] == "opencv_visual_heuristic"
    assert "low-light" in cv_cap["caption"]


def test_agent_summary_context_and_followup_qa(temp_db):
    """Verify 1-sentence summarization, rolling context, and grounded follow-up Q&A."""
    seed_sample_data(temp_db)
    agent = SecurityAnalystAgent(db_path=temp_db)

    summary = agent.summarize_video_or_patrol()
    assert summary["frames_analyzed"] >= 15
    assert "Across" in summary["one_sentence_summary"]
    assert summary["high_alerts"] >= 3
    assert len(summary["key_recommendations"]) >= 1

    # Bonus Q&A checks
    q_obj = agent.answer_followup_question("What objects were in the video?")
    assert "truck" in q_obj["answer"].lower()
    assert "person" in q_obj["answer"].lower()

    q_high = agent.answer_followup_question("Were there any high priority alerts?")
    assert "HIGH" in q_high["answer"]

    q_mid = agent.answer_followup_question("What happened between 00:00 and 05:00?")
    assert len(q_mid["matching_frames"]) >= 3

    q_bat = agent.answer_followup_question("What is the drone battery status?")
    assert "15%" in q_bat["answer"]


def test_agent_flask_routes(test_client):
    """Verify /analyst UI and /api/agent/* endpoints."""
    page_resp = test_client.get("/analyst")
    assert page_resp.status_code == 200

    sum_resp = test_client.get("/api/agent/summary")
    assert sum_resp.status_code == 200
    assert "one_sentence_summary" in sum_resp.get_json()

    ctx_resp = test_client.get("/api/agent/context")
    assert ctx_resp.status_code == 200
    assert ctx_resp.get_json()["count"] >= 15

    ask_resp = test_client.post(
        "/api/agent/ask",
        json={"question": "What objects were in the video?"},
    )
    assert ask_resp.status_code == 200
    assert "truck" in ask_resp.get_json()["answer"].lower()


def test_scalability_100_frames_batch_indexing_and_search(temp_db):
    """Scalability benchmark: process 100 frames and verify fast SQLite search & summary."""
    indexer = FrameIndexer(db_path=temp_db, enable_yolo=False, enable_blip=False)
    zones = ["Main Gate", "Parking Area", "Garage", "Warehouse", "Restricted Area"]

    t0 = time.perf_counter()
    for i in range(100):
        loc = zones[i % len(zones)]
        desc = (
            "Blue Ford F150 truck parked near bay."
            if i % 3 == 0
            else "Person walking along monitored path."
        )
        ts = f"2026-12-01 {10 + (i // 60):02d}:{i % 60:02d}:00"
        indexer.process_frame(description=desc, location=loc, timestamp=ts)
    index_elapsed = time.perf_counter() - t0

    t1 = time.perf_counter()
    engine = SearchEngine(db_path=temp_db)
    trucks = engine.search_frames(object_name="truck", limit=200)
    agent = SecurityAnalystAgent(db_path=temp_db)
    summary = agent.summarize_video_or_patrol(limit=200)
    query_elapsed = time.perf_counter() - t1

    assert len(trucks) == 34  # i=0,3,6,...,99 -> 34 frames
    assert summary["frames_analyzed"] == 100
    assert index_elapsed < 15.0
    assert query_elapsed < 1.0
