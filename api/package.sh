#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
output=${1:?Provide an absolute output zip path}
case "$output" in /*) ;; *) echo 'Output path must be absolute' >&2; exit 1;; esac
python=${PYTHON:-python3.12}
"$python" -c 'import sys; assert sys.version_info[:2] == (3, 12), "Python 3.12 required"'
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
"$python" -m pip install --disable-pip-version-check --only-binary=:all: --no-compile --target "$build" -r "$root/api/requirements-lambda.txt"
mkdir -p "$build/api" "$build/worker"
cp "$root"/api/{__init__,handler,service,validation}.py "$build/api/"
cp "$root"/worker/{__init__,jobs}.py "$build/worker/"
"$python" - "$build" "$output" <<'PY'
import os, pathlib, sys, zipfile
root, output = map(pathlib.Path, sys.argv[1:])
with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            name = path.relative_to(root).as_posix()
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
PY
