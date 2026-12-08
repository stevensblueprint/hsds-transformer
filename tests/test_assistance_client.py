import asyncio
import json
from uuid import uuid4

import httpx
import pytest

from scripts.demo_assistance_client import (
    FIXTURES,
    AssistanceUnavailable,
    request_assistance,
    review_mapping,
)
from src.api.assistance import REQUEST, mock_provider


def mock_transport(payload, result, *, status_code=200, **overrides):
    body = {
        "schema_version": payload.schema_version,
        "attempt_id": str(uuid4()),
        "status": "available",
        "provider": "mock",
        "requires_review": True,
        "usage": {"input_tokens": None, "output_tokens": None, "cost_usd": 0, "reason": "no_model_called"},
        "identity": payload.model_dump(mode="json", exclude={"task", "source_fields", "target_fields", "findings"}),
        "result": result,
        **overrides,
    }
    return httpx.MockTransport(lambda request: httpx.Response(status_code, json=body))


def test_mapping_review_is_explicit_and_bound_to_current_versions():
    payload = REQUEST.validate_json((FIXTURES / "mapping.json").read_bytes())
    result = json.loads(asyncio.run(mock_provider(payload)))
    with httpx.Client(base_url="http://127.0.0.1", transport=mock_transport(payload, result)) as client:
        proposal = request_assistance(client, payload)
    assert proposal.result.abstained_fields == ["ambiguous_label"]
    rejected = set()
    assert review_mapping(proposal, payload, "approve", rejected) == "approved"
    assert review_mapping(proposal, payload, "reject", rejected) == "rejected"
    assert review_mapping(proposal, payload, "approve", rejected) == "rejected"
    for field, value in (
        ("source_version", "next-source"),
        ("mapping_version", "next-mapping"),
        ("contract_version", "next-contract"),
        ("request_id", uuid4()),
    ):
        assert review_mapping(proposal, payload.model_copy(update={field: value}), "approve", rejected) == "stale"


def test_client_diagnostic_preserves_evidence_and_rejects_wrong_task():
    payload = REQUEST.validate_json((FIXTURES / "diagnostic.json").read_bytes())
    result = json.loads(asyncio.run(mock_provider(payload)))
    with httpx.Client(base_url="http://127.0.0.1", transport=mock_transport(payload, result)) as client:
        proposal = request_assistance(client, payload)
    assert proposal.result.explanations[0].evidence_id == payload.findings[0].evidence_id
    wrong = {"task": "mapping_suggestions", "suggestions": [], "abstained_fields": []}
    with httpx.Client(base_url="http://127.0.0.1", transport=mock_transport(payload, wrong)) as client:
        with pytest.raises(AssistanceUnavailable, match="response_task_mismatch"):
            request_assistance(client, payload)


def test_client_rejects_invalid_response():
    payload = REQUEST.validate_json((FIXTURES / "mapping.json").read_bytes())
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="invalid JSON"))
    with httpx.Client(base_url="http://127.0.0.1", transport=transport) as client:
        with pytest.raises(AssistanceUnavailable, match="transport_or_invalid_response"):
            request_assistance(client, payload)
