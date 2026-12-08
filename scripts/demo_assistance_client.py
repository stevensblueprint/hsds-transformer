"""Run either workstream's synthetic example against the local mock."""

import argparse
import os
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import httpx
from pydantic import ValidationError

from src.api.assistance import (
    REQUEST,
    RESPONSE,
    AvailableResponse,
    DiagnosticRequest,
    Identity,
    MappingRequest,
    UnavailableResponse,
    validate_result,
)


FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "assistance"


class AssistanceUnavailable(Exception):
    """The caller can continue with manual mapping or deterministic findings."""


def request_assistance(
    client: httpx.Client,
    payload: MappingRequest | DiagnosticRequest,
) -> AvailableResponse:
    """Check the complete envelope, originating request, and expected task."""
    try:
        reply = client.post("/v0/assist", json=payload.model_dump(mode="json"))
        response = RESPONSE.validate_json(reply.content)
    except (httpx.RequestError, ValidationError):
        raise AssistanceUnavailable("transport_or_invalid_response") from None
    if isinstance(response, UnavailableResponse):
        raise AssistanceUnavailable(response.error.code)
    identity = payload.model_dump(include=set(Identity.model_fields))
    if reply.status_code != 200 or response.identity.model_dump() != identity:
        raise AssistanceUnavailable("response_identity_mismatch")
    if response.result.task != payload.task:
        raise AssistanceUnavailable("response_task_mismatch")
    try:
        validate_result(payload, response.result.model_dump_json())
    except ValueError:
        raise AssistanceUnavailable("ungrounded_response") from None
    return response


def review_mapping(
    proposal: AvailableResponse,
    current: MappingRequest,
    decision: Literal["approve", "reject"],
    rejected: set[UUID],
) -> Literal["rejected", "stale", "approved"]:
    """Decide against the current request snapshot without writing any data."""
    if proposal.result.task != current.task or proposal.identity.model_dump() != current.model_dump(
        include=set(Identity.model_fields)
    ):
        return "stale"
    if decision == "reject":
        rejected.add(current.request_id)
    return "rejected" if current.request_id in rejected else "approved"


def demonstrate_mapping(client: httpx.Client, payload: MappingRequest) -> None:
    proposal = request_assistance(client, payload)
    print(f"First draft {payload.mapping_version}: {proposal.result.model_dump_json()}")
    choice = input("Type reject to decline the first draft: ").strip()
    if choice != "reject":
        return
    rejected: set[UUID] = set()
    print(f"First draft: {review_mapping(proposal, payload, 'reject', rejected)}")

    revised = MappingRequest.model_validate({
        **payload.model_dump(), "request_id": uuid4(), "mapping_version": "draft-2",
        "target_fields": ["name", "description", "ambiguous_label"],
    })
    print(f"First draft after revision: {review_mapping(proposal, revised, 'approve', rejected)}")
    replacement = request_assistance(client, revised)
    print(f"Revised draft {revised.mapping_version}: {replacement.result.model_dump_json()}")
    if input("Type approve to approve the revised version in this demo: ").strip() == "approve":
        print(f"Revised draft: {review_mapping(replacement, revised, 'approve', rejected)} (demo only)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=("mapping", "diagnostic"))
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    token = os.environ.get("HSDS_ASSISTANCE_TOKEN")
    if not token:
        parser.error("set HSDS_ASSISTANCE_TOKEN to your disposable local bearer token")
    payload = REQUEST.validate_json((FIXTURES / f"{args.example}.json").read_bytes())
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=3,
        trust_env=False,
    ) as client:
        try:
            if isinstance(payload, MappingRequest):
                demonstrate_mapping(client, payload)
            else:
                proposal = request_assistance(client, payload)
                print(proposal.result.model_dump_json())
                print("Review the existing finding and choose a correction manually. Validation remains pending.")
        except AssistanceUnavailable as exc:
            print(f"Assistance unavailable ({exc}). Continue manually with the deterministic workflow.")
            return 1
        except EOFError:
            print("Review ended before a decision was entered for the current draft.")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
