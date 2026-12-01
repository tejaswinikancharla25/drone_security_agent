# Demo Video Recording & Voiceover Script

Use this 5-minute narrated walkthrough script when recording your screen capture (e.g., with OBS Studio or Windows Game Bar + microphone). Ensure your voiceover clearly explains each section.

---

## Segment 1: Problem & Architecture Overview (0:00 – 0:45)
- **On Screen**: Show the `Overview Dashboard` (`http://127.0.0.1:5000`) and briefly display `docs/DESIGN_ARTIFACTS.md`.
- **Voiceover**:
  > "Hello, I'm presenting the Drone Security Analyst Agent—an AI-assisted surveillance prototype that monitors property zones, analyzes drone video frames and telemetry, classifies security violations, and maintains a frame-by-frame searchable SQLite index. The architecture flows from drone simulation or uploaded MP4/AVI videos into object detection and VLM scene captioning, followed by a rolling temporal context manager, a 6-rule alert engine, and a real-time Flask control room dashboard."

## Segment 2: Overview KPIs & Charts (0:45 – 1:20)
- **On Screen**: Point out the 6 KPI cards (`16` Frames Processed, `17` Detected Objects, `7` Total Alerts, `4` High Priority, `15%` Battery) and the 4 Chart.js charts (Object Distribution, Alerts by Priority, Events by Location, Events Over Time).
- **Voiceover**:
  > "Every metric and chart on this dashboard is queried directly from SQLite—no hardcoded numbers. Notice how the system distinguishes normal daytime detections—like a Blue Ford F150 truck at the Garage—from security violations such as Restricted Area intrusions and after-hours activity."

## Segment 3: Live Drone Monitoring & Dynamic Simulation (1:20 – 2:15)
- **On Screen**: Navigate to **Live Drone Monitoring** (`/monitoring`). Click **Start Simulation** (or **Single Step** twice), watch the drone marker move across the 7 zones on the property grid, then click **Pause**, **Resume**, and **Stop**.
- **Voiceover**:
  > "On the Live Monitoring page, a thread-safe background simulator moves DRONE_001 along our 7-zone patrol route using simulated demo GPS coordinates. As each step runs, telemetry and frame observations are indexed sequentially without blocking the Flask UI or duplicating records."

## Segment 4: Video Frame Processing & Dynamic Emergency Inputs (2:15 – 3:10)
- **On Screen**: Navigate to **Video Frame Analysis** (`/frames`). Inject a custom simulated frame: Location = `Restricted Area`, Description = `"Red SUV entering restricted area at high speed"`. Show the new card and click **Details** to show the modal (telemetry, detection with `confidence=None`, VLM caption, rolling context, and HIGH alert). Also highlight Mode B (OpenCV MP4/AVI video upload).
- **Voiceover**:
  > "In Video Frame Analysis, Mode A processes descriptive frames offline without inventing fake confidence scores, while Mode B uses OpenCV to extract frames from uploaded MP4 or AVI videos and runs YOLOv8 or BLIP when installed. Injecting an intrusion at the Restricted Area immediately triggers a HIGH alert and tailored recommendation."

## Segment 5: Frame-by-Frame SQL Indexing, Alerts & Bonus Features (3:10 – 4:25)
- **On Screen**:
  1. Go to **Security Alerts** (`/alerts`), filter `HIGH`, click **Acknowledge** and **Resolve** on an alert.
  2. Go to **Frame Index & Search** (`/search`), click **Truck Events** (`3` frames) and **Midnight (00:00–05:00)** (`5` frames).
  3. Go to **AI Analyst & Q&A** (`/analyst`): show the **1-Sentence Executive Summary**, the **Rolling Context & Recommendations** table, and ask follow-up questions: `"What objects were in the video?"` and `"Were there any high priority alerts?"`.
- **Voiceover**:
  > "Operators can acknowledge and resolve alerts, or search indexed frames instantly by object, zone, or midnight timestamp range without watching full video feeds. Finally, on the AI Analyst page, I implemented both bonus features: a 1-sentence patrol/video summarizer and a follow-up Q&A agent grounded in our SQLite index."

## Segment 6: Automated Tests & Scalability Benchmark (4:25 – 5:00)
- **On Screen**: Switch to terminal and run `pytest -v` (showing all 22 tests passing, including the 100-frame batch scalability test).
- **Voiceover**:
  > "To validate correctness and scalability, I wrote 22 automated pytest tests covering object detection, multi-frame loitering, restricted zone alerts, SQL search, OpenCV video extraction, Q&A, and a 100-frame batch scalability benchmark completing in roughly 2 seconds. Thank you for watching."
