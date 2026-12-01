"""
Production WSGI entry point for cloud deployments (Render, Railway, Gunicorn, PythonAnywhere).

Run with:
    gunicorn wsgi:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app

app = create_app()
application = app
