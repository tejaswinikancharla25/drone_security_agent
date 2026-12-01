"""Shared pytest fixtures using isolated temporary SQLite databases."""

import os
import sys
import pytest

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.db import init_db
from app import create_app


@pytest.fixture
def temp_db(tmp_path):
    """Create a fresh initialized temporary SQLite database per test."""
    db_file = str(tmp_path / "test_drone_security.db")
    init_db(db_file)
    return db_file


@pytest.fixture
def test_client(tmp_path):
    """Create a Flask test client backed by an isolated seeded temporary DB."""
    db_file = str(tmp_path / "test_flask_app.db")
    flask_app = create_app(db_path=db_file, seed_initial_data=True)
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as client:
        yield client
    # Ensure simulator thread is stopped after test
    sim = flask_app.extensions.get("drone_simulator")
    if sim and sim.get_status()["is_running"]:
        sim.stop()
