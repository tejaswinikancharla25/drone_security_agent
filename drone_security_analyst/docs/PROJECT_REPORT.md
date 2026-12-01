# Drone Security Analyst Agent — Project Report

**Date:** December 1, 2026  
**Project:** AI-Powered Drone Security Analyst Agent Prototype  

---

## 1. Executive Summary & Problem Approach

Autonomous security drones generate continuous video and telemetry streams across large properties. Manually reviewing hours of footage is slow and reactive. Our approach builds an end-to-end **Drone Security Analyst Agent** that unifies:

1. **Telemetry & Frame Ingestion** across 7 property zones (`Main Gate`, `Parking Area`, `Garage`, `Building Entrance`, `Warehouse`, `Restricted Area`, `Perimeter Boundary`), supporting both offline simulated text frames (Mode A) and uploaded MP4/AVI video extraction via OpenCV (Mode B).
2. **Modular Object Detection & VLM Captioning** extracting structured attributes (`person`, `car`, `truck`, `motorcycle`, `bicycle`, `bus`, color, brand, model, activity) alongside descriptive scene captions.
3. **Rolling Cross-Frame Temporal Context** (`RollingContextManager`) that tracks an 8-frame sliding window so multi-frame patterns—such as a person remaining at the Main Gate for >= 5 minutes—trigger loitering alerts while single isolated frames do not.
4. **Configurable 6-Rule Alert Engine & Agent Recommendations** distinguishing routine daytime activity from `HIGH` and `MEDIUM` security or operational alerts.
5. **Frame-by-Frame SQLite Indexing, 1-Sentence Summarization, and Follow-Up Q&A** enabling instant retrieval and natural-language interrogation without scrubbing raw video.

---

## 2. Assumptions Made

- **Hardware-Free Prototype**: No physical drone hardware or live RTSP camera is assumed; GPS coordinates (centered near `17.4401, 78.3489`) are explicitly marked as simulated demo coordinates.
- **Offline-First & Zero Paid APIs**: The prototype runs reliably offline without paid LLM or vision API keys. Optional `ultralytics` (YOLOv8), Hugging Face `transformers` (BLIP), and `langchain-core` integrations activate automatically when installed while deterministic fallback engines ensure full functionality in air-gapped environments.
- **Confidence Integrity**: Simulated text detections never fabricate numerical confidence scores (`confidence = NULL` in SQLite); real confidence scores (`0.0`–`1.0`) are recorded only by actual neural inference (YOLO).
- **Curated Demonstration Dataset**: A deterministic 16-frame scenario dataset (`SAMPLE_SCENARIO_FRAMES`) seeds on first run to demonstrate daytime normal activity, multi-frame loitering, restricted-area intrusions, midnight activity (`00:00`–`05:00`), and low battery (`15%`).

---

## 3. Justification of Tools & Architectural Choices

### 3.1 BLIP vs. CLIP for Frame Understanding
- **CLIP** (`openai/clip-vit-base-patch32`) computes cosine similarity between an image and predefined text labels, making it strong for zero-shot classification but incapable of generating free-form scene descriptions.
- **BLIP** (`Salesforce/blip-image-captioning-base`) generates natural-language captions describing objects, spatial context, and actions directly from image pixels. Because a drone security analyst needs readable frame descriptions for logs, summarization, and Q&A, our `VLMCaptionerManager` targets **BLIP** for open-ended visual captioning while delegating fast categorical bounding-box detection to **YOLOv8n** (`ObjectDetectorManager`).
- When `transformers` and PyTorch are unavailable offline, `OpenCVSceneCaptioner` inspects pixel luminance, contrast, and Canny edge density on real frames (or enriches structured entities on simulated frames) and transparently tags the backend as `opencv_visual_heuristic` or `simulated_scene_captioner`.

### 3.2 Agent Design & Rolling Cross-Frame Context
- **Stateless per-frame evaluation fails on temporal threats** like loitering. Therefore, `FrameIndexer` queries prior consecutive observations at the same zone (`WHERE vf.frame_id < ?`) before classifying each frame, guaranteeing that a single isolated person frame never raises a false loitering alarm, while consecutive observations spanning >= 5 minutes do.
- **Grounded Agent Architecture**: `SecurityAnalystAgent` supports optional `langchain_core` integration and pairs an 8-frame `RollingContextManager` (`agent_insights` table) with parameterized SQLite retrieval (`SearchEngine`). Every Q&A response and 1-sentence summary cites real indexed database facts rather than hallucinating unverified events.

### 3.3 Relational SQLite Frame Indexing
- Using normalized SQLite tables (`drone_telemetry`, `video_frames`, `detected_objects`, `security_alerts`, `event_logs`, `agent_insights`, `system_settings`) with B-tree indexes on `timestamp`, `location`, `object_name`, `priority`, and `status` provides millisecond forensic lookup without external database servers.

---

## 4. Observed Results & Examples

From our verified run on the seeded 16-frame dataset (`database/drone_security.db`):

- **1-Sentence Executive Summary (Bonus Feature #1)**:
  > *"Across 16 analyzed frames across 7 property zones, the drone detected 8 person, 3 truck, 3 car, 1 bus, triggering 4 HIGH and 3 MEDIUM security alerts (primary hotspot: Main Gate with 3 frames)."*
- **Sample Frame Caption & Recommendation (`Frame #16`, `02:18:00`, `Perimeter Boundary`, Battery `15%`)**:
  - **Caption (`simulated_scene_captioner`)**: *"Drone feed at Perimeter Boundary: Person patrolling along outer perimeter boundary. Structured entities: person."*
  - **Context**: *"Window of 8 recent frames spanning 7 zones (Restricted Area, Garage, Perimeter Boundary); 1 observation(s) at Perimeter Boundary, 7 security-relevant event(s) in current context."*
  - **Agent Recommendation**: *"CRITICAL BATTERY (15%): Abort patrol loop and trigger Return-to-Home (RTH) landing immediately. NIGHT WATCH: Activate spotlight/IR tracking at Perimeter Boundary, cross-check authorized night shift roster, and continue observation."*
- **Follow-Up Q&A Examples (Bonus Feature #2)**:
  - **Q:** *"What objects were in the video?"* -> *"Detected objects across 16 indexed frames: Person: 8, Car: 3, Truck: 3, Bicycle: 1, Bus: 1, Motorcycle: 1."*
  - **Q:** *"What happened between 00:00 and 05:00?"* -> *"Found 5 matching frame(s) for time='00:00–05:00'. Highlights: Frame #16 (2026-12-02 02:18:00 @ Perimeter Boundary...); Frame #15 (2026-12-02 02:10:00 @ Garage...); Frame #14 (2026-12-02 01:20:00 @ Restricted Area...)"*
- **Automated Testing & Scalability**:
  - **22 / 22 `pytest` test cases passed** in `6.96s` (isolated temporary SQLite databases).
  - **100-Frame Batch Scalability Benchmark**: Full pipeline indexing of 100 frames completed in **2.015 seconds** (~20.2 ms/frame); SQL search (`34` truck matches) + 100-frame summary completed in **4.40 ms**.

### Demo Video Reference
- Walkthrough guide prepared in `docs/DEMO_VIDEO_VOICEOVER_SCRIPT.md`.
- **Recorded Video Link:** `[Attach video file or insert shared Google Drive view link after recording voiceover demo]`

---

## 5. AI Tools & Workflow Impact

AI coding assistance was used to accelerate repetitive implementation tasks—such as scaffolding Flask blueprints, responsive Bootstrap 5 / Chart.js templates, and initial pytest fixtures—while engineering judgment drove all critical logic and validation:
- Corrected a subtle ordering bug caught by `TC05` where `video_frames` row insertion occurred before `detected_objects` insertion, causing the rolling loitering query to inspect the incomplete current row; fixed by scoping the streak query to `vf.frame_id < ?`.
- Enforced strict integrity constraints: `confidence=None` on text-parsed detections, SQL-injection-safe parameterized queries, and honest labeling of offline heuristic captions vs. BLIP neural inference.

---

## 6. Limitations & Future Improvements (With Unconstrained Time)

1. **Multi-Frame Video VLM (Qwen2-VL / Video-LLaVA)**: Replace frame-by-frame captioning with a temporal video-language model capable of natively understanding motion trajectories (e.g., distinguishing loading cargo from perimeter climbing).
2. **True Multi-Object Tracking (ByteTrack / DeepSORT)**: Assign persistent tracking IDs across consecutive real-video frames so individual people or vehicles are tracked accurately even in crowded parking lots.
3. **Live Streaming & Multi-Drone Coordination**: Add RTSP/WebRTC video ingestion, WebSocket real-time UI push, and coordinated patrol handoff when one drone's battery drops below 20%.
4. **Incident Report Exports**: Add one-click PDF/CSV incident dossier exports from the dashboard.
