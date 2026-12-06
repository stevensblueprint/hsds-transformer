"""Opt-in local mock app. Provisional BLU-52/42 contracts; no paid provider."""

import asyncio
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

from .assistance_access import AccessDenied, LocalAccess

VERSION = "0.1-provisional"
MAX_BYTES = 16384
# Diagnostic results repeat each finding and add a fixed review instruction.
MAX_RESULT_BYTES = 2 * MAX_BYTES
TIMEOUT_SECONDS = 1.0
logger = logging.getLogger("hsds.assistance")
Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Identity(StrictModel):
    schema_version: Literal["0.1-provisional"]
    request_id: UUID
    source_version: Identifier
    mapping_version: Identifier
    contract_version: Identifier


class MappingRequest(Identity):
    task: Literal["mapping_suggestions"]
    source_fields: Annotated[list[Identifier], Field(min_length=1, max_length=50)]
    target_fields: Annotated[list[Identifier], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def unique_fields(self):
        for values in (self.source_fields, self.target_fields):
            if len(values) != len(set(values)):
                raise ValueError("duplicate fields")
        return self


class Finding(StrictModel):
    evidence_id: Identifier
    record_id: Identifier
    field: Identifier
    rule_id: Identifier


class DiagnosticRequest(Identity):
    task: Literal["diagnostic_explanation"]
    findings: Annotated[list[Finding], Field(min_length=1, max_length=25)]

    @model_validator(mode="after")
    def unique_evidence(self):
        ids = [item.evidence_id for item in self.findings]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate evidence")
        return self


TaskRequest = Annotated[MappingRequest | DiagnosticRequest, Field(discriminator="task")]
REQUEST = TypeAdapter(TaskRequest)


class Suggestion(StrictModel):
    source_field: Identifier
    target_field: Identifier


class MappingResult(StrictModel):
    task: Literal["mapping_suggestions"]
    suggestions: Annotated[list[Suggestion], Field(max_length=50)]
    abstained_fields: Annotated[list[Identifier], Field(max_length=50)]


class Explanation(Finding):
    next_step: Literal["Review the referenced deterministic rule and record; choose any correction manually."]


class DiagnosticResult(StrictModel):
    task: Literal["diagnostic_explanation"]
    explanations: Annotated[list[Explanation], Field(max_length=25)]


class MockUsage(StrictModel):
    input_tokens: None
    output_tokens: None
    cost_usd: Literal[0]
    reason: Literal["no_model_called"]


class ResponseBase(StrictModel):
    schema_version: Literal["0.1-provisional"]
    attempt_id: UUID
    requires_review: Literal[True]
    usage: MockUsage


class AvailableResponse(ResponseBase):
    status: Literal["available"]
    provider: Literal["mock"]
    identity: Identity
    result: Annotated[MappingResult | DiagnosticResult, Field(discriminator="task")]


class AssistanceError(StrictModel):
    code: Literal["disabled", "unsupported_media_type", "input_too_large", "invalid_request",
                  "busy", "provider_timeout", "invalid_or_unavailable_output", "unauthorized",
                  "forbidden", "rate_limited", "budget_exhausted", "budget_unavailable"]
    next_step: Literal["Continue with manual mapping or the deterministic validation report."]


class UnavailableResponse(ResponseBase):
    status: Literal["unavailable"]
    provider: Literal["mock", "disabled"]
    identity: Identity | None = None
    error: AssistanceError


RESPONSE = TypeAdapter(Annotated[AvailableResponse | UnavailableResponse, Field(discriminator="status")])


async def mock_provider(payload: MappingRequest | DiagnosticRequest) -> str:
    """Only exact-name candidates and evidence templates; never execute source text."""
    if isinstance(payload, MappingRequest):
        result = MappingResult(
            task=payload.task,
            suggestions=[Suggestion(source_field=name, target_field=name)
                         for name in payload.source_fields if name in payload.target_fields],
            abstained_fields=[name for name in payload.source_fields if name not in payload.target_fields],
        )
    else:
        result = DiagnosticResult(task=payload.task, explanations=[
            Explanation(**item.model_dump(), next_step="Review the referenced deterministic rule and record; choose any correction manually.")
            for item in payload.findings
        ])
    return result.model_dump_json()


def validate_result(payload, raw):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_RESULT_BYTES:
        raise ValueError("invalid output size")
    model = MappingResult if isinstance(payload, MappingRequest) else DiagnosticResult
    result = model.model_validate_json(raw)
    if isinstance(result, MappingResult):
        sources = [item.source_field for item in result.suggestions]
        targets = [item.target_field for item in result.suggestions]
        accounted = sources + result.abstained_fields
        if (len(accounted) != len(set(accounted)) or set(accounted) != set(payload.source_fields)
                or len(targets) != len(set(targets)) or not set(targets) <= set(payload.target_fields)):
            raise ValueError("ungrounded mapping output")
    else:
        expected = {item.evidence_id: item.model_dump() for item in payload.findings}
        actual = [item.model_dump(exclude={"next_step"}) for item in result.explanations]
        if len(actual) != len(expected) or {item["evidence_id"] for item in actual} != set(expected):
            raise ValueError("missing or duplicate evidence")
        if any(item != expected[item["evidence_id"]] for item in actual):
            raise ValueError("unsupported evidence")
    return result


def create_app(*, mode=None, provider=mock_provider, timeout=TIMEOUT_SECONDS, access=None):
    """Provider injection is for tests only; there is no runtime provider selector."""
    selected = os.getenv("HSDS_ASSISTANCE_MODE", "off") if mode is None else mode
    if selected not in ("off", "mock"):
        raise ValueError("HSDS_ASSISTANCE_MODE must be off or mock")
    access = (access or LocalAccess.from_env()) if selected == "mock" else None
    @asynccontextmanager
    async def lifespan(app):
        # Uvicorn configures its own loggers, not the application's INFO logger.
        # Keep metadata visible without enabling root/httpx body or URL logging.
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
        previous_level, previous_propagate = logger.level, logger.propagate
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler)
        try:
            yield
        finally:
            logger.removeHandler(handler)
            handler.close()
            logger.setLevel(previous_level)
            logger.propagate = previous_propagate

    app = FastAPI(title="HSDS local mock assistance (provisional)", version=VERSION,
                  lifespan=lifespan)

    @app.get("/v0/contracts")
    async def contracts():
        return {"status": "provisional", "schema_version": VERSION,
                "request": REQUEST.json_schema(),
                "response": RESPONSE.json_schema(),
                "mapping_result": MappingResult.model_json_schema(),
                "diagnostic_result": DiagnosticResult.model_json_schema()}

    @app.get("/v0/budget")
    async def budget(request: Request):
        try:
            if selected == "off" or os.getenv("HSDS_ASSISTANCE_KILL_SWITCH") == "1" or access.disabled():
                raise AccessDenied("disabled", 503)
            user = access.authenticate(request.headers.get("authorization"))
            return JSONResponse({"user_id": user.user_id, "window": "UTC admission day",
                                 "usage": access.ledger.usage(user.user_id)},
                                headers={"Cache-Control": "no-store"})
        except AccessDenied as exc:
            headers = {"Cache-Control": "no-store"}
            if exc.status == 401:
                headers["WWW-Authenticate"] = "Bearer"
            return JSONResponse({"error": {"code": exc.code}}, status_code=exc.status, headers=headers)

    @app.post("/v0/assist")
    async def assist(request: Request):
        attempt_id = str(uuid4())
        started = time.perf_counter()
        outcome = "invalid_request"

        def response(status, code, payload=None, result=None):
            body = {"schema_version": VERSION, "attempt_id": attempt_id,
                    "status": "available" if result is not None else "unavailable",
                    "provider": "mock" if selected == "mock" else "disabled",
                    "requires_review": True,
                    "usage": {"input_tokens": None, "output_tokens": None,
                              "cost_usd": 0, "reason": "no_model_called"}}
            if payload is not None:
                body["identity"] = payload.model_dump(mode="json", include=set(Identity.model_fields))
            if result is not None:
                body["result"] = result.model_dump()
            else:
                body["error"] = {"code": code, "next_step": "Continue with manual mapping or the deterministic validation report."}
            validated = RESPONSE.validate_json(json.dumps(body))
            return JSONResponse(validated.model_dump(mode="json", exclude_unset=True), status_code=status, headers={
                "Cache-Control": "no-store", "X-API-REQUEST-ID": attempt_id})

        try:
            if selected == "off":
                outcome = "disabled"
                return response(503, outcome)
            if os.getenv("HSDS_ASSISTANCE_KILL_SWITCH") == "1" or access.disabled():
                outcome = "disabled"
                return response(503, outcome)
            user = access.authenticate(request.headers.get("authorization"))
            if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
                outcome = "unsupported_media_type"
                return response(415, outcome)
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BYTES:
                    outcome = "input_too_large"
                    return response(413, outcome)
                body.extend(chunk)
            try:
                payload = REQUEST.validate_json(bytes(body))
            except (ValidationError, ValueError):
                return response(422, "invalid_request")
            access.authorize(user, payload.task)
            # Conservative local work quota, not measured model tokens. Zero-cost
            # mock is the only runtime adapter; real pricing must be approved first.
            access.ledger.reserve(attempt_id, user.user_id, len(body) + MAX_RESULT_BYTES, 0)
            try:
                raw = await asyncio.wait_for(provider(payload), timeout=timeout)
                result = validate_result(payload, raw)
            except TimeoutError:
                outcome = "provider_timeout"
                return response(200, outcome, payload)
            except Exception:
                # Never stringify provider errors: they can contain submitted context.
                outcome = "invalid_or_unavailable_output"
                return response(200, outcome, payload)
            finally:
                # Every currently supported adapter is a no-network test/mock;
                # there is no uncertain external charge even on timeout/cancel.
                access.ledger.finish(attempt_id, actual_microusd=0)
            outcome = "available"
            return response(200, None, payload, result)
        except AccessDenied as exc:
            outcome = exc.code
            denied = response(exc.status, outcome)
            if exc.status == 401:
                denied.headers["WWW-Authenticate"] = "Bearer"
            return denied
        except asyncio.CancelledError:
            outcome = "canceled"
            raise
        finally:
            logger.info("assistance attempt_id=%s outcome=%s duration_ms=%.2f provider=%s cost_usd=0 usage=no_model_called",
                        attempt_id, outcome, (time.perf_counter() - started) * 1000, selected)

    return app


app = create_app()
