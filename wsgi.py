"""
Production WSGI entry point for cloud deployments (Render, Railway, Gunicorn, PythonAnywhere).

Run with:
    gunicorn wsgi:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT
"""

from app import create_app

app = create_app()
application = app
