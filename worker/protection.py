"""Use the ECS agent to protect the current task during message processing."""

import json
import time
from contextlib import contextmanager

import urllib3


class TaskProtection:
    def __init__(self, agent_uri, clock=time.monotonic):
        if not agent_uri:
            raise SystemExit("ECS task protection endpoint is required")
        self.endpoint = agent_uri.rstrip("/") + "/task-protection/v1/state"
        self.http = urllib3.PoolManager()
        self.clock = clock
        self.refresh_at = 0

    def _set(self, enabled):
        payload = {"ProtectionEnabled": enabled}
        if enabled:
            payload["ExpiresInMinutes"] = 5
        response = self.http.request(
            "PUT", self.endpoint, json=payload, retries=False, redirect=False,
            timeout=urllib3.Timeout(connect=1, read=3),
        )
        if response.status != 200 or json.loads(response.data).get(
                "protection", {}).get("ProtectionEnabled") is not enabled:
            raise RuntimeError("Task protection not confirmed")

    def renew(self):
        now = self.clock()
        if now >= self.refresh_at:
            self._set(True)
            self.refresh_at = now + 120

    @contextmanager
    def active(self):
        self.refresh_at = 0
        self.renew()
        try:
            yield
        finally:
            self._set(False)
