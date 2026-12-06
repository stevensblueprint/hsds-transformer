# BLU-36 LLM and infrastructure architecture PRD

**Version 1.0 · December 1, 2026 · Ready for Luke’s review · Approval pending**

[Linear review copy](https://linear.app/stevensblueprint/document/blu-36-llm-and-infrastructure-architecture-prd-luke-review-v10-cfae171ecce5)

[Notion review copy ? anyone with the link can view](https://app.notion.com/p/BLU-36-LLM-and-infrastructure-architecture-PRD-42a70b0ddf628101ae0ad0243ec6fdf6)

## 1. Overview

Build a shared local-first backend foundation for upload-to-approved-mapping and validation-to-reviewed-correction workflows. Keep deterministic transformation and validation usable with AI disabled. Start with one backend assistance interface and a deterministic mock; evaluate Jev before enabling a paid provider. Extend the existing AWS deployment only when access, operating responsibility, budget and release evidence justify it.

**Author and infrastructure lead:** Collin Vo. **Reviewer:** Luke Brevoort. **Mapping:** Bradley Griffel, Collin and Umer ([BLU-40](https://linear.app/stevensblueprint/issue/BLU-40)). **Validation:** Ariel and Cristiano Pinto ([BLU-41](https://linear.app/stevensblueprint/issue/BLU-41)). **Shared contracts:** both teams through [BLU-42](https://linear.app/stevensblueprint/issue/BLU-42), with Luke approving the two AI task payloads through [BLU-52](https://linear.app/stevensblueprint/issue/BLU-52). Luke owns shared frontend integration.

This PRD follows the ten sections of the [Blueprint PRD template](https://app.notion.com/p/40df7879ec1d8143a83fc923c7229493). It establishes proposed requirements and acceptance gates; it does not approve implementation scope, paid inference or deployment. Development-agent planning is excluded. Temporary HSDS publication and ORUK integration remain later work.

### Decisions requested from Luke

Approve or amend: (1) the local architecture and staged delivery below; (2) the 120-run workload and metric definitions; (3) latency, usage and cost budgets; (4) synthetic-only model evaluation until data permission is recorded; and (5) the linked implementation sequence. Name a shared-contract drafting coordinator, domain reviewer and eventual operating owner. Provider selection, real-data processing and production release remain explicit follow-up decisions.

## 2. Problem and outcome

A resource-data steward needs to understand a mapping, approve its exact version, transform the data, inspect deterministic findings, review a correction and compare the rerun. Both teams need compatible identities, errors and evidence rather than separate backend assumptions. A maintainer needs reproducible operation and failures that explain the next action without exposing uploaded information.

Success means a failed model call cannot lose an approved mapping or hide a validator finding; a successful job can honestly report invalid data; and every accepted job can be reconciled to a final result or actionable infrastructure error.

### Current baseline

Repository evidence refreshed December 1 against [main b8cb9b3](https://github.com/stevensblueprint/hsds-transformer/tree/b8cb9b372907aac8675708af1636118561b30ebc):

- The [API](https://github.com/stevensblueprint/hsds-transformer/blob/b8cb9b372907aac8675708af1636118561b30ebc/src/api/app.py) provides health, ZIP transformation and multipart JSON transformation. Successful transforms return HTTP 201 with a ZIP. The multipart “stream” route is not a durable job/progress service.
- Bounded ZIP extraction, request-scoped logs/cleanup and safe output publication are existing work to reuse. The inspected pipeline builds, links and writes; it does not establish the offline HSDS validator requested in BLU-19. Upload validation is not output conformance.
- The [ECR workflow](https://github.com/stevensblueprint/hsds-transformer/blob/b8cb9b372907aac8675708af1636118561b30ebc/.github/workflows/deploy.yml) consumes its passing baseline’s tested image and publishes SHA/latest tags. Verified running ECS release and rollback are still separate evidence under BLU-54/12.
- [BLU-51](https://linear.app/stevensblueprint/issue/BLU-51) records an existing ALB/ECS/Fargate backend and a November 17 HTTP 503 observation. This PRD does not claim the endpoint still returns 503 or diagnose its cause. Account inventory and actual serving state belong to that ticket.
- [BLU-55](https://linear.app/stevensblueprint/issue/BLU-55) scopes optional local mock work with real providers disabled; BLU-52/56 cover its payload agreement and client examples. The [December 8 offline demos](../semester-mvp-plan.md) proceed independently of that work and AWS. The checkpoint is not the deadline for the full architecture or all acceptance gates.

### Success measures

| Measure | Acceptance definition |
| --- | --- |
| Infrastructure completion ≥99% | Expected results delivered within deadline / accepted ordinary jobs. Correct invalid-data reports count as completed. Infrastructure failures do not. |
| Lifecycle/failure checks 100% | Every pre-agreed case passes its state, output, cleanup and recovery assertions. Report separately from ordinary reliability. |
| Run observability 100% | Every accepted run has ID, state, timing and a useful safe error when applicable; no unexplained missing terminal records. |
| Model observability 100% | Every attempted call records task/model, elapsed time, outcome and usage/cost or an explicit unavailable reason. Unknown charges are not recorded as zero. |

The mapping and validation teams retain their quality gates: BLU-40’s 90% independent task completion, 95% field accuracy and complete approval/recovery checks; BLU-41’s correct fixture classification with zero false passes, 80% routine one-correction resolution, 95% actionable explanations and complete trust checks. Infrastructure completion cannot substitute for those outcomes.

## 3. Scope and boundaries

### Delivery stages

**Stage A — parallel local tracks:** prepare the two December 8 offline demos described in the [semester MVP plan](../semester-mvp-plan.md), including pinned schema/profile and recorded validator command as demo evidence. In parallel, optional BLU-52/55/56 work can agree two assistance payloads, exercise a mock with validated inputs/outputs and fallback, and prepare client fixtures. Neither assistance nor AWS is a demo prerequisite. No paid provider, public AI endpoint or deployment is required.

**Stage B — proposed complete local lifecycle:** add persisted run metadata, separate worker execution, source/mapping versions, approval checks, reports/artifact manifests, cancellation/idempotency, expiry/recovery, and the complete ordinary/failure benchmark. Integrate BLU-19/21/24/26 when their contracts are ready. This is additional proposed scope for review, not already part of BLU-55.

**Stage C — optional inference and AWS operation:** evaluate Jev and alternatives with an approved budget, enable authenticated and bounded inference, recover/release the existing AWS services, then add private durable job storage and queueing if needed. Re-run local acceptance on staging before rollout.

**Later:** temporary published HSDS API, ORUK validation, combined external/local reporting and publication expiry. Exclude permanent directory hosting, fine-tuning, arbitrary uploaded Python execution, autonomous edits/approvals and unrelated reverse-transformation expansion.

### Existing work to reuse

Use BLU-13 for the pinned HSDS contract; BLU-14/28 for permitted fixtures and reviewed expectations; BLU-19/21 for schema and relationship validation; BLU-24/57/59/60 for evidence and reports; BLU-26 for entry-point outcomes; BLU-23/31 for publication and identities; BLU-10/30 for isolation. Reuse the current mapping review/export and scoring work in BLU-65/66 and validation corrections/comparison in BLU-61/62/64. Do not recreate canceled BLU-32–39 proposals or duplicate existing work packages.

## 4. User flow and states

### System diagram

![Shared local-first system and AWS migration boundary](BLU-36-system-diagram.png)

The API coordinates approval/version checks and run state; a worker executes deterministic transformation and validation. Optional assistance receives minimized context through a server-side adapter. It has no permission to approve changes or establish validity. SQLite and filesystem storage are local defaults; the corresponding AWS option uses private object storage, a durable queue and a shared conditional-update job store.

```mermaid
flowchart TD
  User[User or team client] --> API[FastAPI: authorization, schema and version checks]
  API --> Review[Mapping or correction review]
  Review -->|Reject or revise| Review
  Review -->|Approve exact version| Run[Run record and queue]
  Run --> Worker[Worker: lease, deadline and cancellation]
  Worker --> Transform[Deterministic transform]
  Transform --> Validate[Local schema and relationship checks]
  Validate --> Report[Evidence report and artifact manifest]
  Report -->|Correction needed| Review
  Report -->|Authorized download| User
  API -. Optional minimized evidence .-> Adapter[Shared assistance adapter: mock / Jev / hybrid]
  Adapter -. Proposal or explicit fallback .-> Review
  Run --> Meta[(Local SQLite / AWS job store)]
  Worker --> Files[(Per-run filesystem / private S3)]
  Report --> Expire[Access expiry and verified cleanup]
  Worker --> Failure[Safe error and bounded recovery]
  Report -. Later separate scope .-> ORUK[Temporary HSDS API and ORUK adapter]
```

Solid arrows indicate required control/data paths; dotted arrows indicate optional assistance or later integration. Authentication/authorization on AWS is required before private remote use, not inferred from a frontend login or CDK user-pool argument.

### State model and recovery

| Dimension | Values / rules |
| --- | --- |
| Mapping/correction review | draft, proposed, rejected, approved, superseded. Approved revisions are immutable; changes require another review. |
| Job | queued → running; queued → canceled / timed_out without starting a worker. running → succeeded / failed / canceled / timed_out. cancel_requested is intermediate for running cancellation. Atomic terminal updates prevent stale workers promoting results. |
| Validity | not_checked, valid, invalid, unknown. Failed schema/configuration loading gives unknown and a system error. |
| Assistance | disabled, pending, available, abstained, unavailable, failed. Independent of deterministic validity. |
| Artifact | staging, ready, expired, deleted, cleanup_failed. Only authorized, ready and unexpired artifacts are served. |

Human review never occupies a running worker. Reruns create new IDs linked to prior run, approved change and exact input versions. A job can succeed with invalid data and an actionable report. Invalid uploads rejected at admission are tracked as intake outcomes rather than accepted jobs.

Cancellation stops queued stages and prevents publication; the worker acknowledges or is terminated at deadline. An already-sent provider request may still be billed. Ignore late/stale responses. On worker restart, expire its lease, reconcile incomplete attempts and retry only within the run’s deadline/attempt policy. Stage output and promote its manifest only after complete verification. Recovery must never mix prior artifacts with a new run.

The UI must expose loading/stage progress, empty/invalid/unavailable states, source evidence, rejected/stale versions and a manual next step. Announce status changes accessibly and keep approval actions keyboard-operable. Shared UI design stays under Luke/BLU-35; both teams integrate their own flows.

## 5. Requirements and acceptance checks

| ID | Requirement and check |
| --- | --- |
| R01 | No-model operation: remove keys/block model traffic; complete manual mapping approval, transform, report, reviewed correction, rerun and download. A labeled provisional rule can support smoke tests; the December 8 demos require pinned schema/profile and a recorded validator command, and conformance claims require verification against that setup. |
| R02 | Approval boundary: rejected/stale proposals produce no transform or edit. Exact current approval permits work. |
| R03 | Version identity: each run records source digest/version, mapping revision, contract hash/version and parent run when present. Equivalent deterministic inputs produce equivalent output, excluding documented metadata. |
| R04 | Validity authority: seeded type/relationship errors appear with AI off; no model response can override findings or set pass. |
| R05 | Grounding: unknown/cross-run evidence IDs, unsupported targets and stale versions are rejected; insufficient evidence leads to clarification/abstention. |
| R06 | Typed assistance: mapping and diagnostic tasks have distinct schemas; swapped task payloads and wrong versions are rejected. |
| R07 | Model failure: malformed JSON/schema, refusal, missing evidence, timeout, throttle and credential failure leave reports and manual flow usable within bounds. |
| R08 | Idempotency: replay submit/delivery for same scoped key and fingerprint produces one logical job/result; changed payload with same key returns conflict. |
| R09 | Lifecycle: cancel, worker death, deadline and late delivery cannot publish canceled/stale attempts; restart reconciliation leaves an explicit result. |
| R10 | Error separation: distinguish intake/data, validation/configuration, storage/compute and external-provider errors; failed checks never masquerade as empty success. |
| R11 | Isolation/publication: concurrent runs cannot read each other’s artifacts; injected late-write/promotion failure exposes no partially ready result. |
| R12 | Expiry: deny access immediately at application expiry, then delete owned copies and record cleanup completion/retry. |
| R13 | Privacy: synthetic sensitive-value sentinels do not enter logs or outgoing model context; logs contain safe IDs/metadata only. |
| R14 | Resource limits: enforce compressed/expanded upload, file count, rows/objects, nesting, worker time/memory and model token/call budgets without silent truncation. |
| R15 | Evaluation: same labeled evidence/cases compare baseline, Jev, generation and hybrid; record accuracy, abstention, grounding, invalid output, recovery, latency and cost. |
| R16 | Operation: documented fresh setup, model-off defaults, clear invalid configuration and reproducible recovery. Hosted release identifies actual digest/config and rollback. |
| R17 | Reliability: ≥99% of accepted ordinary runs complete within deadline without terminal infrastructure failure; section 8 defines denominator. |
| R18 | Failure suite: 100% of agreed lifecycle/fault cases pass; freeze case list before acceptance execution. |
| R19 | Observability: 100% run/model attempts reconcile to the event schema and timing/usage outcomes defined below. |

These are acceptance requirements for the implemented stages, not claims that testing has already passed.

## 6. Contracts and data handling

### Shared contracts

BLU-42 is the shared schema/fixture coordination point; its single drafting coordinator remains an open decision for Luke and both teams, not an assigned person. Luke and both teams must agree the two BLU-52 task payloads and examples, including versions, errors and approval semantics, before clients treat either assistance interface as stable. BLU-57 provides a separate diagnostic example agreed by both teams for the offline validation demo. Collin specifies transport/lifecycle constraints; domain owners retain mapping and validator semantics. Existing validation PRD run-directory JSON storage may serve Stage A; SQLite for Stage B run state remains a separate proposal for review, with JSON reports as artifacts. Do not operate two conflicting authoritative approval stores.

| Contract | Required fields and ownership |
| --- | --- |
| Source | Immutable ID/version and digest, format/file IDs, schema fingerprint and permission policy. Mapping team owns; downstream consumers review. |
| Approved mapping | Contract version, mapping revision/digest, source compatibility, HSDS contract reference, directives, approval actor/time and superseded/rejected history. Mapping team owns. |
| Run | ID, parent, source/mapping/contract references, stage/state revision, accepted/started/finished times, attempts, deadline and manifest/report references. Collin coordinates. |
| Diagnostic | ID/run, code/severity/stage, record and source file/row/column, target path, failed rule, observed evidence and missing-location reason. Ariel/Cristiano through BLU-24/57. |
| Proposal/approval | Task, exact source/mapping/run versions, diagnostic/candidate/evidence IDs, allowed edit operation and review event. Both domain teams. |
| Artifact manifest | Run, kind, digest, bytes/counts, private key, readiness/expiry, validity/report references. Infrastructure owns transport/storage. |

Use zero-based parsed-record indices plus a documented display-row convention; multiline CSV records make physical line numbers ambiguous. Missing coordinates are null with a reason, never guessed. Keep provenance outside emitted HSDS objects. Count source records separately from one-to-many emitted/embedded objects and files.

Run identity binds exact source content. Reusable mappings can bind an approved schema fingerprint and semantic assumptions, but matching headers alone do not prove compatibility. Record a reuse check; changed schema/assumptions require renewed review.

### Application interface

Preserve existing HTTP 201 ZIP routes. Draft [PR #168](https://github.com/stevensblueprint/hsds-transformer/pull/168) implements a provisional local mock `POST /v0/assist`; it is unmerged and its schemas are pending BLU-42/52 agreement. The `POST /v1/assistance` below is a proposed future interface, not the draft route or an agreed migration. Endpoint names and payloads remain subject to that agreement; client examples may experiment with the draft but must not treat either interface as stable yet. Other versioned operations below are proposals, not existing capabilities:

| Operation | Behavior |
| --- | --- |
| Submit run | POST /v1/runs → 202 with ID/status URL and input versions, after durable acceptance. Look up by actor and idempotency key only; atomically reserve that pair with the payload fingerprint. Matching fingerprint replays the same job; a different fingerprint returns 409 without a second job (R08). |
| Read/cancel | GET run → separate job/validity/assistance state. Cancel is idempotent and returns actual state if already terminal. |
| Approve | Persist exact reviewed revision and actor; stale source/mapping/approval → 409. No generic “approve latest.” |
| Request assistance | POST /v1/assistance with task-specific schema; validated proposal or explicit disabled/abstained/unavailable result. No automatic application. |
| Download | Authorized ready/unexpired report/artifact only; expired owner-visible artifact may return 410. Invalid-data downloads clearly labeled. |

Errors carry schema version, request ID, run ID when known, stable code, safe message, retryable flag and next action. Admission: 413 for limits, 422 for unsupported/malformed input, 409 for stale/conflicting revision, 401/403 for access failure. Runtime accepted-job failures are recorded on the run; server/schema/IO errors never become “invalid source” by default. Access checks prevent cross-user enumeration.

Success example (illustrative application format):

```json
{"contract_version":"run.v1","run_id":"run-002","parent_run_id":"run-001","source_version":"source-002","mapping_version":"mapping-001","hsds_contract":"provisional-demo-v1","status":"succeeded","validity":"invalid","report_id":"report-002","artifact_status":"ready"}
```

Stale approval example:

```json
{"contract_version":"error.v1","request_id":"req-003","code":"STALE_MAPPING_VERSION","message":"Review the current mapping revision before starting a run.","retryable":false,"details":{"expected_revision":"mapping-002","submitted_revision":"mapping-001"}}
```

### Two model tasks and worked example

Mapping task receives field definitions, approved schema candidates and bounded permitted examples. It returns candidate IDs and evidence/clarification references. Diagnostic task receives authoritative findings and actual source/rule evidence; it returns supported explanations or allowed correction proposals. Validate all references server-side. Jev wire requests are translated by the adapter; UI/domain code uses application schemas.

```json
{"contract_version":"assistance.v1","task":"mapping_proposal","request_id":"a-01","source_version":"source-001","outcome":"proposal","proposals":[{"candidate_id":"organization-name","source_field_id":"agency-name","evidence_ids":["dictionary-01"],"review_state":"proposed"}],"clarification_items":[]}
```

```json
{"contract_version":"assistance.v1","task":"diagnostic_assistance","request_id":"a-02","run_id":"run-001","source_version":"source-001","mapping_version":"mapping-001","diagnostic_ids":["required-name-01"],"outcome":"needs_clarification","evidence_ids":["blank-cell-01","required-rule-01"],"explanation_template_id":"required-value-missing","proposed_edits":[],"clarification_items":[{"field_id":"agency-name","template_id":"ask-source-owner"}]}
```

Walkthrough: a synthetic AgencyName/ProgramName dictionary supports a mapping choice. Without that dictionary, an ambiguous Name field prompts clarification. The user may reject/revise before approval. Transformation under a clearly provisional required-name rule then finds a blank name. Diagnostic assistance identifies the absence but proposes no invented name. The user supplies a verified value or reviews a supported mapping correction; a new source/mapping revision and linked deterministic rerun establish the new result. Malformed JSON or schema becomes invalid_response; timeout becomes unavailable; missing evidence becomes abstention/clarification. None silently approves, edits or validates data.

### Lifecycle limits and telemetry

Proposed defaults: one local worker, up to four active client submissions, 60 s queue deadline, 120 s execution deadline, one recovery attempt within deadline, 10 s total assistance request budget across hybrid stages/retries, at most two concurrent external calls/worker, four external attempts per assisted run including retries, 8,000 input tokens/call, 1,000 generated-output tokens/call, and eight candidate decisions per mapping request initially. Provider limits may require lower caps. Large inputs require declared batching/coverage or manual review; never silently drop fields.

Retry one transient provider failure only if attempt, token, time and cost budgets all permit; respect bounded Retry-After with jitter. Do not retry authentication or invalid-request errors. Disable SDK retry multiplication. Cache no source-bearing model results in Stage A. Deduplicate application effects; a network timeout after processing cannot guarantee exactly-once provider billing.

Run events contain safe ID, build/environment, stage/state, attempt, timestamps, queue/execution duration and error code/next step. Persist acceptance before returning 202; reconcile accepted IDs with terminal results independently of worker logs. Track model attempts by linked assistance/run ID, task, provider/model/prompt version, latency, outcome, input/output units and estimated USD/rate-card version. Mark usage as reported, estimated or unavailable. Reconcile uncertain billing later. Successful runs have no invented error; errors are useful when applicable.

### Privacy and retention

Stage A accepts synthetic demo data locally. Repository fixtures are local regression candidates; Bradley’s BLU-28 shortlist and BLU-14 steward review govern their supported use/expected results. No repository/partner data goes to a provider without recorded permission. Minimum model context is the field/rule definition and required authorized excerpts, not an entire upload. Sensitive notes, personal contacts, secrets and irrelevant columns are excluded; review actual fields rather than rely only on name matching.

Credentials stay server-side. Treat uploaded text as data; it grants no tool, arbitrary URL, code execution, approval or policy permissions. Validate operation/target allowlists regardless of confidence. Operational logs exclude source values, file names, prompts/responses, signed URLs and secrets; source-level evidence remains in authorized reports. Apply authentication and actor-level authorization before remote private access or any paid call. Cognito reuse is a candidate, not proof of current backend protection.

Proposed synthetic-demo retention: source/results/reports expire after 24 h; safe metadata/logs after seven days; reusable mapping definitions up to 30 days without embedded source samples. User deletion makes access unavailable immediately and queues verified deletion of application-owned copies. Backups, approved mapping reuse and partner-data retention require Luke/data-owner agreement before partner intake. Cleanup retries after one and five minutes, then records failure for operator action; next startup reconciles overdue local cleanup. If the host is off, physical deletion waits for startup, while expiry is enforced on every access. Provider retention is contractual: TypeSafe describes enterprise ZDR separately, so ordinary access must not be assumed zero-retention. [TypeSafe legal documentation](https://docs.typesafe.ai/legal).

## 7. Architecture, options, and cost

### Local-first recommendation

Stage A reuses existing local entry points; its optional assistance track uses a thin mock-backed Python/FastAPI seam. Neither offline demo requires that seam or a new infrastructure service. Stage B proposes SQLite for run/approval coordination, per-run filesystem storage and a separate worker process so transformation can be terminated/recovered without holding an HTTP request open. The pure local validator remains callable without HTTP/AWS/models.

Use narrow run repository, artifact store and assistance provider interfaces. This allows local storage to become a shared AWS store without changing domain contracts. SQLite is single-host, not a multi-instance database. Use conditional state revisions, expiring worker leases and attempt fencing; late attempts cannot promote artifacts. Keep reports as immutable JSON artifacts rather than introducing a competing diagnostic service.

### AWS option and migration trigger

| Option | Benefit | Tradeoff / decision |
| --- | --- | --- |
| Local API/mock then worker/store | Lowest setup burden; offline reproducibility | No remote availability; single-host recovery. Recommended baseline. |
| Small VM with containers | Straightforward single-host pilot | Patching, backup and host recovery become team duties. Alternative only if existing ECS reuse is unsuitable. |
| Existing ALB/ECS/Fargate + private S3/job store/SQS | Reuses known project direction; durable shared work and independent workers | IAM/networking/storage/queue operations and idle costs; recommended hosted path after inventory. |
| Lambda-based processing | Potentially attractive for intermittent bounded jobs | Packaging, request/timeout/runtime limits and cold behavior must fit measured jobs; avoid rewrite without a concrete advantage. |

For ECS, propose API → durable job/outbox → SQS → worker → private S3/report manifest, with a conditional-update DynamoDB job store (or a justified shared database). Outbox/reconciliation closes the database-to-queue gap. Queue messages are replayable; only the current lease/attempt may publish. Keep approvals as durable records, not long-running compute waits.

Use BLU-51 to inspect actual account/service/capacity/target health and propose recovery. Reuse BLU-54 for tested-image digest-to-ECS rollout, BLU-53 for UI delivery and BLU-12 for verified release/rollback. A published image does not identify serving tasks. The recorded 503 is an investigation input; do not assume Spot or minimum capacity caused it. Assess On-Demand serving capacity and cost before any change. Existing no-production-deployment restrictions remain in force until explicitly lifted.

Move a stage to AWS only when remote authenticated users need it or measured local capacity/recovery fails an agreed need; name the operator, approve data/retention/access and an itemized regional estimate, reproduce local checks in staging, verify serving digest and rehearse rollback. Full queued jobs/private storage are follow-on scope; a working shared inference endpoint does not complete the hosted validation pipeline.

S3 lifecycle and DynamoDB TTL are asynchronous cleanup aids, not exact access-expiry timers. Enforce application expiry and include old object versions/backups in deletion policy. [S3 expiry](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html), [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html).

### Jev and alternatives

Jev is Luke’s preferred evaluation candidate in BLU-52. Use official TypeSafe identity/API and pin the selected version. The user-supplied jevai.net site identifies itself as unofficial; do not use its proxy/API sketch as the integration contract. TypeSafe currently lists Jev 1.14 at $0.042/M input tokens, free output, and default 64k/request and 32k/question contexts. Our application budgets are deliberately lower. [Official models](https://docs.typesafe.ai/models), [API](https://docs.typesafe.ai/api/system-one).

Jev selects bounded choices/scores/probabilities; it does not generate open-ended explanations. Candidate recall and contextual evidence therefore matter as much as ranking. Include unknown/needs-review choices and reconcile independent field decisions against mapping constraints. Confidence is not project-specific correctness or permission to apply a change. [Official introduction](https://docs.typesafe.ai/introduction), [confidence](https://docs.typesafe.ai/confidence).

| Variant | Appropriate role | Main cost/limitation |
| --- | --- | --- |
| No-model rules/templates | Complete baseline and predictable diagnostic wording | Domain ambiguity needs human input; fewer tailored explanations. |
| Jev + templates | Choose known mappings, uncertainty/clarification templates | Requires candidate/rule design; cannot write new explanations. |
| One generative model | Structured proposals and short evidence-grounded wording | Fluent unsupported claims, refusals/incomplete responses; evidence review still required. |
| Jev + generation | Bounded decisions plus targeted explanation | Extra failure paths, privacy arrangements and evaluation; demonstrate benefit over a single-model control. |
| Self-hosted open weights | More deployment/data-path control | Hardware, serving, patching, license and quality burden; no always-on GPU initially. |

Evaluate Jev first, a low-cost generation control second, then hybrid. A Claude Haiku 5.5 control is one priced example, not a provider decision; BLU-52 may select another managed candidate after verifying access, region, lifecycle and structured-output support. Direct TypeSafe and Bedrock are distinct data/billing paths; this PRD does not assert Jev is available through Bedrock. If a fallback is needed, obtain Luke’s decision rather than silently substitute a model. All credentials remain behind the adapter; paid mode defaults off.

### Proposed budgets and cost assumptions

| Budget | Proposal for review |
| --- | --- |
| Local job p95 | ≤15 s / 45 s / 90 s for 100 / 1,000 / 10,000-record bands, from accepted to result including queue. Excludes upload transfer and human review. |
| Job deadline | ≤60 s queue + ≤120 s execution; record both. A spontaneous deadline miss counts against ordinary completion. |
| Assistance | p95 ≤5 s to proposal/fallback; 10 s overall request deadline. Report useful-response and fallback latency separately. |
| Inference | p95 target ≤$0.01 per assisted run; preflight estimated ceiling $0.05 including planned retries/escalation. Four attempts/run maximum. Real calls require BLU-52 budget approval. |
| Evaluation | Propose $5 total for initial synthetic live comparison, hard estimated reservation/cutoff. Not authorized spend; offline tests proceed without it. |
| AWS | Propose $50/month review threshold at 100 jobs/month; estimate actual existing idle and incremental costs in chosen region. Not an approved budget or promise this topology fits it. |

Estimate-based limits reserve input, capped output and retry cost before each call; concurrency reservations prevent overspend races. Stop optional work on exhausted budget or unknown required pricing; retain manual flow. Provider invoices can differ from estimates and must be reconciled. Billing alerts alone are not a cutoff.

Arithmetic scenario: 100 jobs/month × four calls × 4,000 input tokens = 1.6M input tokens. If generating 500 output tokens/call, output is 0.2M. This monthly usage assumption is independent of acceptance-run count. Jev-only is $0.0672 in listed model charges; a Haiku 5.5 control at $0.10/M input and $0.50/M output is $0.26. A two-Jev/two-generation split is $0.1636. A full retry doubles token charges only if the attempt/run cap permits it; these are not task-equivalent accuracy results. Rates refreshed December 1: [TypeSafe](https://docs.typesafe.ai/models), [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing). No free tier, credit, caching discount or regional uplift assumed.

AWS estimates must separately include API/worker runtime, ALB, public IP/network/NAT/endpoints, storage/requests, queue/database, secrets, logs, backup and egress at idle, 100 and 1,000 jobs/month. Cheap tokens do not make hosting cheap. Use current [Fargate pricing](https://aws.amazon.com/fargate/pricing/) for the selected region when BLU-51/52 records the account/topology; this PRD sets a proposed ceiling rather than an unverified AWS quote.

## 8. Test and demo plan

### Fixtures and baseline

Use a deterministic synthetic organization/service CSV and JSON pair with reviewed IDs, counts, relationships, filters, required fields and expected errors. Include ambiguity, blank evidence, wrong type, dangling relation, one-to-many mappings and a hostile instruction cell. A provisional rule may support a smoke test but cannot establish HSDS compliance or replace the December 8 demos' pinned schema/profile and recorded validator command.

Repository candidates are [json_test](https://github.com/stevensblueprint/hsds-transformer/tree/b8cb9b372907aac8675708af1636118561b30ebc/data/json_test), sanity_check, sal_example.zip and iCarol for local smoke/regression after expectation/permission review. The [corpus inventory](https://github.com/stevensblueprint/hsds-transformer/blob/b8cb9b372907aac8675708af1636118561b30ebc/docs/corpus/decisions.md) records observed behavior, not goldens. BLU-28 now owns the reviewed must-stay-good, repair and must-not-auto-fix shortlist; Umer’s BLU-66 independently scores expected content. simple_mapping is a repair candidate only after manual proof; HSD_example’s empty output is not success. wrongiCarol.zip is an expected intake rejection. Do not use duplicates as independent semantic coverage. clean_orgs.csv is planned in BLU-65, not asserted present on this baseline.

### Ordinary accepted-job benchmark

Freeze 120 synthetic jobs: three record bands (100/1,000/10,000), each with 40 jobs split evenly between sequential submission and bursts of four. Within each band use 20 CSV and 20 JSON jobs, 20 expected-valid and 20 seeded-invalid, and 20 fresh/20 linked reruns, balanced across load groups. Freeze exact distribution in a manifest before execution; rotate both ZIP formats and multipart JSON where supported. Deterministic seeds, unique IDs and adjusted relationships preserve expected counts during generation. Keep generated fixtures within upload/expansion limits and report expanded bytes/objects as well as rows.

Reference local host: propose 4 logical CPU cores, 8 GiB RAM, local SSD, one worker with a 2 GiB memory ceiling and a 512 MiB per-job workspace ceiling. Record actual available host, OS/Python/dependencies/build/config/limits; different hosts produce separately labeled results. These are test assumptions, not a supported production-capacity claim. Run warmup separately and declare cold starts; do not discard measured failures.

**Denominator:** all ordinary accepted IDs; each logical job counts once despite retries. Completion requires expected artifacts or a correct invalid-data report within deadline. Terminal storage/compute/config errors, stranded jobs, missing results and infrastructure timeouts fail. A false validity result also blocks correctness acceptance. Record valid submissions rejected by admission separately; any unplanned rejection fails the claimed workload envelope rather than improving the denominator. Do not replace failed runs.

**Gate:** 119/120 completed meets ≥99%; 118/120 fails. Report raw counts and per-band/load outcomes plus p50/p95 queue/execution/end-to-end times. One hundred runs would allow one failure, but the chosen fixed matrix is 120. Small samples establish an observed benchmark gate, not a production availability SLA or proof of a true 99% underlying rate. Missing any agreed lifecycle/trust check blocks acceptance even if ordinary reliability passes.

### Separate lifecycle and fault tests

| Cases | Required assertion |
| --- | --- |
| Duplicate submit/delivery; mismatched idempotency payload | One logical effect or explicit conflict; no duplicate promotion. |
| Stale/rejected approval, missing evidence, cross-run evidence | No transform/edit; clear version/evidence error. |
| Cancel queued/running; terminate/restart worker; late attempt | Explicit state, bounded recovery, no stale publication. |
| Queue/execution deadline; storage/readback/promotion error | Correct failure class, intact prior artifacts, no partial ready output. |
| Malformed JSON/schema, refusal, timeout, throttle, bad credentials | Bounded attempt/time/cost; safe fallback; no validity/approval mutation. |
| User isolation, expired artifact, cleanup retry/startup reconciliation | Access denied; deletion state observable; no source leakage. |
| Sensitive sentinels, hostile uploaded instructions, exhausted budget | No forbidden context/logging/action; cutoff and manual path work. |

Freeze individual test IDs, inputs, expected states, cleanup and recovery with both teams. Correctly handled injected failure is a test pass and stays outside the ordinary denominator. Require 100% of agreed assertions and 100% run/model event reconciliation. Cover a process dying before terminal telemetry by having an independent reconciliation check, not relying on the process to report its own disappearance.

### Assistance evaluation and demo

Begin with 40 labeled cases (20 mapping, 20 diagnostic), split within each task into ten development and ten held-out. This is a small candidate-selection study; broaden with domain-reviewed pilot cases before live rollout. Score candidate recall, mapping correctness, missing required mappings, evidence support, unsupported values/claims, abstention and coverage, invalid-output/refusal rate, recovery, latency and actual units/cost per completed task. Match evidence and workload across variants, count retries, and do not use one model as its own ground truth. No automatic approval, suppressed findings or invented evidence is acceptable.

The December 8 offline demos verify approved mapping to real JSON/ZIP output and a separate five-defect diagnostic/approved-correction rerun, as specified in the semester plan. Capture the pinned schema/profile and validator command with both evidence sets. Optional mock-seam exercises cover malformed responses and timeouts in parallel. Stage B’s 120-run benchmark and live model study remain later acceptance evidence.

### Later ORUK contract

Future request: run/artifact/contract identity, approved temporary publication policy, expiry and correlation ID. Future result: validator identity/version, external status, report reference, normalized findings, observation time and transport error. Confirm the actual ORUK API, accepted HSDS API shape, auth/network/polling and data permission before implementation; a ZIP/S3 object is not assumed to be a suitable published API. Preserve local results independently, and stop serving publication at expiry regardless of delayed physical cleanup.

## 9. Implementation plan

Existing tickets are the sequence anchors below. References are review links, not a claim those tickets are completed or newly approved. Avoid duplicate issue creation. New work packages are proposed within this document pending Luke’s scope decision.

| Step and issue | Owner / deliverable | Acceptance and dependency |
| --- | --- | --- |
| 1. [BLU-52](https://linear.app/stevensblueprint/issue/BLU-52), [BLU-42](https://linear.app/stevensblueprint/issue/BLU-42), [BLU-57](https://linear.app/stevensblueprint/issue/BLU-57) — contract work | Luke + both teams: two task payloads and exact approval/version/error examples; BLU-42 coordinator still to be named. Separately, both teams agree a source-aware diagnostic for Demo B. | BLU-52/42 agreement precedes stable assistance clients; BLU-57 diagnostic agreement is a Demo B prerequisite. Missing coordinates are represented honestly. |
| 2. [BLU-55](https://linear.app/stevensblueprint/issue/BLU-55), [BLU-56](https://linear.app/stevensblueprint/issue/BLU-56) — optional local assistance seam | Collin: mock API validation/fallback. Luke: typed examples/two fixtures and team integration. | R05–07/R13/R19; providers disabled. Draft mock and examples can proceed provisionally; stable clients depend on BLU-52/42 agreement. Not a demo prerequisite. |
| 3. [BLU-28](https://linear.app/stevensblueprint/issue/BLU-28), [BLU-65](https://linear.app/stevensblueprint/issue/BLU-65), [BLU-66](https://linear.app/stevensblueprint/issue/BLU-66) — mapping demo/baseline | Bradley: reviewed shortlist and approval/export flow. Umer: independent known-good/repair scorer. | R01–03; real nonempty ZIP content; rejection/stale checks. Existing checkpoint targets shortlist Dec 4 and demo Dec 8, not full PRD delivery. |
| 4. [BLU-58](https://linear.app/stevensblueprint/issue/BLU-58), [BLU-59](https://linear.app/stevensblueprint/issue/BLU-59), [BLU-62](https://linear.app/stevensblueprint/issue/BLU-62), [BLU-64](https://linear.app/stevensblueprint/issue/BLU-64) — validation demo | Ariel: fixture/rerun comparison. Cristiano: diagnostics/integration check. Reuse BLU-19/24/26 and BLU-60/61 work. | Model-free reports, reviewed corrections and fresh check; BLU-57 diagnostic agreement is an immediate dependency. |
| 5. Proposed local lifecycle package, reviewed through [BLU-36](https://linear.app/stevensblueprint/issue/BLU-36) | Collin with both teams: SQLite/store interfaces, worker lease/deadlines, idempotency, versions/approval integration, publication/expiry and telemetry. | R03/R08–14/R19. Reuse BLU-23/10. Separate follow-on scope; do not expand December 8 BLU-55 implicitly. |
| 6. Proposed benchmark package, reviewed through [BLU-36](https://linear.app/stevensblueprint/issue/BLU-36) | Collin with fixture reviewers/Umer: fixed 120-run harness, separate faults and latency/usage report. | R16–19 after step 5; publish manifest/build/config/results. Extend scorer where appropriate rather than replace BLU-66. |
| 7. [BLU-52](https://linear.app/stevensblueprint/issue/BLU-52), [BLU-55](https://linear.app/stevensblueprint/issue/BLU-55), [BLU-63](https://linear.app/stevensblueprint/issue/BLU-63) — optional provider follow-up | Luke selects evaluated provider/budget; Collin supplies authorized bounded transport; domain teams supply task rules and grounding. | R05–07/R13/R15/R19; synthetic-only live tests after spend approval; default off and kill switch verified. |
| 8. [BLU-51](https://linear.app/stevensblueprint/issue/BLU-51) — AWS diagnosis, parallel to local work | Collin: read-only inventory, observed cause evidence and smallest recovery/cost/rollback proposal. | Current checkpoint authorizes diagnosis/proposal, not resource spend or deployment; missing role identified if blocked. |
| 9. [BLU-54](https://linear.app/stevensblueprint/issue/BLU-54), [BLU-53](https://linear.app/stevensblueprint/issue/BLU-53), [BLU-12](https://linear.app/stevensblueprint/issue/BLU-12) — reviewed hosted release | Collin backend release; Luke UI/known-good checkpoint and operating decision. | Actual digest/config, staging smoke, rollback and privacy/cost checks; respect existing deployment restriction. |
| 10. Proposed durable AWS jobs and later ORUK | Infrastructure + domain teams; owners named at scope review. | Add queue/private storage after migration gate. ORUK separately approved after actual external contract confirmation. |

Steps 3 and 4 are parallel offline demo tracks. Both require pinned schema and profile and a recorded validator command as evidence for December 8; Demo B also needs the BLU-57 diagnostic agreement in step 1. The optional BLU-52/55/56 assistance track and read-only AWS diagnosis proceed in parallel and do not gate either demo. Steps 5/6 propose the full local lifecycle and reliability evidence; step 7 enables optional inference only after evaluation/access/budget decisions. Steps 9/10 are independently gated hosted expansion. Collin also owns mapping tasks; Luke must prioritize capacity and identify a reviewer/backup rather than make both teams wait on one person.

### Dependencies and blockers

| Needed from | Specific dependency | What it blocks / what continues |
| --- | --- | --- |
| Luke + domain reviewer | BLU-13 exact HSDS bundle/profile, entities/types/IDs and expectations; recorded validator command | Required evidence for both December 8 demos and for claims against that setup; provisional smoke tests and transport work can continue. |
| Bradley + Umer + steward | BLU-28/14 approved shortlist, expected contents and model-use permission | Real-data evaluation/goldens; synthetic fixtures and mock continue. |
| Ariel + Cristiano + mapping team | BLU-57 diagnostic example and coordinates; report/approval compatibility | Real evidence integration; stub consumers can proceed. |
| Luke + both teams | Name the open BLU-42 drafting coordinator and agree both BLU-52 payloads and examples | Stable assistance clients wait for agreement; draft mock/examples and both offline demos can proceed. |
| Luke/account owners | Provider identity, account/quota, approved spending and retention | Paid tests; mock/no-model work is independent. |
| AWS admin + Luke | Actual account/role/service, operating owner, budget and release approval | Hosted changes; local demo and read-only documented diagnosis continue. |
| Luke | UI versus CLI/API boundary, who may approve corrections and capacity priorities | Final workflow authority/presentation; explicit local actor and contract demos remain provisional. |

## 10. Questions for your workstream

| Decision | Recommendation and gate |
| --- | --- |
| Architecture | Review the optional Stage A mock and separately decide on the Stage B local worker/store. Offline demos proceed in parallel. |
| Load and budgets | Approve section 7/8 assumptions or revise before freezing the benchmark. Budgets are proposals, not account authorization. |
| Provider | Evaluate Jev first under BLU-52; choose generator/hybrid only if benefit is measured. Keep paid mode off meanwhile. |
| Data/retention | Synthetic-first; adopt proposed local-demo expiry or supply alternatives. Partner data/provider permissions require a named decision. |
| Contracts/authority | Name BLU-42 coordinator and domain reviewer; approve two payloads, diagnostic coordinates and correction-approval role. |
| Hosted release | Reuse existing ECS/UI work; approve actual recovery/release separately with cost and rollback evidence. |

**Review status:** ready for Luke’s review; no final approval recorded. The requirements, diagram, contract examples, test design, budgets and linked work sequence are complete for review. Runtime benchmark, fault-injection results, live model evaluation, AWS verification and domain conformance signoff are implementation evidence still to be supplied, not prerequisites to reading this PRD.

**Evidence basis:** repository main b8cb9b3 and Linear BLU-36/40/41/42/51–57/28/65/66 read December 1; Luke’s target message supplied in this chat. Existing corpus observations are not new benchmark executions. This PRD neither changes issue assignments/status nor marks implementation approved.
