import json
import os
import signal
import socket
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pyotp
from immich_admin import wait_until

IMAGE = os.environ.get("IMAGE")
PASSWORD = "a long enough password"


class Service:
    """Our app, as a local process or as a container when IMAGE is set."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.log = (data_dir / "service.log").open("ab")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.name = f"multi-sync-e2e-{uuid4().hex[:8]}"
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{self.port}/api/", timeout=60)

    def start(self) -> None:
        if IMAGE:
            command = ["docker", "run", "--rm", "--name", self.name, "--add-host=host.docker.internal:host-gateway"]
            command += ["-p", f"127.0.0.1:{self.port}:8080", "-v", f"{self.data_dir}:/data", IMAGE]
        else:
            command = [sys.executable, "-m", "immich_multi_sync"]
        environment = {**os.environ, "DATA_DIR": str(self.data_dir), "PORT": str(self.port)}
        self.process = subprocess.Popen(command, env=environment, stdout=self.log, stderr=self.log)
        wait_until(self.is_up, message="the service did not start")

    def is_up(self) -> bool:
        assert self.process.poll() is None, (self.data_dir / "service.log").read_text()[-3000:]
        try:
            return self.http.get("health").status_code == 204
        except httpx.TransportError:
            return False

    def stop(self) -> None:
        if IMAGE:
            subprocess.run(["docker", "stop", self.name], check=True, capture_output=True)
        else:
            self.process.send_signal(signal.SIGTERM)
        self.process.wait(15)

    def kill(self) -> None:
        if IMAGE:
            subprocess.run(["docker", "kill", self.name], check=True, capture_output=True)
        else:
            self.process.kill()
        self.process.wait(15)

    def call(self, method: str, path: str, body=None):
        response = self.http.request(method, path, json=body)
        assert response.is_success, f"{method} {path}: {response.status_code} {response.text}"
        return response.json() if response.content else None

    def set_up(self) -> None:
        secret = self.call("POST", "auth/setup/totp", {"password": PASSWORD})["secret"]
        self.call("POST", "auth/setup", {"password": PASSWORD, "code": pyotp.TOTP(secret).now()})

    def add_server(self, name: str, url: str, api_key: str) -> int:
        if IMAGE:
            url = url.replace("127.0.0.1", "host.docker.internal").replace("localhost", "host.docker.internal")
        check = self.call("POST", "servers/check", {"url": url, "api_key": api_key})
        assert not check["missing_permissions"]
        return self.call("POST", "servers", {"name": name, "url": url, "api_key": api_key})["id"]

    def sync(self, sync_id: int) -> dict:
        return self.call("GET", f"syncs/{sync_id}")

    def runs(self, sync_id: int) -> list[dict]:
        return self.call("GET", f"syncs/{sync_id}/runs")

    def issues(self, sync_id: int) -> list[dict]:
        return self.call("GET", f"syncs/{sync_id}/runs/{self.runs(sync_id)[0]['id']}")["issues"]

    def follow(self, sync_id: int):
        """Every state of a sync the UI would see."""
        with self.http.stream("GET", "events") as events:
            event = ""
            for line in events.iter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:") and event == "sync":
                    state = json.loads(line[5:])
                    if state["id"] == sync_id:
                        yield state

    def finished(self, sync_id: int, before: tuple | None = None, timeout: float = 90) -> dict:
        def done():
            state = self.sync(sync_id)
            return state if not state["progress"] and finished_at(state) != before and any(finished_at(state)) else None

        return wait_until(done, timeout, f"sync {sync_id} did not finish")

    def run(self, sync_id: int) -> dict:
        before = finished_at(self.sync(sync_id))
        self.call("POST", f"syncs/{sync_id}/run")
        return self.finished(sync_id, before)


def finished_at(state: dict) -> tuple:
    return state["last_checked_at"], (state["last_run"] or {}).get("finished_at")
