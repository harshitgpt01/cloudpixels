FROM python:3.14.10-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -m pip check
COPY worker/ worker/
USER 10001:10001
CMD ["python", "-m", "worker"]

FROM runtime AS test
USER root
COPY requirements-dev.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements-dev.txt && python -m pip check
COPY tests/ tests/
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM runtime AS worker
