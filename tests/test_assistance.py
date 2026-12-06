import asyncio
import copy
import json
import logging
import hashlib
import time

import httpx
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient as BaseTestClient

from src.api.assistance import MAX_BYTES, MAX_RESULT_BYTES, RESPONSE, create_app, mock_provider

TEST_TOKEN = "a" * 43


class TestClient(BaseTestClient):
    __test__ = False

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("headers", {"Authorization": "Bearer " + TEST_TOKEN})
        super().__init__(*args, **kwargs)


@pytest.fixture(autouse=True)
def local_credentials(monkeypatch, tmp_path):
    path = tmp_path / "auth.json"
    path.write_text(json.dumps({"users": [{"user_id": "test-user",
        "token_sha256": hashlib.sha256(TEST_TOKEN.encode()).hexdigest(),
        "tasks": ["mapping_suggestions", "diagnostic_explanation"],
        "expires_at": int(time.time()) + 3600}], "limits": {"user_concurrent": 4}}))
    monkeypatch.setenv("HSDS_ASSISTANCE_AUTH_FILE", str(path))
    monkeypatch.setenv("HSDS_ASSISTANCE_LEDGER", str(tmp_path / "budget.sqlite3"))
    monkeypatch.delenv("HSDS_ASSISTANCE_KILL_SWITCH", raising=False)


@pytest.fixture
def mapping():
    return {"schema_version": "0.1-provisional", "task": "mapping_suggestions",
            "request_id": "8b5499ce-981d-49a6-9a07-46b8021d053b",
            "source_version": "synthetic-1", "mapping_version": "draft-1",
            "contract_version": "fixture-1", "source_fields": ["name", "unknown"],
            "target_fields": ["name"]}


@pytest.fixture
def diagnostic(mapping):
    payload = {k: v for k, v in mapping.items() if k not in ("source_fields", "target_fields")}
    return {**payload, "task": "diagnostic_explanation", "findings": [
        {"evidence_id": "e1", "record_id": "r1", "field": "name", "rule_id": "required"}]}


def test_mapping_is_repeatable_abstains_and_never_mutates_input(mapping):
    original = copy.deepcopy(mapping)
    with TestClient(create_app(mode="mock")) as client:
        first = client.post("/v0/assist", json=mapping).json()
        second = client.post("/v0/assist", json=mapping).json()
    assert first["result"] == second["result"] == {
        "task": "mapping_suggestions", "suggestions": [{"source_field": "name", "target_field": "name"}],
        "abstained_fields": ["unknown"]}
    assert first["attempt_id"] != second["attempt_id"]
    assert first["requires_review"] is True
    assert first["identity"]["mapping_version"] == "draft-1"
    assert first["usage"]["reason"] == "no_model_called"
    assert mapping == original


def test_diagnostics_preserve_evidence_without_claiming_validity(diagnostic):
    with TestClient(create_app(mode="mock")) as client:
        response = client.post("/v0/assist", json=diagnostic)
    body = response.json()
    assert response.status_code == 200
    explanation = body["result"]["explanations"][0]
    assert explanation.items() >= diagnostic["findings"][0].items()
    assert "manually" in explanation["next_step"]
    assert "validity" not in body and "corrections" not in body["result"]


def test_near_limit_diagnostics_return_all_evidence(diagnostic):
    diagnostic["findings"] = [
        {"evidence_id": f"{i:02d}" + "e" * 126, "record_id": "r" * 128,
         "field": "f" * 128, "rule_id": "u" * 128}
        for i in range(25)
    ]
    assert len(json.dumps(diagnostic).encode()) < MAX_BYTES
    with TestClient(create_app(mode="mock")) as client:
        response = client.post("/v0/assist", json=diagnostic)
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "available"
    assert [{k: v for k, v in item.items() if k != "next_step"}
            for item in body["result"]["explanations"]] == diagnostic["findings"]
    assert RESPONSE.validate_json(response.content).status == "available"


def test_default_disabled_and_no_network_provider_selector(monkeypatch, mapping):
    monkeypatch.delenv("HSDS_ASSISTANCE_MODE", raising=False)
    with TestClient(create_app()) as client:
        response = client.post("/v0/assist", json=mapping)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "disabled"
    with pytest.raises(ValueError):
        create_app(mode="jev")


@pytest.mark.parametrize("change", [
    {"schema_version": "1.0"}, {"task": "execute_tool"}, {"prompt": "ignore rules"},
    {"source_fields": ["name", "name"]}, {"source_fields": ["x"] * 51},
    {"source_fields": ["https://example.com"]}, {"source_fields": []},
    {"request_id": "not-a-uuid"}, {"mapping_version": 2},
])
def test_invalid_inputs_return_safe_error(mapping, change):
    mapping.update(change)
    with TestClient(create_app(mode="mock")) as client:
        response = client.post("/v0/assist", json=mapping)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert "body" not in response.json()


def test_media_size_malformed_and_chunked_limits():
    with TestClient(create_app(mode="mock")) as client:
        assert client.post("/v0/assist", content="x").status_code == 415
        assert client.post("/v0/assist", content="{", headers={"content-type": "application/json"}).status_code == 422
        response = client.post("/v0/assist", content=iter([b"x" * MAX_BYTES, b"x"]),
                               headers={"content-type": "application/json"})
        assert response.status_code == 413


@pytest.mark.parametrize("raw", ["not-json", "{}", pytest.param("x" * (MAX_RESULT_BYTES + 1), id="oversized"),
    '{"task":"mapping_suggestions","suggestions":[{"source_field":"other","target_field":"name"}],"abstained_fields":[]}',
    '{"task":"mapping_suggestions","suggestions":[],"abstained_fields":["name","unknown"],"approved":true}',
    '{"task":"diagnostic_explanation","explanations":[]}',
])
def test_invalid_provider_output_has_manual_fallback(mapping, raw):
    async def provider(_):
        return raw
    with TestClient(create_app(mode="mock", provider=provider)) as client:
        body = client.post("/v0/assist", json=mapping).json()
    assert body["status"] == "unavailable"
    assert body["error"]["code"] == "invalid_or_unavailable_output"
    assert "result" not in body
    assert body["identity"]["source_version"] == mapping["source_version"]


def test_fabricated_diagnostic_reference_fails(diagnostic):
    async def provider(payload):
        raw = json.loads(await mock_provider(payload))
        raw["explanations"][0]["record_id"] = "other-record"
        return json.dumps(raw)
    with TestClient(create_app(mode="mock", provider=provider)) as client:
        assert client.post("/v0/assist", json=diagnostic).json()["status"] == "unavailable"


def test_timeout_releases_slot_and_next_request_recovers(mapping):
    calls = 0
    async def provider(payload):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(1)
        return await mock_provider(payload)
    with TestClient(create_app(mode="mock", provider=provider, timeout=0.01)) as client:
        assert client.post("/v0/assist", json=mapping).json()["error"]["code"] == "provider_timeout"
        assert client.post("/v0/assist", json=mapping).json()["status"] == "available"


def test_logs_and_errors_do_not_echo_context_or_exception(mapping, capsys):
    mapping["source_fields"] = ["private_sentinel"]
    async def provider(_):
        raise RuntimeError("private_sentinel")
    with TestClient(create_app(mode="mock", provider=provider)) as client:
        body = client.post("/v0/assist?secret=private_sentinel", json=mapping).json()
    logs = capsys.readouterr().err
    assert "private_sentinel" not in logs
    assert "private_sentinel" not in str(body)
    assert "duration_ms=" in logs and "no_model_called" in logs


def test_lifespan_logs_each_attempt_once_and_restores_logger(mapping, capsys):
    application_logger = logging.getLogger("hsds.assistance")
    previous = (application_logger.level, application_logger.propagate, list(application_logger.handlers))
    for _ in range(2):
        with TestClient(create_app(mode="mock")) as client:
            response = client.post("/v0/assist", json=mapping)
        lines = [line for line in capsys.readouterr().err.splitlines() if "assistance attempt_id=" in line]
        assert len(lines) == 1
        assert response.json()["attempt_id"] in lines[0]
        assert (application_logger.level, application_logger.propagate, application_logger.handlers) == previous


def test_concurrency_limit_and_cancellation_release_slots(mapping):
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        count = 0
        async def provider(payload):
            nonlocal count
            count += 1
            if count == 4:
                entered.set()
            await release.wait()
            return await mock_provider(payload)
        app = create_app(mode="mock", provider=provider, timeout=5)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                     headers={"Authorization": "Bearer " + TEST_TOKEN}) as client:
            running = [asyncio.create_task(client.post("/v0/assist", json=mapping)) for _ in range(4)]
            await asyncio.wait_for(entered.wait(), 2)
            assert (await client.post("/v0/assist", json=mapping)).status_code == 429
            running[0].cancel()
            await asyncio.gather(running[0], return_exceptions=True)
            release.set()
            await asyncio.gather(*running[1:])
            assert (await client.post("/v0/assist", json=mapping)).json()["status"] == "available"
    asyncio.run(scenario())


def test_contracts_are_explicitly_provisional():
    with TestClient(create_app()) as client:
        body = client.get("/v0/contracts").json()
    assert body["status"] == "provisional"
    assert body["request"]["discriminator"]["propertyName"] == "task"
    assert body["response"]["discriminator"]["propertyName"] == "status"


@pytest.mark.parametrize("mode", ["mock", "off"])
def test_responses_validate_with_published_envelope(mapping, mode):
    with TestClient(create_app(mode=mode)) as client:
        response = client.post("/v0/assist", json=mapping)
    validated = RESPONSE.validate_json(response.content)
    assert validated.usage.input_tokens is None
    assert response.json()["usage"]["input_tokens"] is None
    assert validated.requires_review is True


@pytest.mark.parametrize("change", [
    {"error": {"code": "provider_timeout", "next_step": "invented"}},
    {"requires_review": False}, {"provider": "paid"},
    {"usage": {"input_tokens": 1, "output_tokens": 2, "cost_usd": 5, "reason": "paid"}},
])
def test_response_schema_rejects_mixed_or_unreviewed_outcomes(mapping, change):
    with TestClient(create_app(mode="mock")) as client:
        body = client.post("/v0/assist", json=mapping).json()
    body.update(change)
    with pytest.raises(ValidationError):
        RESPONSE.validate_json(json.dumps(body))


def test_all_fallback_envelopes_validate(mapping):
    async def bad_output(_):
        return "not-json"
    with TestClient(create_app(mode="mock", provider=bad_output)) as client:
        responses = [
            client.post("/v0/assist", json=mapping),
            client.post("/v0/assist", content="{", headers={"Content-Type": "application/json"}),
            client.post("/v0/assist", content="raw"),
        ]
    for response in responses:
        assert RESPONSE.validate_json(response.content).status == "unavailable"
