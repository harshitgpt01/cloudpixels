# CloudPixels

UC15 asynchronous thumbnail service. See [approved design and rubric](docs/REQUIREMENTS.md), [current evidence](docs/PROJECT_STATUS.md) and [release checks](docs/PRODUCTION.md).

## Local checks

Use CPython 3.14.10. In PowerShell from a clean checkout, use the full path to python.exe if the Windows app alias takes precedence.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

On Linux use python3.14 and .venv/bin/python. Tests use synthetic images and require no AWS account. Runtime packages are pinned separately from test tools. Keep local fixtures and unredacted evidence under .local/ and evidence/raw/ respectively.

The worker package owns image processing. Queue polling and AWS adapters belong in separate modules at M4. Terraform will own infrastructure and releases. API and UI work follows the academic pipeline.

Do not deploy from this checkout. AWS identity, cost coverage and production readiness are unverified. See [project rules](AGENTS.md) for approval requirements.
