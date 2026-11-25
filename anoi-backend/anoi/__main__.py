"""Servidor de desenvolvimento: `python -m anoi` (em produção use gunicorn)."""
import os

from .api import create_app

if __name__ == "__main__":
    create_app().run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")), debug=False)
