# Drone Security Analyst Agent

An AI-powered **Drone Security Analyst Agent** prototype that simulates an autonomous security drone patrolling a property, analyzing simulated or real video frames and telemetry, detecting objects, generating scene captions, maintaining rolling cross-frame context, issuing prioritized security alerts and recommendations, and indexing every frame in SQLite for instant search and Q&A.

---

## 1. Problem Statement & Objectives

Manual monitoring of drone and CCTV feeds forces security teams to scrub through hours of video after an incident occurs. This project automates property surveillance by:

- Simulating autonomous drone patrol telemetry across 7 property zones (`Main Gate`, `Parking Area`, `Garage`, `Building Entrance`, `Warehouse`, `Restricted Area`, `Perimeter Boundary`) without requiring physical hardware or paid APIs.
- Supporting **Mode A (Simulated Video Descriptions — offline default)** and **Mode B (Uploaded MP4/AVI Video Extraction via OpenCV + optional YOLOv8 / Hugging Face BLIP)**.
- Maintaining **rolling cross-frame context** so multi-frame patterns (like loitering over 5+ minutes) are detected accurately without single-frame false positives.
- Indexing every frame into **SQLite** for instant forensic SQL retrieval, **1-sentence video summarization**, and **interactive follow-up Q&A**.

---

## 2. Key Features & Bonus Enhancements

- **Drone Telemetry Simulator**: Thread-safe background patrol with `Start`, `Pause`, `Resume`, `Stop`, and `Single Step` controls, battery consumption tracking, and demo GPS coordinates.
- **Modular AI Detection & VLM Captioning**:
  - `RuleBasedTextDetector` (offline-safe, preserves `confidence=None` instead of fabricating confidence).
  - Optional `YOLOObjectDetector` (`yolov8n.pt`) for real video bounding boxes with actual model confidence.
  - `VLMCaptionerManager` supporting Hugging Face BLIP (`Salesforce/blip-image-captioning-base`) when installed, plus an OpenCV pixel-luminance heuristic & structured scene captioner offline.
- **Event Classification & 6-Rule Alert Engine**:
  1. Restricted Area Intrusion (`HIGH`)
  2. Person at Main Gate During Night (`MEDIUM`, `22:00`–`05:00`)
  3. Multi-Frame Loitering (`HIGH`, requires consecutive observations spanning >= 5 minutes; never triggers from 1 frame)
  4. Night-Time Vehicle Activity (`MEDIUM`)
  5. Low Drone Battery (`HIGH`, `< 20%`)
  6. Normal Daytime Activity (`NONE` — logged cleanly without false alarms)
- **Frame-by-Frame SQLite Index & Search**: Parameterized queries across `drone_telemetry`, `video_frames`, `detected_objects`, `security_alerts`, `event_logs`, `agent_insights`, and `system_settings`.
- **Bonus Feature #1 — 1-Sentence Video Summarization** (`/analyst` & `/api/agent/summary`): Synthesizes a concise 1-sentence executive patrol/video summary plus prioritized recommendations.
- **Bonus Feature #2 — Follow-Up Security Q&A** (`/analyst` & `/api/agent/ask`): Answers natural-language questions (e.g., *"What objects were in the video?"*, *"Were there any high priority alerts?"*, *"What happened between 00:00 and 05:00?"*) grounded strictly in SQLite data.

---

## 3. Design Decisions & Architectural Choices

- **Why BLIP vs. CLIP (and Offline Heuristic Fallback)?**
  - **CLIP** excels at zero-shot label similarity scoring against fixed prompts, whereas **BLIP** (`Salesforce/blip-image-captioning-base`) generates open-ended natural-language image captions describing vehicles, actions, and scene context. Thus, our VLM interface targets BLIP for rich captioning while keeping CLIP-style categorical classification cleanly separated in `ObjectDetectorManager` / `EventClassifier`.
  - To guarantee 100% offline reliability without multi-gigabyte PyTorch downloads, `VLMCaptionerManager` seamlessly uses `OpenCVSceneCaptioner` (luminance, edge density, and structured entity enrichment) whenever `transformers` or model weights are absent.
- **Why Modular Context Management + LangChain-Ready Agent?**
  - Rather than relying purely on opaque LLM prompts (which can hallucinate events or confidence numbers), `RollingContextManager` persists a deterministic 8-frame temporal window in SQLite (`agent_insights`), while `SecurityAnalystAgent` combines optional `langchain_core` orchestration with strictly grounded SQL retrieval for follow-up Q&A.
- **Why SQLite with Relational Indexing?**
  - Zero-configuration embedded storage supporting relational foreign keys, ACID transactions, and millisecond indexed queries (`100` frames indexed in ~`2.0s` and queried+summarized in ~`4.4ms`).

See [docs/DESIGN_ARTIFACTS.md](docs/DESIGN_ARTIFACTS.md) for Mermaid architecture flowcharts, sequence diagrams, ER diagram, and state machines.

---

## 4. AI Tools & Workflow Impact

During development, AI coding assistance accelerated boilerplate generation (Flask blueprint scaffolding, Bootstrap 5 dark control-room styling, and pytest fixture structure), while all core domain logic—including non-fabricated `confidence=None` rules for simulated text, consecutive-frame loitering prevention against single-frame false positives, parameterized SQLite time-of-day search windows, and grounded follow-up Q&A validation—was explicitly designed, debugged, and verified through automated tests.

---

## 5. Technology Stack

- **Backend**: Python 3.10+, Flask
- **Database**: SQLite (`sqlite3`)
- **Frontend**: HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js
- **Computer Vision / AI**: OpenCV (`opencv-python-headless`), NumPy, Pandas, Pillow, optional `ultralytics` (YOLOv8), `transformers` (BLIP), `langchain-core`
- **Testing**: `pytest`

---

## 6. Installation & Running Instructions

1. **Enter the project folder**:
   ```bash
   cd drone_security_analyst
   ```

2. **Install core dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
   *(Optional, for real-video deep learning & LangChain)*:
   ```bash
   pip install ultralytics transformers torch langchain langchain-core
   ```

3. **Start the Flask server**:
   ```bash
   python app.py
   ```
   On first startup, the app creates `database/drone_security.db`, initializes all tables and indexes, and seeds 16 sample frames across all 7 zones without duplicating records on restart.

4. **Open the Web Dashboard**:
   ```text
   http://127.0.0.1:5000
   ```
   Available pages: `/` (Overview), `/monitoring` (Live Patrol Map), `/frames` (Simulated & MP4/AVI Upload), `/alerts` (Alert Actions), `/search` (Frame Index & SQL Search), `/logs` (Event History), `/analyst` (1-Sentence Summary, Context & Q&A), `/settings` (Configurable Rules).

5. **Run the Automated Test Suite**:
   ```bash
   pytest -v
   ```
   See [docs/TESTING_DOCUMENTATION.md](docs/TESTING_DOCUMENTATION.md) for the complete 18-scenario test matrix (22 automated pytest cases) and 100-frame scalability benchmark.

---

## 7. Production Deployment

The repository includes `wsgi.py`, `Procfile`, and `Dockerfile` configured for single-worker, multi-threaded Gunicorn (`--workers 1 --threads 4 --timeout 120`) so the in-process `DroneSimulator` thread and SQLite WAL database stay consistent.

- **Environment Variables**:
  - `PORT` (default `5000` locally, `7860` in Docker)
  - `SECRET_KEY` (set a strong random secret in production)
  - `DRONE_DB_PATH` (optional path to persistent SQLite file, e.g. `/data/drone_security.db`)
  - `FLASK_DEBUG` (`False` in production)
- **Health Check**: `GET /health` returns `{"status": "ok"}` with HTTP `200`.
- **Docker**:
  ```bash
  docker build -t drone-security-analyst .
  docker run -p 7860:7860 -e SECRET_KEY="change-me" drone-security-analyst
  ```

---

## 8. Example Parameterized SQL Queries

**Find all truck events:**
```sql
SELECT vf.frame_id, vf.timestamp, vf.location, vf.description, do.brand, do.model, do.color
FROM video_frames vf
JOIN detected_objects do ON do.frame_id = vf.frame_id
WHERE LOWER(do.object_name) = 'truck';
```

**Find all person detections:**
```sql
SELECT vf.frame_id, vf.timestamp, vf.location, do.activity
FROM video_frames vf
JOIN detected_objects do ON do.frame_id = vf.frame_id
WHERE LOWER(do.object_name) = 'person';
```

**Find all midnight events (00:00–05:00):**
```sql
SELECT frame_id, timestamp, location, description
FROM video_frames
WHERE substr(timestamp, -8) BETWEEN '00:00:00' AND '05:00:00';
```

---

## 9. Submission & Documentation Artifacts

- **System Design Diagrams**: [docs/DESIGN_ARTIFACTS.md](docs/DESIGN_ARTIFACTS.md)
- **Testing & Scalability Documentation**: [docs/TESTING_DOCUMENTATION.md](docs/TESTING_DOCUMENTATION.md)
- **Project Report PDF**: [docs/Drone_Security_Analyst_Report.pdf](docs/Drone_Security_Analyst_Report.pdf)
- **Voiceover Video Script**: [docs/DEMO_VIDEO_VOICEOVER_SCRIPT.md](docs/DEMO_VIDEO_VOICEOVER_SCRIPT.md)
