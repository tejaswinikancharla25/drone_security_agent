-- SQLite Schema for Drone Security Analyst Agent
-- Supports frame-by-frame indexing, telemetry correlation, object detections,
-- event logging, security alerts, and persistent configuration.

PRAGMA foreign_keys = ON;

-- TABLE 1: drone_telemetry
CREATE TABLE IF NOT EXISTS drone_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    drone_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    location TEXT NOT NULL,
    altitude REAL NOT NULL,
    speed REAL NOT NULL,
    battery INTEGER NOT NULL,
    status TEXT NOT NULL
);

-- TABLE 2: video_frames
CREATE TABLE IF NOT EXISTS video_frames (
    frame_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    location TEXT NOT NULL,
    description TEXT NOT NULL,
    image_path TEXT,
    drone_id TEXT NOT NULL,
    telemetry_id INTEGER,
    FOREIGN KEY (telemetry_id) REFERENCES drone_telemetry(id) ON DELETE SET NULL
);

-- TABLE 3: detected_objects
CREATE TABLE IF NOT EXISTS detected_objects (
    detection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id INTEGER NOT NULL,
    object_name TEXT NOT NULL,
    color TEXT,
    brand TEXT,
    model TEXT,
    activity TEXT,
    confidence REAL,
    FOREIGN KEY (frame_id) REFERENCES video_frames(frame_id) ON DELETE CASCADE
);

-- TABLE 4: security_alerts
CREATE TABLE IF NOT EXISTS security_alerts (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id INTEGER,
    timestamp TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    location TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('HIGH', 'MEDIUM', 'LOW')),
    status TEXT NOT NULL DEFAULT 'NEW' CHECK (status IN ('NEW', 'ACKNOWLEDGED', 'RESOLVED')),
    detected_object TEXT,
    FOREIGN KEY (frame_id) REFERENCES video_frames(frame_id) ON DELETE SET NULL
);

-- TABLE 5: event_logs
CREATE TABLE IF NOT EXISTS event_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id INTEGER NOT NULL,
    timestamp TEXT NOT NULL,
    location TEXT NOT NULL,
    detected_object TEXT NOT NULL,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    FOREIGN KEY (frame_id) REFERENCES video_frames(frame_id) ON DELETE CASCADE
);

-- Persistent system settings table
CREATE TABLE IF NOT EXISTS system_settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL
);

-- AI Analyst VLM captions, rolling context summaries, and agent recommendations
CREATE TABLE IF NOT EXISTS agent_insights (
    insight_id INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id INTEGER NOT NULL UNIQUE,
    vlm_caption TEXT NOT NULL,
    vlm_backend TEXT NOT NULL,
    context_summary TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (frame_id) REFERENCES video_frames(frame_id) ON DELETE CASCADE
);

-- Required Indexes for fast frame-by-frame search and alert queries
CREATE INDEX IF NOT EXISTS idx_video_frames_timestamp ON video_frames(timestamp);
CREATE INDEX IF NOT EXISTS idx_video_frames_location ON video_frames(location);
CREATE INDEX IF NOT EXISTS idx_detected_objects_object_name ON detected_objects(object_name);
CREATE INDEX IF NOT EXISTS idx_security_alerts_priority ON security_alerts(priority);
CREATE INDEX IF NOT EXISTS idx_security_alerts_status ON security_alerts(status);

-- Helpful secondary indexes for joins and log filtering
CREATE INDEX IF NOT EXISTS idx_detected_objects_frame_id ON detected_objects(frame_id);
CREATE INDEX IF NOT EXISTS idx_event_logs_timestamp ON event_logs(timestamp);
CREATE INDEX IF NOT EXISTS idx_event_logs_event_type ON event_logs(event_type);
CREATE INDEX IF NOT EXISTS idx_drone_telemetry_timestamp ON drone_telemetry(timestamp);
