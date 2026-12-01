# Semester MVP plan

The semester MVP is two deterministic, repeatable end-to-end demos that run offline on synthetic fixtures. The December 8, 2026 checkpoint is a dry run. Release and deployment are outside its scope.

Track current work in the [Open Referral HSDS Transformer project in Linear](https://linear.app/stevensblueprint/project/open-referral-hsds-transformer-29f8ae412940).

## Demo A — approved mapping to HSDS output

1. Start with the synthetic `clean_orgs.csv` fixture and review the proposed mapping. Require explicit approval of the current mapping version before calling the existing transformation.
2. Run the existing transform and compare the resulting HSDS JSON and ZIP contents against independently reviewed expected outputs. Compare records, counts, IDs, field values, and any relationships present in the fixture.
3. Show that rejected or stale mapping proposals cannot reach the transform, and that the integration test detects a deliberate output mismatch.

Keep the offline integration test reusable and include the approval regression and deliberate mismatch as repeatable checks.

## Demo B — source diagnostics and approved corrections

1. Run validation on a synthetic fixture with five known seeded defects. Each deterministic diagnostic identifies the exact source file, row, column, and failed rule. Adding source diagnostics to the scoped validator preserves its existing pass/fail behavior.
2. Run the mapping v1 to diagnostics to approved v2 round trip. A human approves two corrections on a new version. Reject unknown versions and verify that rejected corrections leave data unchanged.
3. Rerun validation and compare the diagnostics with the baseline. The comparison must show **2 resolved, 3 remaining, and 0 new**. The flow runs without an LLM.

Use one agreed, versioned diagnostic JSON example that specifies the source row convention and how to handle missing source evidence. Pin the schema and profile and record the validator command. Support and compliance claims require verification against that setup. Confirm who can approve corrections and review the shared contract before the dry run.

## Evidence for the dry run

For each demo, record the exact commit and commands, synthetic fixture paths and versions, expected and actual outputs, and comparison results. Reproduce the result from a clean checkout with the required dependencies available locally. Capture the rejected or stale approval checks and the deliberate mismatch for Demo A, plus the before-and-after diagnostic diff, rejection check, and version checks for Demo B. HTTP success alone is insufficient evidence.

## Scope boundaries

Optional suggestion work uses two versioned payloads, one for mapping suggestions and one for diagnostic and correction suggestions. The client examples use mocks, and the FastAPI integration is deterministic and mock-only. This work is outside the MVP critical path.

Model suggestions are optional. Validation rules determine pass/fail, and approvals require a human. Live or paid providers, AWS deployment, and production changes are outside scope.
