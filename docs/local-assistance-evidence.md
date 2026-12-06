# Local mock assistance evidence

Observed 2026-12-06 on Windows, based on PR branch commit
`4b4b76f3b6ff85203e8528d79bbb5399560eb2d6` plus the smoke runner in this
commit. Python 3.13.14 and pinned uv 0.11.21 were used with the locked API and
development dependencies. The installed uv was 0.13.10, so the commands used
the pinned executable via `uvx --no-config --from uv==0.11.21 uv` in place of
`uv`.

| Scenario | Result and observed evidence |
| --- | --- |
| `python scripts/smoke_local_assistance.py` through locked uv | PASS: loopback `/v0/contracts` returned 200 and `0.1-provisional`; unauthenticated assist returned 401 `unauthorized`. |
| Mapping fixture | PASS: 200 available, `name` mapped to `name`, `ambiguous_label` abstained, review required, no model called. |
| Diagnostic fixture | PASS: 200 available, the evidence ID, record, field and rule were preserved with a manual review next step. |
| Quota | PASS: after two accepted attempts, the next returned 429 `budget_exhausted`; `/v0/budget` reported two attempts. |
| `python -m pytest tests/test_assistance.py tests/test_assistance_access.py -q` through locked uv | PASS: 53 tests; invalid output and timeout fallback, expired and restricted credentials, user isolation and admission limits exercised in process. One Starlette TestClient deprecation warning. |
| `ruff check scripts/smoke_local_assistance.py` through locked uv | PASS. |

The smoke inputs are `tests/fixtures/assistance/mapping.json` and
`tests/fixtures/assistance/diagnostic.json`. The runner creates ephemeral local
credentials and a ledger, then cleans both up. Its assertions compare response
contents, not merely HTTP status. The fault scenarios are test-injected adapter
behavior, not HTTP-selectable runtime modes. These schemas are provisional;
this run does not establish human approval, a correction or validator flow,
HSDS validity, production readiness, or any paid-provider behavior.
