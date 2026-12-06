"""Exercise the provisional mock API over loopback with disposable credentials."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx


ROOT = Path(__file__).resolve().parents[1]


def main():
    fixtures = ROOT / "tests" / "fixtures" / "assistance"
    mapping = json.loads((fixtures / "mapping.json").read_text(encoding="utf-8"))
    diagnostic = json.loads((fixtures / "diagnostic.json").read_text(encoding="utf-8"))
    token = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="hsds-assistance-") as directory:
        auth_path = Path(directory) / "auth.json"
        auth_path.write_text(json.dumps({"users": [{
            "user_id": "smoke-user", "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
            "tasks": ["mapping_suggestions", "diagnostic_explanation"],
            "expires_at": int(time.time()) + 300,
        }], "limits": {"user_daily_requests": 2}}), encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = os.environ.copy()
        env.update(HSDS_ASSISTANCE_AUTH_FILE=str(auth_path), HSDS_ASSISTANCE_MODE="mock",
                   HSDS_ASSISTANCE_LEDGER=str(Path(directory) / "budget.sqlite3"),
                   HSDS_ASSISTANCE_KILL_SWITCH="0")
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "src.api.assistance:app", "--host", "127.0.0.1",
             "--port", str(port), "--no-access-log"], cwd=ROOT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=2) as client:
                for _ in range(50):
                    if server.poll() is not None:
                        raise RuntimeError("Local server exited during startup")
                    try:
                        contracts = client.get("/v0/contracts")
                        if contracts.status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Local server did not become ready")
                assert contracts.json()["schema_version"] == "0.1-provisional"
                print("PASS GET /v0/contracts: 200, 0.1-provisional")
                response = client.post("/v0/assist", json=mapping)
                assert response.status_code == 401 and response.json()["error"]["code"] == "unauthorized"
                print("PASS missing bearer: 401 unauthorized")
                client.headers["Authorization"] = "Bearer " + token
                response = client.post("/v0/assist", json=mapping)
                body = response.json()
                assert response.status_code == 200 and body["status"] == "available"
                assert body["requires_review"] is True and body["usage"]["reason"] == "no_model_called"
                assert body["result"] == {"task": "mapping_suggestions", "suggestions": [
                    {"source_field": "name", "target_field": "name"}], "abstained_fields": ["ambiguous_label"]}
                print("PASS mapping: name -> name; ambiguous_label abstained; review required")
                response = client.post("/v0/assist", json=diagnostic)
                body = response.json()
                assert response.status_code == 200 and body["status"] == "available"
                explanation = body["result"]["explanations"][0]
                assert all(explanation[key] == value for key, value in diagnostic["findings"][0].items())
                assert "manually" in explanation["next_step"] and body["requires_review"] is True
                print("PASS diagnostic: evidence tuple preserved; manual review required")
                response = client.post("/v0/assist", json=mapping)
                assert response.status_code == 429 and response.json()["error"]["code"] == "budget_exhausted"
                response = client.get("/v0/budget")
                assert response.status_code == 200 and response.json()["usage"]["requests"] == 2
                print("PASS quota: third attempt 429 budget_exhausted; two accepted attempts recorded")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
