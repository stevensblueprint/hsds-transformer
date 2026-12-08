# Offline assistance handoff

This checkpoint proposes the two payloads for [BLU-52](https://linear.app/stevensblueprint/issue/BLU-52) and supplies shared client examples for [BLU-56](https://linear.app/stevensblueprint/issue/BLU-56). Use these examples in the [semester MVP plan](semester-mvp-plan.md)'s optional mock track. [BLU-42](https://linear.app/stevensblueprint/issue/BLU-42) still owns cross-team contract agreement. The client is stacked on [Collin’s mock](https://github.com/stevensblueprint/hsds-transformer/pull/168) and consumes its schemas and two fixtures directly.

## Contract for workstream review

| Task | Send | Receive and review |
| --- | --- | --- |
| Mapping `mapping_suggestions` | Unique, allowlisted source and target field IDs. [Fixture](../tests/fixtures/assistance/mapping.json). | Proposed field pairs and abstained fields. The mock proposes `name → name` and abstains on `ambiguous_label`. Rejection leaves the draft unapplied. A revision needs a new request and explicit current-version approval. |
| Diagnostics `diagnostic_explanation` | Findings from the deterministic layer with evidence, record, field and rule IDs. [Fixture](../tests/fixtures/assistance/diagnostic.json). | The exact evidence tuple plus a fixed manual-review instruction. The example returns `e1 / service-1 / name / required`. The steward chooses a correction, and a separate deterministic rerun supplies validity. |

Use `GET /v0/contracts` to retrieve the machine-readable `0.1-provisional` schemas and `POST /v0/assist` for either fixture. Each request carries a UUID and source, mapping and contract versions. Retain the current request snapshot and invalidate approvals when any bound identity changes. Snapshot versions must change when their underlying inputs change. The example keeps rejections in memory for the demo session. Workstream owners implement domain review, durable approvals if applicable, and persistence.

Pass field definitions or bounded redacted snippets only after they have an agreed schema and data policy. The current payload uses identifiers alone. Keep whole uploads and provider keys out of the client, URLs and logs. BLU-57 owns the canonical finding, evidence availability, and source coordinates. Its [D1 agreement](https://linear.app/stevensblueprint/issue/BLU-57) is needed before wiring real diagnostics. When evidence is missing, keep the deterministic finding visible and continue manually. Keep any future correction options allowlisted and tied to a new approved input version.

`available` means a result is ready to review. `unavailable` carries an `error.code` and a manual next step. The app can return HTTP 200 with an unavailable result (for example, `provider_timeout`), 422 `invalid_request` for a missing finding, 429 `rate_limited` or `budget_exhausted`, and 503 when disabled. The client verifies the result envelope, task, identity and grounding. It prints only the stable code on error. See the [mock guide](local-assistance.md) for the complete code mapping, local quotas, token expiry and renewal, and the authenticated budget route.

## Run either example

From the repository root, install [locked development dependencies](../README.md#dependency-setup) before going offline. Follow the [mock guide](local-assistance.md) to generate disposable local auth and start `src.api.assistance:app` bound to `127.0.0.1` with `HSDS_ASSISTANCE_MODE=mock`. Use your individual local bearer token in `HSDS_ASSISTANCE_TOKEN` in the example terminal. Clear it after running. The example accepts a loopback port through `--port` and gives up after a transport failure instead of retrying automatically. Its HTTP timeout is three seconds, with the underlying mock adapter capped at one second.

```bash
uv run --locked --extra api python -m scripts.demo_assistance_client mapping
# Type reject, inspect draft-2, then type approve.
uv run --locked --extra api python -m scripts.demo_assistance_client diagnostic
uv run --locked --extra api python -m pytest tests/test_assistance_client.py tests/test_assistance.py tests/test_assistance_access.py -q
```

The existing unit-test workflow runs these pytest checks. The [UI integration handoff](https://github.com/stevensblueprint/hsds-transformer-ui/blob/da35fff09afa5e6346f6a7c40356c9c2b1069508/docs/integration-handoff.md) identifies the review seams in the mapping and source-correction screens. Feedback on mapping goes to [BLU-40](https://linear.app/stevensblueprint/issue/BLU-40), diagnostic/correction feedback to [BLU-41](https://linear.app/stevensblueprint/issue/BLU-41) and [BLU-57](https://linear.app/stevensblueprint/issue/BLU-57), contract changes to BLU-42, and endpoint/auth issues to Collin through [BLU-55](https://linear.app/stevensblueprint/issue/BLU-55). This checkpoint exercises a synthetic evidence tuple. Fresh deterministic validation after reviewed correction, browser wiring and hosted verification still need domain implementations and team review. For the hosted check, record the restricted endpoint/auth procedure, exact SHA/model ID, request IDs, timing and usage for both tasks after staging is authorized.

## Provider recommendation and decisions

Keep the deterministic mock for development and manual mapping/validation as the fallback. Evaluate TypeSafe’s managed Jev API first for ranking allowed mapping pairs and selecting applicable, prewritten explanations or correction options. TypeSafe identifies `jev-1.14.0` as a specific release and documents `POST https://api.typesafe.ai/v1/systemone`. Verify current pinned availability with account-scoped model discovery before any approved test. Jev returns a typed choice from options that the caller defines. Rendering evidence and explanatory text from reviewed templates remains application work. Compare a small generator only if the labeled cases show an unmet generation need. [TypeSafe API](https://api.typesafe.ai/redoc) · [Jev release](https://typesafe.ai/blog/jev-1-14)

One inexpensive control is Bedrock Gemma 4 E2B (`google.gemma-4-e2b`, active and listed in `us-east-1` on `bedrock-mantle`). Verify schema enforcement for the chosen API separately. Gemma 3 4B reaches EOL on March 30, 2027. As of December 8, public rates are $0.042 per million input tokens and free output for Jev, and $0.04 input / $0.08 output per million for Gemma 4 E2B in N. Virginia. Using the architecture PRD's illustrative 100 jobs/month, four calls/job, 4,000 input tokens/call and 500 generator output tokens/call yields $0.0672 for Jev or $0.08 for Gemma inference. These are arithmetic estimates at illustrative work counts, without retries beyond the assumed attempts or infrastructure charges. [TypeSafe pricing](https://typesafe.ai/pricing) · [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) · [Gemma 4 card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-google-gemma-4-e2b.html) · [Gemma 3 card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-google-gemma-3-4b-it.html)

Reuse the [BLU-36 evaluation and infrastructure plan](https://github.com/stevensblueprint/hsds-transformer/pull/169) for the fixed synthetic workload, fault cases and cost calculation. Label each mapping case with allowed targets and expected abstentions and each diagnostic case with allowed evidence references and correction options. Freeze case counts, versions and expected answers before comparing the mock, Jev and any generation control. Record mapping accuracy, unsupported claims, invalid schema, timeout recovery, end-to-end p50/p95, input/output usage and all attempt charges divided by successful tasks. Separately estimate gateway, ALB/Fargate, logs and idle self-hosting from approved topology, runtime hours and regional rates. Account access, quota, license and data terms review, measured results, actual infrastructure costs and default/fallback provider selection remain pending. Reevaluate if candidate coverage or grounding misses the approved threshold, pricing/lifecycle changes, or a provider loses regional or account availability.

Luke and both workstreams need to record agreement on the provisional payloads, minimum evidence/error contract, and review semantics. Luke must set quality thresholds and the spending ceiling before a paid test. Collin still owns confirming AWS feasibility and the staging access path. The recommendation leaves paid inference off.

## Reproduce the observed loopback run

Run the [loopback regression](../tests/test_assistance_loopback.py) from the repository root. It starts the existing mock in a subprocess on a temporary loopback port, creates one disposable test identity and ledger, and drives both CLI examples with the checked-in fixtures. It prints sanitized JSON only after the assertions pass. See the [captured transcript](assistance-loopback-evidence.json).

```bash
uv run --locked --extra api python -m pytest tests/test_assistance_loopback.py -q -s
```

| Checked | Expected and observed |
| --- | --- |
| Mapping fixture, `synthetic-1 / draft-1` | Two source fields produce one pair (`name → name`) and one abstention (`ambiguous_label`). After rejection, the old draft is stale. Draft 2 returns two pairs, zero abstentions and exactly one explicit demo approval. |
| Diagnostic fixture | One finding (`e1 / service-1 / name / required`) yields one explanation with the same tuple and a manual next step. Validation stays pending. |
| HTTP contract | Two direct requests confirm HTTP 200, exact request identity, review required, mock provider, and zero dollars with token counts unmeasured. |
| Admission controls | Missing bearer returns 401 `unauthorized`. Empty findings return 422 `invalid_request`. The five accepted requests comprise three CLI requests and two direct checks. The next eligible request returns 429 `budget_exhausted`. |
| Domain boundary | `POST /transform` on the assistance app returns 404. The response schema contains reviewable suggestions and evidence, and the test starts only the assistance app. |

Three fresh local runs on December 8, 2026 produced identical sanitized JSON using Python 3.13.5 and the uv 0.11.21 lock. The assistance code and fixtures used the initial published PR tree at [`4c01e36`](https://github.com/stevensblueprint/hsds-transformer/tree/4c01e36a82321e6e799fd4cd19c8567887c321c2). The test also runs in the regular pytest suite on CI. The actual mapping ZIP comparison and the five-defect validator rerun have separate acceptance in the [semester MVP plan](semester-mvp-plan.md). Hosted, paid-model and provider-performance evidence remain pending.
