"""
Real-Time Thread-Safe Drone Telemetry & Frame Simulator.

Ensures at most one background simulation thread runs at a time and supports
Start, Pause, Resume, Stop, and single-step execution.
"""

import logging
import random
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import config
from modules.frame_indexer import FrameIndexer
from modules.telemetry_processor import TelemetryProcessor

logger = logging.getLogger(__name__)

# Patrol route across all monitored property zones
PATROL_ROUTE: List[str] = [
    "Main Gate",
    "Parking Area",
    "Garage",
    "Building Entrance",
    "Warehouse",
    "Restricted Area",
    "Perimeter Boundary",
]

# Location-specific simulated visual observations for live patrol ticks
LIVE_SCENARIO_POOL: Dict[str, List[str]] = {
    "Main Gate": [
        "A person standing near the main gate.",
        "Blue delivery car passing through the main gate.",
        "Security guard inspecting main gate barrier.",
        "Person remaining near the main gate for observation.",
    ],
    "Parking Area": [
        "Two people walking near parked vehicles.",
        "Silver Toyota Camry parked in the parking area.",
        "White van slowly driving through parking area.",
        "Bicycle parked beside staff parking slot.",
    ],
    "Garage": [
        "Blue Ford F150 truck parked near the garage.",
        "Red pickup truck parked outside garage bay.",
        "Technician walking near the garage door.",
    ],
    "Building Entrance": [
        "Red Honda motorcycle parked near the building entrance.",
        "Person walking toward the building entrance.",
        "Shuttle bus stopped briefly outside building entrance.",
    ],
    "Warehouse": [
        "White truck loading cargo near warehouse bay.",
        "A person walking near the warehouse entrance.",
        "Forklift operator standing near warehouse shutter.",
    ],
    "Restricted Area": [
        "Clear perimeter inside restricted area (no activity).",
        "A black car entering the restricted area.",
        "Unauthorized person walking inside restricted area.",
    ],
    "Perimeter Boundary": [
        "Person riding a bicycle along the perimeter boundary.",
        "Person patrolling along the outer perimeter boundary.",
        "Motorcycle traveling outside perimeter boundary fence.",
    ],
}


class DroneSimulator:
    """
    Thread-safe drone patrol simulator.
    Moves DRONE_001 between zones, generates telemetry, and feeds simulated frames
    through FrameIndexer.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        tick_seconds: float = config.SIMULATION_TICK_SECONDS,
        drone_id: str = config.DEFAULT_DRONE_ID,
    ):
        self.db_path = db_path
        self.tick_seconds = tick_seconds
        self.drone_id = drone_id
        self.indexer = FrameIndexer(db_path=db_path, enable_yolo=False)
        self.telemetry_processor = TelemetryProcessor(db_path=db_path)

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        self._state = "IDLE"  # IDLE, RUNNING, PAUSED, STOPPED
        self._route_index = 0
        self._battery = 92
        self._frames_generated = 0
        self._sim_clock = datetime.now().replace(microsecond=0)
        self._last_result: Optional[Dict[str, Any]] = None

    def get_status(self) -> Dict[str, Any]:
        """Return current simulation state and latest telemetry from SQLite."""
        with self._lock:
            state = self._state
            current_location = PATROL_ROUTE[self._route_index]
            battery = self._battery
            frames_generated = self._frames_generated
            last_result = self._last_result

        latest = self.telemetry_processor.get_latest_telemetry(self.drone_id)
        coords = TelemetryProcessor.get_location_coordinates(
            latest["location"] if latest else current_location
        )

        return {
            "state": state,
            "is_running": state == "RUNNING",
            "is_paused": state == "PAUSED",
            "drone_id": self.drone_id,
            "current_location": latest["location"] if latest else current_location,
            "battery": latest["battery"] if latest else battery,
            "frames_generated_session": frames_generated,
            "latest_telemetry": latest,
            "coordinates": coords,
            "last_frame": last_result,
            "patrol_route": PATROL_ROUTE,
            "locations_meta": config.PROPERTY_LOCATIONS,
        }

    def start(self) -> Dict[str, Any]:
        """Start the background drone simulation if not already running."""
        with self._lock:
            if self._state == "RUNNING" and self._worker_thread and self._worker_thread.is_alive():
                return {"started": False, "message": "Simulation is already running.", "state": self._state}

            if self._state == "PAUSED" and self._worker_thread and self._worker_thread.is_alive():
                self._pause_event.clear()
                self._state = "RUNNING"
                return {"started": True, "message": "Simulation resumed.", "state": self._state}

            self._stop_event.clear()
            self._pause_event.clear()
            self._state = "RUNNING"
            self._sim_clock = datetime.now().replace(microsecond=0)

            self._worker_thread = threading.Thread(
                target=self._run_loop,
                name="DroneSimulatorWorker",
                daemon=True,
            )
            self._worker_thread.start()

        logger.info("Drone simulation started for %s", self.drone_id)
        return {"started": True, "message": "Drone simulation started.", "state": "RUNNING"}

    def pause(self) -> Dict[str, Any]:
        """Pause the running simulation."""
        with self._lock:
            if self._state != "RUNNING":
                return {"paused": False, "message": f"Cannot pause from state {self._state}.", "state": self._state}
            self._pause_event.set()
            self._state = "PAUSED"
        logger.info("Drone simulation paused.")
        return {"paused": True, "message": "Drone simulation paused.", "state": "PAUSED"}

    def resume(self) -> Dict[str, Any]:
        """Resume a paused simulation."""
        with self._lock:
            if self._state != "PAUSED":
                return {"resumed": False, "message": f"Cannot resume from state {self._state}.", "state": self._state}
            self._pause_event.clear()
            self._state = "RUNNING"
        logger.info("Drone simulation resumed.")
        return {"resumed": True, "message": "Drone simulation resumed.", "state": "RUNNING"}

    def stop(self) -> Dict[str, Any]:
        """Stop the background drone simulation cleanly."""
        thread_to_join: Optional[threading.Thread] = None
        with self._lock:
            self._stop_event.set()
            self._pause_event.clear()
            self._state = "STOPPED"
            thread_to_join = self._worker_thread

        if thread_to_join and thread_to_join.is_alive() and threading.current_thread() != thread_to_join:
            thread_to_join.join(timeout=2.0)

        # Record a stationary "Landed" telemetry snapshot
        with self._lock:
            loc = PATROL_ROUTE[self._route_index]
            bat = self._battery
            ts = self._sim_clock.strftime("%Y-%m-%d %H:%M:%S")
        self.telemetry_processor.record_telemetry(
            {
                "drone_id": self.drone_id,
                "timestamp": ts,
                "location": loc,
                "altitude": 0.0,
                "speed": 0.0,
                "battery": bat,
                "status": "Landed / Stopped",
            }
        )
        logger.info("Drone simulation stopped.")
        return {"stopped": True, "message": "Drone simulation stopped.", "state": "STOPPED"}

    def set_battery(self, battery: int) -> None:
        """Set simulated battery level (useful for testing or low-battery demos)."""
        with self._lock:
            self._battery = max(0, min(100, int(battery)))

    def step(
        self,
        custom_description: Optional[str] = None,
        custom_location: Optional[str] = None,
        custom_timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute one simulation step: advance drone location, emit telemetry,
        select/accept a frame observation, and process it through FrameIndexer.
        """
        with self._lock:
            if custom_location and custom_location in config.PROPERTY_LOCATIONS:
                location = custom_location
            else:
                location = PATROL_ROUTE[self._route_index]
                self._route_index = (self._route_index + 1) % len(PATROL_ROUTE)

            self._sim_clock += timedelta(minutes=1)
            timestamp = custom_timestamp or self._sim_clock.strftime("%Y-%m-%d %H:%M:%S")

            # Simulate realistic battery consumption with automatic base recharge at <10%
            if self._battery <= 10:
                self._battery = 95
                flight_status = "Recharged & Resuming Patrol"
            elif self._battery < 20:
                flight_status = "Low Battery - Returning"
            else:
                flight_status = "Flying"

            battery_now = self._battery
            self._battery = max(5, self._battery - 3)

            coords = TelemetryProcessor.get_location_coordinates(location)
            altitude = round(random.uniform(20.0, 32.0), 1)
            speed = round(random.uniform(3.2, 7.8), 1)

            description = custom_description or self._pick_observation(location)

        telemetry = {
            "drone_id": self.drone_id,
            "timestamp": timestamp,
            "latitude": coords["latitude"],
            "longitude": coords["longitude"],
            "location": location,
            "altitude": altitude,
            "speed": speed,
            "battery": battery_now,
            "status": flight_status,
        }

        result = self.indexer.process_frame(
            description=description,
            location=location,
            timestamp=timestamp,
            drone_id=self.drone_id,
            telemetry=telemetry,
        )

        with self._lock:
            self._frames_generated += 1
            self._last_result = result

        return result

    @staticmethod
    def _pick_observation(location: str) -> str:
        pool = LIVE_SCENARIO_POOL.get(location, ["Normal perimeter patrol scan."])
        # Bias toward normal / routine activity so alerts stay realistic
        if len(pool) >= 3 and random.random() < 0.72:
            return pool[0]
        return random.choice(pool)

    def _run_loop(self) -> None:
        logger.debug("Simulation background loop entered.")
        while not self._stop_event.is_set():
            if self._pause_event.is_set():
                time.sleep(0.25)
                continue

            try:
                self.step()
            except Exception as exc:
                logger.exception("Error during simulation step: %s", exc)

            # Sleep in small increments so stop/pause responds quickly
            slept = 0.0
            while slept < self.tick_seconds and not self._stop_event.is_set():
                if self._pause_event.is_set():
                    break
                time.sleep(0.25)
                slept += 0.25
        logger.debug("Simulation background loop exited.")
