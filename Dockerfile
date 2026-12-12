FROM python:3.14.10-alpine3.24@sha256:5862d971d1f0ae26b258cefa4e893556b1d3aba81bd2ff30888704ad378bab67 AS dependencies
RUN apk --timeout 30 --no-cache --repositories-file /dev/null \
    --repository https://dl-cdn.alpinelinux.org/alpine/v3.24/main add \
    busybox=1.37.0-r32 busybox-binsh=1.37.0-r32 ssl_client=1.37.0-r32 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 sqlite-libs=3.54.1-r0 zlib=1.4-r0
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -m pip check

FROM dependencies AS test-dependencies
COPY requirements-dev.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: --prefix=/test -r requirements-dev.txt && \
    PYTHONPATH=/test/lib/python3.14/site-packages python -m pip check

FROM dependencies AS stripped
RUN python -m pip uninstall -y pip && rm -rf /usr/local/lib/python3.14/ensurepip

# Copy the complete Alpine filesystem, including the package database, without
# carrying the installer and its bundled libraries in the final image layers.
FROM scratch AS runtime
COPY --from=stripped / /
ENV PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY worker/ worker/
USER 10001:10001
CMD ["python", "-m", "worker"]

FROM runtime AS test
COPY --from=test-dependencies /test/ /usr/local/
COPY tests/ tests/
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM runtime AS worker
