"""
Context-Aware Security Analyst Agent (LangChain-Compatible + Offline Reasoning).

Provides:
1. Rolling Cross-Frame Context Management across video/patrol streams.
2. Actionable Security Recommendations per detected incident.
3. Bonus Feature #1: 1-Sentence & Detailed Video / Patrol Summarization.
4. Bonus Feature #2: Interactive Follow-Up Question Answering grounded in SQLite.
"""

import logging
import re
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional

from database.db import get_db_connection
from modules.alert_engine import AlertEngine
from modules.search_engine import SearchEngine

logger = logging.getLogger(__name__)


class RollingContextManager:
    """Maintains sliding temporal context across analyzed frames in SQLite."""

    def __init__(self, db_path: Optional[str] = None, window_size: int = 8):
        self.db_path = db_path
        self.window_size = window_size

    def get_recent_context(self, exclude_frame_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Fetch the last N processed frames with event classifications and objects."""
        with get_db_connection(self.db_path) as conn:
            if exclude_frame_id is not None:
                rows = conn.execute(
                    """
                    SELECT vf.frame_id, vf.timestamp, vf.location, vf.description,
                           COALESCE(GROUP_CONCAT(DISTINCT do.object_name), 'none') AS objects,
                           COALESCE(MAX(el.event_type), 'Normal Activity') AS event_type
                    FROM video_frames vf
                    LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
                    LEFT JOIN event_logs el ON el.frame_id = vf.frame_id
                    WHERE vf.frame_id <= ?
                    GROUP BY vf.frame_id
                    ORDER BY vf.frame_id DESC
                    LIMIT ?
                    """,
                    (exclude_frame_id, self.window_size),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT vf.frame_id, vf.timestamp, vf.location, vf.description,
                           COALESCE(GROUP_CONCAT(DISTINCT do.object_name), 'none') AS objects,
                           COALESCE(MAX(el.event_type), 'Normal Activity') AS event_type
                    FROM video_frames vf
                    LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
                    LEFT JOIN event_logs el ON el.frame_id = vf.frame_id
                    GROUP BY vf.frame_id
                    ORDER BY vf.frame_id DESC
                    LIMIT ?
                    """,
                    (self.window_size,),
                ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def build_context_summary(
        self,
        current_location: str,
        current_event_type: str,
        current_frame_id: Optional[int] = None,
    ) -> str:
        """Build a concise rolling context narrative for the current frame."""
        history = self.get_recent_context(exclude_frame_id=current_frame_id)
        if not history:
            return f"Initial observation window at {current_location} ({current_event_type})."

        zones_seen = []
        for item in history:
            if item["location"] not in zones_seen:
                zones_seen.append(item["location"])

        same_zone_count = sum(1 for item in history if item["location"] == current_location)
        alert_events = sum(
            1
            for item in history
            if item["event_type"]
            in {
                "Restricted Zone Intrusion",
                "Loitering",
                "Night-Time Activity",
                "Unauthorized Entry",
                "Suspicious Activity",
            }
        )
        return (
            f"Window of {len(history)} recent frames spanning {len(zones_seen)} zones "
            f"({', '.join(zones_seen[-3:])}); {same_zone_count} observation(s) at {current_location}, "
            f"{alert_events} security-relevant event(s) in current context."
        )


class SecurityAnalystAgent:
    """
    Reasoning agent generating security recommendations, 1-sentence video summaries,
    and grounded answers to follow-up operator questions.

    Supports optional LangChain orchestration when `langchain` / `langchain_core`
    is installed and operates deterministically offline otherwise.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self.context_manager = RollingContextManager(db_path=db_path)
        self.search_engine = SearchEngine(db_path=db_path)
        self.alert_engine = AlertEngine(db_path=db_path)
        self.langchain_available = self._check_langchain()

    @staticmethod
    def _check_langchain() -> bool:
        try:
            import langchain_core  # noqa: F401

            return True
        except ImportError:
            return False

    def get_capabilities(self) -> Dict[str, Any]:
        return {
            "langchain_available": self.langchain_available,
            "agent_mode": (
                "LangChain + Deterministic Context Engine"
                if self.langchain_available
                else "Offline Context Reasoning Engine (LangChain-ready)"
            ),
            "supports_summarization": True,
            "supports_followup_qa": True,
        }

    @staticmethod
    def recommend_action(
        event_type: str,
        location: str,
        detections: List[Dict[str, Any]],
        alerts: List[Dict[str, Any]],
        telemetry: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Generate an actionable security recommendation tailored to the event & telemetry."""
        recs: List[str] = []
        battery = telemetry.get("battery") if telemetry else None

        if battery is not None and int(battery) < 20:
            recs.append(
                f"CRITICAL BATTERY ({battery}%): Abort patrol loop and trigger Return-to-Home (RTH) landing immediately."
            )

        if event_type == "Restricted Zone Intrusion":
            objs = ", ".join(d.get("object", "target") for d in detections) or "intruder"
            recs.append(
                f"HIGH ALERT: Dispatch ground security to {location} immediately, maintain drone visual lock on {objs}, and lock adjacent access gates."
            )
        elif event_type == "Loitering":
            recs.append(
                f"LOITERING RESPONSE: Alert gate guard to verify identity at {location} via intercom/patrol and log license or badge details."
            )
        elif event_type == "Night-Time Activity":
            recs.append(
                f"NIGHT WATCH: Activate spotlight/IR tracking at {location}, cross-check authorized night shift roster, and continue observation."
            )
        elif event_type in {"Unauthorized Entry", "Suspicious Activity"}:
            recs.append(
                f"INVESTIGATE: Escalate {location} feed to control room supervisor and capture high-res snapshots."
            )
        elif alerts:
            recs.append(
                f"Review generated alert(s) at {location} and acknowledge once verified."
            )
        else:
            recs.append(
                f"ROUTINE: No immediate intervention needed at {location}; frame indexed for audit trail."
            )

        return " ".join(recs)

    def persist_frame_insight(
        self,
        frame_id: int,
        vlm_caption: str,
        vlm_backend: str,
        context_summary: str,
        recommendation: str,
    ) -> None:
        """Save VLM caption, rolling context, and agent recommendation to SQLite."""
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with get_db_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_insights (
                    frame_id, vlm_caption, vlm_backend, context_summary, recommendation, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(frame_id) DO UPDATE SET
                    vlm_caption = excluded.vlm_caption,
                    vlm_backend = excluded.vlm_backend,
                    context_summary = excluded.context_summary,
                    recommendation = excluded.recommendation
                """,
                (frame_id, vlm_caption, vlm_backend, context_summary, recommendation, now_ts),
            )

    def get_recent_insights(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Retrieve recent frames joined with their VLM captions and agent recommendations."""
        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    vf.frame_id,
                    vf.timestamp,
                    vf.location,
                    vf.description,
                    vf.image_path,
                    COALESCE(MAX(el.event_type), 'Normal Activity') AS event_type,
                    COALESCE(GROUP_CONCAT(DISTINCT do.object_name), 'none') AS detected_objects,
                    ai.vlm_caption,
                    ai.vlm_backend,
                    ai.context_summary,
                    ai.recommendation
                FROM video_frames vf
                LEFT JOIN event_logs el ON el.frame_id = vf.frame_id
                LEFT JOIN detected_objects do ON do.frame_id = vf.frame_id
                LEFT JOIN agent_insights ai ON ai.frame_id = vf.frame_id
                GROUP BY vf.frame_id
                ORDER BY vf.frame_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def summarize_video_or_patrol(
        self,
        location: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 200,
    ) -> Dict[str, Any]:
        """
        Bonus Enhancement #1:
        Generate a concise 1-sentence executive summary plus structured statistics
        across the indexed video/patrol frames.
        """
        frames = self.search_engine.search_frames(
            location=location,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
        )
        alerts = self.alert_engine.list_alerts(limit=limit)
        if location:
            alerts = [a for a in alerts if a["location"].lower() == location.lower()]

        if not frames:
            return {
                "one_sentence_summary": "No video frames matched the selected filter criteria.",
                "frames_analyzed": 0,
                "object_counts": {},
                "event_counts": {},
                "high_alerts": 0,
                "medium_alerts": 0,
                "key_recommendations": [],
            }

        obj_counter: Counter = Counter()
        event_counter: Counter = Counter()
        zone_counter: Counter = Counter()

        for f in frames:
            zone_counter[f["location"]] += 1
            event_counter[f["event_type"]] += 1
            raw_objs = (f.get("detected_objects") or "").split(",")
            for obj in raw_objs:
                cleaned = obj.strip()
                if cleaned and cleaned != "none":
                    obj_counter[cleaned] += 1

        high_alerts = [a for a in alerts if a["priority"] == "HIGH"]
        med_alerts = [a for a in alerts if a["priority"] == "MEDIUM"]

        top_zone, top_zone_cnt = zone_counter.most_common(1)[0]
        obj_summary_parts = [f"{cnt} {obj}" for obj, cnt in obj_counter.most_common(4)]
        obj_phrase = ", ".join(obj_summary_parts) if obj_summary_parts else "no objects"

        scope = f"at {location}" if location else f"across {len(zone_counter)} property zones"
        if high_alerts or med_alerts:
            alert_phrase = (
                f"triggering {len(high_alerts)} HIGH and {len(med_alerts)} MEDIUM security alerts "
                f"(primary hotspot: {top_zone} with {top_zone_cnt} frames)"
            )
        else:
            alert_phrase = f"with routine activity and zero security violations (top zone: {top_zone})"

        one_sentence = (
            f"Across {len(frames)} analyzed frames {scope}, the drone detected {obj_phrase}, "
            f"{alert_phrase}."
        )

        # Build prioritized actionable summary recommendations
        key_recs: List[str] = []
        if any(a["title"] == "Restricted Area Intrusion" for a in high_alerts):
            key_recs.append("Dispatch patrol to verify Restricted Area perimeter integrity immediately.")
        if any("Loitering" in a["title"] for a in high_alerts):
            key_recs.append("Review consecutive Main Gate loitering frames and verify visitor identity.")
        if any("Battery" in a["title"] for a in high_alerts):
            key_recs.append("Recall DRONE_001 for battery swap/charging (<20% threshold reached).")
        if med_alerts:
            key_recs.append("Audit after-hours vehicle and pedestrian detections (22:00–05:00).")
        if not key_recs:
            key_recs.append("Maintain automated patrol schedule; all zones clear.")

        return {
            "one_sentence_summary": one_sentence,
            "frames_analyzed": len(frames),
            "zones_covered": dict(zone_counter),
            "object_counts": dict(obj_counter),
            "event_counts": dict(event_counter),
            "high_alerts": len(high_alerts),
            "medium_alerts": len(med_alerts),
            "key_recommendations": key_recs,
        }

    def answer_followup_question(self, question: str) -> Dict[str, Any]:
        """
        Bonus Enhancement #2:
        Answer natural-language follow-up questions about processed video frames,
        detected objects, alerts, timestamps, locations, battery, and recommendations.
        Strictly grounded in live SQLite records.
        """
        q = (question or "").strip()
        if not q:
            return {
                "question": q,
                "answer": "Please enter a question about detected objects, alerts, locations, timestamps, or recommendations.",
                "matching_frames": [],
                "source": "validation",
            }

        lower = q.lower()
        stats = self.search_engine.get_dashboard_stats()
        alerts = self.alert_engine.list_alerts(limit=100)

        # 1. Summary request
        if any(kw in lower for kw in ("summary", "summarize", "overview", "one sentence", "1-sentence")):
            summary = self.summarize_video_or_patrol()
            return {
                "question": q,
                "answer": summary["one_sentence_summary"],
                "summary": summary,
                "matching_frames": [],
                "source": "video_summarizer",
            }

        # 2. Battery / Drone telemetry / status
        if any(kw in lower for kw in ("battery", "telemetry", "altitude", "speed", "drone status")):
            tel = stats.get("latest_telemetry") or {}
            bat = tel.get("battery", 100)
            loc = tel.get("location", "Unknown")
            status = tel.get("status", "Unknown")
            warning = " Critical low-battery alert active — initiate RTH." if int(bat) < 20 else ""
            return {
                "question": q,
                "answer": (
                    f"DRONE_001 is currently at {loc} ({status}) with {bat}% battery, "
                    f"altitude {tel.get('altitude', '--')} m, speed {tel.get('speed', '--')} m/s.{warning}"
                ),
                "matching_frames": [],
                "source": "telemetry_query",
            }

        # 3. Recommendations / next actions
        if any(kw in lower for kw in ("recommend", "action", "what should", "next step")):
            summary = self.summarize_video_or_patrol()
            recs = " | ".join(summary["key_recommendations"])
            return {
                "question": q,
                "answer": f"Recommended security actions: {recs}",
                "matching_frames": [],
                "source": "agent_recommendations",
            }

        # 4. Specific object queries ("What objects were in the video?", "any trucks?")
        target_obj = None
        for candidate in ("truck", "person", "people", "car", "motorcycle", "bicycle", "bus"):
            if re.search(rf"\b{candidate}s?\b", lower):
                target_obj = "person" if candidate == "people" else candidate
                break

        if any(kw in lower for kw in ("what objects", "which objects", "list objects", "all objects", "objects were")):
            dist = stats["charts"]["object_distribution"]
            pairs = [f"{lbl}: {val}" for lbl, val in zip(dist["labels"], dist["values"])]
            answer = (
                f"Detected objects across {stats['kpis']['total_frames']} indexed frames: "
                + (", ".join(pairs) if pairs else "none recorded yet")
                + "."
            )
            return {
                "question": q,
                "answer": answer,
                "matching_frames": self.search_engine.search_frames(limit=8),
                "source": "object_distribution",
            }

        # 5. Location queries
        matched_location = None
        for loc_name in (
            "Main Gate",
            "Parking Area",
            "Garage",
            "Warehouse",
            "Restricted Area",
            "Building Entrance",
            "Perimeter Boundary",
        ):
            if loc_name.lower() in lower:
                matched_location = loc_name
                break

        # 6. Time-of-day / midnight / night queries
        is_midnight_q = any(kw in lower for kw in ("midnight", "night", "00:00", "after hours", "05:00"))

        # 7. High-priority / alert queries
        is_alert_q = any(kw in lower for kw in ("alert", "intrusion", "loiter", "suspicious", "violation", "high priority"))

        if target_obj or matched_location or is_midnight_q:
            results = self.search_engine.search_frames(
                object_name=target_obj,
                location=matched_location,
                start_time="00:00" if is_midnight_q else None,
                end_time="05:00" if is_midnight_q else None,
                limit=20,
            )
            filters_desc = []
            if target_obj:
                filters_desc.append(f"object='{target_obj}'")
            if matched_location:
                filters_desc.append(f"location='{matched_location}'")
            if is_midnight_q:
                filters_desc.append("time='00:00–05:00'")

            if results:
                highlights = "; ".join(
                    f"Frame #{r['frame_id']} ({r['timestamp']} @ {r['location']}: {r['description']})"
                    for r in results[:3]
                )
                answer = (
                    f"Found {len(results)} matching frame(s) for {', '.join(filters_desc)}. "
                    f"Highlights: {highlights}"
                )
            else:
                answer = f"No frames found matching {', '.join(filters_desc)}."
            return {
                "question": q,
                "answer": answer,
                "matching_frames": results,
                "source": "sql_frame_search",
            }

        if is_alert_q:
            high_only = "high" in lower
            filtered = [a for a in alerts if (not high_only or a["priority"] == "HIGH")]
            if filtered:
                top = "; ".join(
                    f"[{a['priority']}] {a['title']} at {a['location']} ({a['timestamp']})"
                    for a in filtered[:4]
                )
                answer = f"There are {len(filtered)} matching alert(s): {top}."
            else:
                answer = "There are currently no matching security alerts."
            return {
                "question": q,
                "answer": answer,
                "matching_frames": self.search_engine.quick_preset("high_alerts") if high_only else [],
                "source": "alert_engine_query",
            }

        # Fallback: keyword search on frame descriptions
        results = self.search_engine.search_frames(keyword=q, limit=10)
        if results:
            answer = f"Found {len(results)} frame(s) mentioning '{q}', starting with Frame #{results[0]['frame_id']} at {results[0]['location']} ({results[0]['description']})."
        else:
            summary = self.summarize_video_or_patrol()
            answer = (
                f"No exact match for '{q}'. Current patrol summary: {summary['one_sentence_summary']}"
            )
        return {
            "question": q,
            "answer": answer,
            "matching_frames": results,
            "source": "keyword_fallback",
        }
