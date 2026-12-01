# Testing & Validation Documentation

## 1. Testing Strategy

Validation is automated using `pytest` with isolated temporary SQLite databases (`tmp_path`) per test function so the application database (`database/drone_security.db`) is never polluted during tests.

Run the complete test suite:

```bash
cd drone_security_analyst
pytest -v
```

Latest verified run: **22 passed in 6.96s**.

---

## 2. Functional & Emergency Test Matrix

| Test ID | Scenario / Dynamic Input | Expected Behavior | Verified Module / Test Function |
| --- | --- | --- | --- |
| **TC01** | `"Blue Ford F150 truck parked near garage"` | Detects `truck`, brand `Ford`, model `F150`, color `blue`, `confidence=None`; logs event | `test_tc01_truck_detection` |
| **TC02** | `"Person standing near main gate"` | Detects `person`, activity `standing`, `confidence=None` | `test_tc02_person_detection` |
| **TC03** | Vehicle entering `Restricted Area` | Classified as `Restricted Zone Intrusion`; generates `HIGH` alert | `test_tc03_restricted_area_intrusion` |
| **TC04** | Person at `Main Gate` at `00:01` | Classified as `Night-Time Activity`; generates `MEDIUM` alert | `test_tc04_night_time_activity` |
| **TC05** | Consecutive person frames at `Main Gate` (`12:01:00` and `12:06:30`) | Single isolated frame does NOT trigger loitering; second frame at `>=5 min` triggers `HIGH` loitering alert | `test_tc05_loitering_requires_consecutive_observations` |
| **TC06** | Blue truck at `Garage` at `12:00` | Logged in `event_logs` as `Vehicle Detection` with zero alerts | `test_tc06_normal_activity_no_alert` |
| **TC07** | Multiple frame ingestion | Unique `frame_id` and accurate `timestamp` persisted; sample seeder is idempotent | `test_tc07_frame_indexing_unique_ids_and_timestamps` |
| **TC08** | Search `object_name="truck"` | Returns all truck-related indexed frames | `test_tc08_truck_search` |
| **TC09** | Search `location="Main Gate"` | Returns only Main Gate frames | `test_tc09_location_search` |
| **TC10** | Search `00:00` to `05:00` | Returns only midnight-window frames | `test_tc10_midnight_search` |
| **TC11** | Telemetry `battery=15%` | Triggers `HIGH` operational alert (`Drone Battery Critically Low`) | `test_tc11_low_drone_battery` |
| **TC12** | Acknowledge & Resolve existing alert | Transitions `NEW -> ACKNOWLEDGED -> RESOLVED` | `test_tc12_alert_acknowledgement_and_resolution` |
| **TC13** | Multi-class object detection | Correctly detects `car`, `motorcycle`, `bicycle`, `bus` | `test_supported_vehicle_types` |
| **TC14** | Simulation lifecycle & Flask APIs | Verifies `start`, `pause`, `resume`, `stop`, `step`, `/api/frames/simulate`, `/api/alerts/*/resolve` | `test_simulation_lifecycle_and_steps`, `test_flask_pages_and_api_endpoints` |
| **TC15** | Real Video Mode (OpenCV AVI) | Generates synthetic AVI, extracts 3 frames via OpenCV, indexes metadata | `test_real_video_opencv_extraction` |
| **TC16** | VLM / Scene Captioning | Validates offline simulated captioner & OpenCV pixel-luminance heuristic captioner | `test_vlm_captioner_offline_and_opencv` |
| **TC17** | 1-Sentence Summary & Follow-Up Q&A | Validates `/api/agent/summary`, `/api/agent/context`, `/api/agent/ask` | `test_agent_summary_context_and_followup_qa`, `test_agent_flask_routes` |
| **TC18** | Scalability Stress Test (100 Frames) | Batch indexes 100 frames across 5 zones and benchmarks search + summary | `test_scalability_100_frames_batch_indexing_and_search` |

---

## 3. Observed Benchmark & Database Verification

- **100-Frame Scalability Benchmark** (measured on local SQLite):
  - Full pipeline ingestion (telemetry + frame + detection + classification + alerts + VLM caption + context + recommendation) for **100 frames**: **2.015 seconds** (~20.2 ms/frame).
  - Parameterized SQL search (`34` matching truck frames) + 100-frame summarization: **4.40 ms**.
- **Seeded Application Database (`database/drone_security.db`)**:
  - `video_frames`: 16 rows | `drone_telemetry`: 16 rows | `detected_objects`: 17 rows
  - `event_logs`: 16 rows | `agent_insights`: 16 rows | `security_alerts`: 7 rows (`4 HIGH`, `3 MEDIUM`)
