# Design Artifacts — Drone Security Analyst Agent

This document contains the system architecture diagrams, data-flow charts, sequence diagrams, and state machine artifacts illustrating the end-to-end engineering design of the **Drone Security Analyst Agent**.

---

## 1. End-to-End System Architecture Flowchart

```mermaid
flowchart TD
    A["Drone Simulation / Uploaded Video (MP4/AVI)"] --> B["Telemetry & Frame Ingestion"]
    B --> C1["TelemetryProcessor<br/>(Demo GPS, Altitude, Speed, Battery)"]
    B --> C2["Frame Extractor / Simulator<br/>(Mode A: Text Frames | Mode B: OpenCV)"]

    C1 --> DB1[("SQLite: drone_telemetry")]
    C2 --> DB2[("SQLite: video_frames")]

    C2 --> D1["ObjectDetectorManager<br/>(RuleBasedTextDetector / Optional YOLOv8)"]
    C2 --> D2["VLMCaptionerManager<br/>(Offline Scene Captioner / Optional BLIP)"]

    D1 --> DB3[("SQLite: detected_objects")]
    D1 --> E["EventClassifier<br/>(Consecutive-Frame Loitering + Night/Zone Rules)"]
    E --> DB4[("SQLite: event_logs")]

    E --> F["AlertEngine<br/>(6 Configurable Rules + Deduplication)"]
    C1 --> F
    F --> DB5[("SQLite: security_alerts")]

    DB2 --> G["RollingContextManager<br/>(Sliding 8-Frame Temporal Window)"]
    D2 --> H["SecurityAnalystAgent<br/>(Recommendations, 1-Sentence Summary, Q&A)"]
    G --> H
    F --> H
    H --> DB6[("SQLite: agent_insights")]

    DB2 --> I["SearchEngine<br/>(Parameterized Indexed SQL Queries)"]
    DB3 --> I
    DB5 --> I
    I --> J["Flask REST APIs & Surveillance Dashboard<br/>(Bootstrap 5 + Chart.js)"]
    H --> J
```

---

## 2. Frame Processing & Cross-Frame Context Sequence

```mermaid
sequenceDiagram
    participant Sim as DroneSimulator / VideoUpload
    participant FI as FrameIndexer
    participant Det as ObjectDetector & VLM
    participant Ctx as RollingContextManager
    participant AE as AlertEngine
    participant DB as SQLite Database
    participant UI as Control Room Dashboard

    Sim->>FI: Submit frame + telemetry
    FI->>DB: Insert drone_telemetry & video_frames
    FI->>Det: Run object detection & VLM/scene captioning
    Det-->>FI: Structured objects (confidence=None for text) + caption
    FI->>DB: Query prior consecutive person timestamps at location
    FI->>FI: Classify event (Intrusion / Loitering / Night / Normal)
    FI->>DB: Persist detected_objects & event_logs
    FI->>AE: Evaluate 6 security rules + deduplicate
    AE->>DB: Persist NEW security_alerts (if triggered)
    FI->>Ctx: Build 8-frame rolling context summary
    FI->>DB: Persist agent_insights (caption, context, recommendation)
    UI->>DB: Poll /api/dashboard/stats, /api/alerts, /api/agent/summary
```

---

## 3. Alert Lifecycle & Simulation State Diagrams

```mermaid
stateDiagram-v2
    [*] --> NEW: Security Rule Triggered
    NEW --> ACKNOWLEDGED: Operator clicks Acknowledge
    ACKNOWLEDGED --> RESOLVED: Operator clicks Resolve
    NEW --> RESOLVED: Operator clicks Resolve
    RESOLVED --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RUNNING: POST /api/simulation/start
    RUNNING --> PAUSED: POST /api/simulation/pause
    PAUSED --> RUNNING: POST /api/simulation/resume
    RUNNING --> STOPPED: POST /api/simulation/stop
    PAUSED --> STOPPED: POST /api/simulation/stop
    STOPPED --> RUNNING: POST /api/simulation/start
```

---

## 4. Relational Database Schema (ER Diagram)

```mermaid
erDiagram
    drone_telemetry ||--o{ video_frames : "correlates"
    video_frames ||--o{ detected_objects : "contains"
    video_frames ||--o{ event_logs : "records"
    video_frames ||--o{ security_alerts : "triggers"
    video_frames ||--|| agent_insights : "summarizes"
```
