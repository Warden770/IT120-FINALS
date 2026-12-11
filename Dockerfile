# Stage 1: Python, the libraries and the application code.
FROM python:3.13-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /code

# Copied before the code, so Docker reuses this layer until the list changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY wsgi.py .
COPY app ./app

# Run as an ordinary user instead of root.
RUN useradd --create-home --uid 1000 appuser


# Optional stage with the test tools. Only compose.test.yaml builds it.
FROM app AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
USER appuser
CMD ["python", "-m", "pytest", "-v", "-p", "no:cacheprovider"]


# Final stage: the image that runs the system.
FROM app AS final
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=8s --start-period=30s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
# One worker keeps the in-memory option consistent; threads serve several users at once.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "wsgi:app"]
