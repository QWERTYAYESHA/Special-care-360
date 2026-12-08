# One image for the API and the background-job worker; the command differs.
#   API:    (default)                     uvicorn main:app
#   Worker: --command uvicorn --args worker:app,...   (see docs/DEPLOYMENT.md section 8)
#
# No credentials are baked in. On Cloud Run set FIREBASE_CREDENTIALS=adc to use
# the service's own identity; elsewhere mount the key file and point
# FIREBASE_SERVICE_ACCOUNT_PATH at it.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080 \
    WEB_CONCURRENCY=1

WORKDIR /app

COPY requirements.txt requirements.lock.txt ./
RUN pip install -r requirements.txt -c requirements.lock.txt

COPY . .

# Run as an unprivileged user.
RUN useradd --system --uid 10001 app && chown -R app /app
USER app

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8080'), timeout=4)"

# One process per container: Cloud Run scales by adding containers, and the
# per-process rate limits stay exact. Raise WEB_CONCURRENCY only on a single VM.
# railway_start.py writes FIREBASE_SERVICE_ACCOUNT_JSON / DRIVE_OAUTH_CLIENT_JSON
# to private files when those variables are set (Railway), then runs uvicorn;
# with neither set it changes nothing.
CMD ["sh", "-c", "exec python railway_start.py --workers ${WEB_CONCURRENCY} --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
