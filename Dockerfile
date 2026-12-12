FROM python:3.14.10-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -m pip check
COPY worker/ worker/
USER 10001:10001

FROM runtime AS test
USER root
COPY requirements-dev.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements-dev.txt && python -m pip check
COPY tests/ tests/
USER 10001:10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
