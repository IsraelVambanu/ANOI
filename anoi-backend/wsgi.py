"""Ponto de entrada WSGI: `gunicorn wsgi:app`."""
from anoi.api import create_app

app = create_app()
