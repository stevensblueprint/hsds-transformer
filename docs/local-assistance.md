# Local mock assistance — BLU-55 December 8 checkpoint

Contracts are **0.1-provisional**, proposed for Luke's BLU-52 and both teams'
BLU-42 review. This implements the scoped local mock checkpoint, not the full
paid-provider ticket. Local per-user authentication and persistent admission
limits are included; no approved provider or spending budget is inferred.

## Run and demonstrate

For an automated loopback demonstration, run from the repository root:

```powershell
uv run --locked --extra api python scripts/smoke_local_assistance.py
uv run --locked --extra api python -m pytest tests/test_assistance.py tests/test_assistance_access.py -q
```

The smoke runner starts its own loopback server, uses the checked-in synthetic
fixtures and disposable credentials and ledger, checks the actual response
contents, and stops the server and removes its temporary directory. The test
suite injects invalid adapter output and a timeout in process; those failures
are not selectable through the running HTTP API. See
[local smoke evidence](local-assistance-evidence.md) for one observed run.

Use the repository's Python 3.13 environment with API and test dependencies
(`uv sync --locked --extra api` with the pinned uv 0.11.21; the default dev
dependency group supplies tests, matching CI).
Start from the repository root in PowerShell:

```powershell
python -m src.api.assistance_access --directory .local-assistance
$env:HSDS_ASSISTANCE_AUTH_FILE = (Resolve-Path .local-assistance/auth.json).Path
$env:HSDS_ASSISTANCE_MODE = 'mock'
python -m uvicorn src.api.assistance:app --host 127.0.0.1 --port 8001 --no-access-log
```

Run credential generation once for a **new** directory; it refuses to overwrite
existing credentials or reset the quota database. Tokens expire after eight
hours. Store these files on a private local filesystem: `.local-assistance/`
is gitignored. On POSIX, generated files use mode 0600; on Windows protect the
directory using the account's filesystem ACLs. Do not commit or upload either
file or put tokens in URLs, screenshots or issue evidence. Distribute only each
user's individual token, not the combined credentials file.

On bash, export `HSDS_ASSISTANCE_AUTH_FILE` as the absolute `auth.json` path and
`HSDS_ASSISTANCE_MODE=mock` before starting the same loopback uvicorn command.
Omit the variable or set it to `off` to disable requests (503 with a manual
fallback). Any other mode fails startup. There is no real provider implementation,
provider credential lookup, network inference, tool invocation or paid call path.

In another terminal (use `curl.exe` on Windows):

```powershell
$credentials = Get-Content .local-assistance/credentials.json | ConvertFrom-Json
$token = $credentials.'mapping-user'
curl -s http://127.0.0.1:8001/v0/contracts
curl.exe -s -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@tests/fixtures/assistance/mapping.json" http://127.0.0.1:8001/v0/assist
curl.exe -s -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@tests/fixtures/assistance/diagnostic.json" http://127.0.0.1:8001/v0/assist
curl.exe -s -H "Authorization: Bearer $token" http://127.0.0.1:8001/v0/budget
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
it remotely. This prototype uses a local credential registry and must bind to
loopback, with access logs disabled (URLs/query strings can contain private text).
It is for trusted local developers with synthetic fixtures only, not untrusted
remote multi-user operation. No CORS policy enabling browser origins is added.

## Local authentication and quota configuration

`auth.json` holds user IDs, SHA-256 hashes of high-entropy bearer tokens, explicit
task allowlists and Unix-second expiry timestamps. No default credential or
authentication bypass exists in mock mode. Missing/invalid credentials fail
startup. Invalid/expired tokens get 401 with a Bearer challenge; an authenticated
user without task permission gets 403, before any adapter or budget admission.
Users cannot select their identity through request bodies or `X-User-ID` headers.
The checked-in schemas and `GET /v0/contracts` are public, nonsensitive metadata.

The generator creates two separate users, both permitted to run both synthetic
examples. Edit each user's `tasks` array to test restricted access. Config files
are loaded at startup; restart after changes to revoke/rotate tokens or change
permissions/limits. Reissue expired credentials with a new expiry/hash in the
same config while preserving the ledger. Keep user IDs stable so rotation cannot
reset their quotas. This local verifier is not Cognito/OIDC/JWT validation and
does not establish authorization for future stored sources or artifacts.

Add a `limits` object alongside `users` to override these development defaults:

| Key | Default | Meaning |
| --- | --- | --- |
| user_daily_requests / total_daily_requests | 100 / 500 | Accepted adapter attempts per UTC admission day |
| user_minute_requests / total_minute_requests | 10 / 60 | Accepted attempts in the trailing 60 seconds |
| user_daily_token_budget / total_daily_token_budget | 1,000,000 / 10,000,000 | Conservative reserved work units; input bytes plus 32,768 output units per attempt, not measured model token counts |
| user_daily_microusd / total_daily_microusd | 0 / 0 | Dollar caps in integer millionths of a USD; positive-cost reservations fail by default |
| user_concurrent / total_concurrent | 2 / 4 | Active adapter reservations across all processes sharing the ledger |

`budget.sqlite3` defaults to the auth file's directory; optionally set
`HSDS_ASSISTANCE_LEDGER` to an explicit writable path. Every worker must use the
same private, local SQLite file and limits. Network filesystems and separate
per-worker databases are unsupported. SQLite `BEGIN IMMEDIATE` atomically checks
both per-user and total limits and inserts the reservation before adapter work.
Failed/denied admissions consume no quota. Accepted attempts count even if the
adapter fails, times out or is canceled; no automatic retries occur. SQLite
lock/storage failures return 503 and never invoke the adapter. Transactions can
block the local event loop for up to the configured 250 ms lock timeout.

The runtime mock reserves and settles **zero dollars**. Positive-cost reservation,
settlement, refund and uncertainty behavior is tested directly with synthetic
integer amounts in the same ledger implementation. There is no token price or
live spend estimate yet; a future paid adapter must reserve its approved worst-case
price before calling and reconcile actual usage afterwards. Changing limits does
not enable a paid provider or approve spending.

Known settlement can refund only unused reserved cost. Unknown billing retains
the full reservation and stops all new admissions pending reconciliation; an
actual cost above its reservation records the overrun and also stops admission.
Duplicate completion cannot refund twice. A crashed process leaves its active
reservation, token budget and reserved cost intact across restart, including
concurrency slots across UTC rollover. There is no automatic stale-lease refund:
operator investigation/reconciliation is required before clearing such a record.
Do not delete/reset the database to bypass caps. The ledger stores only safe
attempt/user IDs, time, counters and accounting state, with no source payloads,
tokens or provider output; no retention cleanup is implemented for this local ledger.

`GET /v0/budget` requires authentication and returns only the current user's
aggregate usage, never another user's records or shared totals. Supplying another
user in query parameters cannot change the identity. Results, proposals and
uploaded source data are not persisted here, so no shared result cache/history
exists to leak across users. Quota ownership is server-derived.

For an immediate local admission kill switch, create an empty `DISABLED` file
beside the ledger; remove it to resume. The running server checks it before each
new request. This does not cancel already-running bounded mock work. Startup
`off` mode and `HSDS_ASSISTANCE_KILL_SWITCH=1` also deny admission; changing a
parent shell's environment requires restarting the server.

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
| Missing/invalid/expired bearer | 401 / unauthorized | Obtain a valid individual local credential |
| Task not permitted | 403 / forbidden | Ask the local config owner for the required task permission |
| Wrong media type | 415 / unsupported_media_type | Send application/json |
| Body exceeds 16 KiB | 413 / input_too_large | Minimize synthetic context |
| Malformed JSON or schema | 422 / invalid_request | Fix against provisional schema; no submitted values echoed |
| Per-user or total active limit | 429 / busy | Offer manual flow; retry only by caller choice |
| Per-user or total minute limit | 429 / rate_limited | Wait for the rolling window; no automatic retry |
| Request/token/dollar quota exhausted | 429 / budget_exhausted | Keep manual flow; await quota window or reviewed policy change |
| Accounting unavailable or uncertain | 503 / budget_unavailable | Stop optional work; operator reconciliation required |
| Adapter exceeds one second | 200 unavailable / provider_timeout | Ignore assistance; retain deterministic report |
| Bad output or adapter exception | 200 unavailable / invalid_or_unavailable_output | Same manual fallback |
| Valid mock result | 200 available | Show as a reviewable candidate only |

Input is byte-bounded while streaming, regardless of Content-Length. Output is
bounded to 32 KiB before JSON parsing; the in-process mock itself is bounded by
the schema sizes. Concurrency is counted in the shared local ledger, with zero
retries. Cancellation/timeout releases the slot and returns no late
result. The timeout governs adapter execution, not slow HTTP upload/transport;
this is not a public-service admission controller.

Application logs contain only generated attempt ID, categorical outcome,
elapsed milliseconds, mode and no-model usage. No request identifiers supplied
by users, body, field names, findings, raw provider exception or output is
logged. Usage reports tokens as null, cost as zero and `no_model_called`; zero
cost is justified only by this mock implementation. Request/response objects
exist in process memory for the request; there is no intentional disk retention
or application cache for payloads. Safe accounting metadata persists in SQLite.
No external regional processing occurs in this slice.

## Review gates and remaining work

- Luke plus mapping/validation teams: agree task names, identities, evidence
  tuples, schema versioning and examples under BLU-52/42. These fixtures do not
  establish HSDS validity or domain quality benchmarks.
- Before remote/paid use: integrate an approved identity provider and artifact
  ownership checks, approved regional provider/rate card, bounded actual model
  tokens/cost, ledger reconciliation/recovery, retention and reviewed runtime
  secrets. The local bearer registry and synthetic accounting tests do not
  establish those production guarantees. No AWS setup is needed for this work.
- BLU-56: integrate approved contracts with team clients and their demos. No
  credentials or provider secrets belong in those clients.
- AWS service recovery/release remains BLU-51/54. No deployment configuration is
  changed by this checkpoint, and no AWS access is needed for these local demos.
