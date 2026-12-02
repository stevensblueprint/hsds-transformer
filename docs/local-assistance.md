# Local mock assistance — BLU-55 December 8 checkpoint

Contracts are **0.1-provisional**, proposed for Luke's BLU-52 and both teams'
BLU-42 review. This implements the scoped local mock checkpoint, not the full
authenticated/paid-provider ticket. No approved provider or budget is inferred.

## Run and demonstrate

Use the repository's Python 3.13 environment with API and test dependencies
(`uv sync --locked --extra api` with the pinned uv 0.11.21; the default dev
dependency group supplies tests, matching CI).
Start from the repository root in PowerShell:

```powershell
$env:HSDS_ASSISTANCE_MODE = 'mock'
python -m uvicorn src.api.assistance:app --host 127.0.0.1 --port 8001 --no-access-log
```

On bash, prefix the uvicorn command with `HSDS_ASSISTANCE_MODE=mock` instead.
Omit the variable or set it to `off` to disable requests (503 with a manual
fallback). Any other mode fails startup. There is no real provider implementation,
provider credential lookup, network inference, tool invocation or paid call path.

In another terminal (use `curl.exe` on Windows):

```text
curl -s http://127.0.0.1:8001/v0/contracts
curl -s -H "Content-Type: application/json" --data-binary @tests/fixtures/assistance/mapping.json http://127.0.0.1:8001/v0/assist
curl -s -H "Content-Type: application/json" --data-binary @tests/fixtures/assistance/diagnostic.json http://127.0.0.1:8001/v0/assist
python -m pytest tests/test_assistance.py -q
```

Expected mapping result: candidate `name -> name`, abstention for
`ambiguous_label`. This is only a fixture mock, not an accuracy claim or an
approved mapping. Expected diagnostic result: the same finding's evidence ID,
record, field and rule with a fixed manual-review next step. No correction is
applied, no validator executes here and no validity/pass decision is made.
The fault tests replace the adapter inside the test process to demonstrate
invalid JSON/schema, unsupported evidence, exception and timeout fallback.
There is no HTTP switch for simulated failures or selecting a provider.

The existing transformer app (`src.api.app:app`), Docker APP_MODULE and deployed
routes are unchanged. This separate backend app deliberately avoids the existing
transform API's JSON-body logger. Do not mount it behind that middleware or expose
it remotely. This local-only prototype has no authentication and must bind to
loopback, with access logs disabled (URLs/query strings can contain private text).
It is for trusted local developers with synthetic fixtures only, not untrusted
multi-user operation. No CORS policy enabling browser origins is added.

## Proposed contract

`GET /v0/contracts` returns self-contained JSON Schemas for the discriminated
request union, full response envelope union and both result types. Each schema's `$defs` and references belong
to that individual schema document. `POST /v0/assist` parses bounded JSON through
the request schema and independently validates adapter output through the
task-specific result schema and reference checks. The assembled HTTP response is
also checked against the published envelope schema, which separates available
results from unavailable/error responses and fixes review and no-model usage
semantics. Unknown properties, task
names and versions are rejected. These schemas need approval before clients
depend on their names or wire formats.

| Request field | Meaning |
| --- | --- |
| schema_version | Literal `0.1-provisional` |
| request_id | Caller UUID for correlation; each attempt also gets a server UUID |
| source_version / mapping_version / contract_version | Required opaque versions echoed in the response; caller checks against current state |
| task | `mapping_suggestions` or `diagnostic_explanation` |
| source_fields / target_fields | Mapping-only unique field identifiers; 1–50 each |
| findings | Diagnostic-only 1–25 findings with unique evidence IDs, record ID, field and rule ID |

Identifiers allow ASCII letters, numbers, `_ . : -`, up to 128 characters.
There are no raw values, prompts, freeform errors, uploads, URLs, code or tool
fields. This intentionally narrow synthetic contract is not yet an adapter for
all real CSV column names; BLU-52 must agree field IDs/display-name handling.
Findings are assumed to come from the caller's deterministic validator; this
stateless mock does not authenticate or independently verify their provenance.

Every response includes schema version, attempt ID, provider, status,
`requires_review: true` and usage metadata. Parsed requests get their exact
identity echoed. An available result is task-specific. Mapping output must
account for every source exactly once, with allowlisted, unique targets;
diagnostic output must preserve every evidence tuple exactly once. Missing,
duplicate, cross-record or invented references fail the output check.

Repeated calls receive new attempt IDs and deterministic mock content. Nothing
is persisted, cached, approved or modified. There is no claim of idempotent job
execution or stale-version enforcement: callers must discard responses whose
source/mapping/contract versions no longer match the current review. Future
approval/version storage belongs to the shared lifecycle work.

## Failure and resource boundaries

| Outcome | HTTP / error.code | Caller behavior |
| --- | --- | --- |
| Disabled | 503 / disabled | Keep manual flow usable |
| Wrong media type | 415 / unsupported_media_type | Send application/json |
| Body exceeds 16 KiB | 413 / input_too_large | Minimize synthetic context |
| Malformed JSON or schema | 422 / invalid_request | Fix against provisional schema; no submitted values echoed |
| Four adapter calls already active | 429 / busy | Offer manual flow; retry only by caller choice |
| Adapter exceeds one second | 200 unavailable / provider_timeout | Ignore assistance; retain deterministic report |
| Bad output or adapter exception | 200 unavailable / invalid_or_unavailable_output | Same manual fallback |
| Valid mock result | 200 available | Show as a reviewable candidate only |

Input is byte-bounded while streaming, regardless of Content-Length. Output is
bounded to 16 KiB before JSON parsing; the in-process mock itself is bounded by
the schema sizes. Concurrency is process-local (four), with zero retries and no
cross-worker limit. Cancellation/timeout releases the slot and returns no late
result. The timeout governs adapter execution, not slow HTTP upload/transport;
this is not a public-service admission controller.

Application logs contain only generated attempt ID, categorical outcome,
elapsed milliseconds, mode and no-model usage. No request identifiers supplied
by users, body, field names, findings, raw provider exception or output is
logged. Usage reports tokens as null, cost as zero and `no_model_called`; zero
cost is justified only by this mock implementation. Request/response objects
exist in process memory for the request; there is no intentional disk retention
or application cache. No external regional processing occurs in this slice.

## Review gates and remaining work

- Luke plus mapping/validation teams: agree task names, identities, evidence
  tuples, schema versioning and examples under BLU-52/42. These fixtures do not
  establish HSDS validity or domain quality benchmarks.
- Before any remote/paid use: implement and test identity/authorization, 401/403,
  user isolation, approved regional provider, token/cost/rate limits, global
  concurrency accounting, kill switch, retention and reviewed runtime secrets.
  Current mock concurrency and payload bounds do not satisfy those paid gates.
- BLU-56: integrate approved contracts with team clients and their demos. No
  credentials or provider secrets belong in those clients.
- AWS service recovery/release remains BLU-51/54. No deployment configuration is
  changed by this checkpoint, and no AWS access is needed for these local demos.
