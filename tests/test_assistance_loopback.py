"""Exercise both workstreams through the CLI and a real loopback HTTP server."""

import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

import httpx
import pytest

from scripts.demo_assistance_client import FIXTURES


ROOT = Path(__file__).resolve().parents[1]
TASKS = ["mapping_suggestions", "diagnostic_explanation"]


@pytest.fixture
def loopback_mock(tmp_path):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({
        "users": [{
            "user_id": "local-verification",
            "token_sha256": token_hash,
            "tasks": TASKS,
            "expires_at": int(time.time()) + 120,
        }],
        "limits": {"user_daily_requests": 5},
    }), encoding="utf-8")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, HSDS_ASSISTANCE_MODE="mock", HSDS_ASSISTANCE_AUTH_FILE=str(auth),
               HSDS_ASSISTANCE_LEDGER=str(tmp_path / "budget.sqlite3"), HSDS_ASSISTANCE_KILL_SWITCH="0")
    command = [sys.executable, "-m", "uvicorn", "src.api.assistance:app",
               "--host", "127.0.0.1", "--port", str(port), "--no-access-log"]
    with subprocess.Popen(command, env=env, cwd=ROOT, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as server:
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=2, trust_env=False) as http:
                for _ in range(100):
                    if server.poll() is not None:
                        pytest.fail("Loopback mock exited during startup")
                    try:
                        ready = http.get("/v0/contracts")
                        if ready.status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.05)
                else:
                    pytest.fail("Loopback mock did not become ready")
                yield http, token, port, ready.json()["schema_version"]
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def run_example(task, token, port, *, choices=""):
    command = [sys.executable, "-m", "scripts.demo_assistance_client", task, "--port", str(port)]
    result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, HSDS_ASSISTANCE_TOKEN=token),
                            input=choices, text=True, capture_output=True, timeout=10, check=False)
    # Avoid printing subprocess output until we know it cannot contain the test token.
    if token in result.stdout or token in result.stderr:
        pytest.fail("Example emitted its bearer token")
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_real_loopback_workstream_examples(loopback_mock):
    http, token, port, schema = loopback_mock
    assert schema == "0.1-provisional"
    mapping = json.loads((FIXTURES / "mapping.json").read_text(encoding="utf-8"))
    diagnostic = json.loads((FIXTURES / "diagnostic.json").read_text(encoding="utf-8"))
    headers = {"Authorization": f"Bearer {token}"}

    denied = http.post("/v0/assist", json=mapping)
    assert (denied.status_code, denied.json()["error"]["code"]) == (401, "unauthorized")
    missing = http.post("/v0/assist", json={**diagnostic, "findings": []}, headers=headers)
    assert (missing.status_code, missing.json()["error"]["code"]) == (422, "invalid_request")

    mapping_text = run_example("mapping", token, port, choices="reject\napprove\n")
    first = json.loads(mapping_text.splitlines()[0].split(": ", 1)[1])
    revised_line = next(line for line in mapping_text.splitlines() if line.startswith("Revised draft draft-2: "))
    revised = json.loads(revised_line.split(": ", 1)[1])
    assert first == {
        "task": TASKS[0], "suggestions": [{"source_field": "name", "target_field": "name"}],
        "abstained_fields": ["ambiguous_label"],
    }
    assert "First draft: rejected" in mapping_text
    assert "First draft after revision: stale" in mapping_text
    assert revised == {
        "task": TASKS[0], "suggestions": [
            {"source_field": "name", "target_field": "name"},
            {"source_field": "ambiguous_label", "target_field": "ambiguous_label"},
        ],
        "abstained_fields": [],
    }
    assert mapping_text.count("approved (demo only)") == 1

    diagnostic_text = run_example("diagnostic", token, port)
    result = json.loads(diagnostic_text.splitlines()[0])
    assert result == {"task": TASKS[1], "explanations": [{
        **diagnostic["findings"][0],
        "next_step": "Review the referenced deterministic rule and record; choose any correction manually.",
    }]}
    assert "Validation remains pending." in diagnostic_text

    wire = {}
    for payload in (mapping, diagnostic):
        response = http.post("/v0/assist", json=payload, headers=headers)
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"schema_version", "attempt_id", "status", "provider", "requires_review",
                             "usage", "identity", "result"}
        assert body["identity"] == {key: payload[key] for key in (
            "schema_version", "request_id", "source_version", "mapping_version", "contract_version")}
        assert (body["status"], body["provider"], body["requires_review"]) == ("available", "mock", True)
        assert body["usage"] == {"input_tokens": None, "output_tokens": None, "cost_usd": 0,
                                 "reason": "no_model_called"}
        wire[payload["task"]] = {"http": response.status_code, "usage": body["usage"]}

    limited = http.post("/v0/assist", json=mapping, headers=headers)
    assert (limited.status_code, limited.json()["error"]["code"]) == (429, "budget_exhausted")
    budget = http.get("/v0/budget", headers=headers)
    assert budget.status_code == 200
    assert budget.json()["usage"]["requests"] == 5

    # Inspect the mock app only. The separate transformer and validator never start.
    transform = http.post("/transform")
    assert transform.status_code == 404
    assert "/transform" not in http.get("/openapi.json").json()["paths"]

    evidence = {
        "contract": schema,
        "mapping_input": {key: mapping[key] for key in ("source_version", "mapping_version", "source_fields",
                                                         "target_fields")},
        "mapping_results": {"draft-1": first, "draft-2": revised},
        "mapping_decisions": ["draft-1 rejected", "draft-1 stale", "draft-2 explicitly approved in demo"],
        "diagnostic_input": diagnostic["findings"],
        "diagnostic_result": result,
        "validation": "pending",
        "availability": wire,
        "negative_controls": {
            "missing_bearer": [denied.status_code, "unauthorized"],
            "missing_evidence": [missing.status_code, "invalid_request"],
            "quota": [limited.status_code, "budget_exhausted", budget.json()["usage"]["requests"]],
            "transform_route": transform.status_code,
        },
    }
    print(json.dumps(evidence, indent=2, sort_keys=True))
