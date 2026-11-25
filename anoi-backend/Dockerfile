FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY anoi ./anoi
COPY data/processed ./data/processed
COPY data/curated ./data/curated
COPY data/geo ./data/geo
COPY wsgi.py .

RUN useradd --system --uid 10001 anoi
USER anoi
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/api/v1/health')" || exit 1

CMD ["sh", "-c", "exec gunicorn wsgi:app --bind 0.0.0.0:${PORT} --workers 2 --timeout 30 --access-logfile -"]
