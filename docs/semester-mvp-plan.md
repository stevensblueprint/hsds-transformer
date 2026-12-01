# Semester MVP plan

The semester MVP is two deterministic, repeatable end-to-end demos that run offline on synthetic fixtures. The December 8, 2026 checkpoint is a dry run. Release and deployment are outside its scope.

This plan records the December 1, 2026 checkpoint. Use the [Open Referral HSDS Transformer project in Linear](https://linear.app/stevensblueprint/project/open-referral-hsds-transformer-29f8ae412940) for current assignments, blockers, and status. The criteria below describe what the demos must show.

## Demo A — approved mapping to HSDS output

1. Start with the synthetic `clean_orgs.csv` fixture and review the proposed mapping. Require explicit approval of the current mapping version before calling the existing transformation.
2. Run the existing transform and compare the resulting HSDS JSON and ZIP contents against independently reviewed expected outputs. Compare records, counts, IDs, field values, and any relationships present in the fixture.
3. Show that rejected or stale mapping proposals cannot reach the transform, and that the integration test detects a deliberate output mismatch.

Bradley owns the mapping flow and approval regression ([BLU-65](https://linear.app/stevensblueprint/issue/BLU-65), [BLU-67](https://linear.app/stevensblueprint/issue/BLU-67)). Umer owns the reusable offline integration test, including the comparison work folded in from [BLU-68](https://linear.app/stevensblueprint/issue/BLU-68) ([BLU-66](https://linear.app/stevensblueprint/issue/BLU-66)). The proposed fixture and expected-output handoff is December 4, 2026.

## Demo B — source diagnostics and approved corrections

1. Run validation on a synthetic fixture with five known seeded defects. Each deterministic diagnostic identifies the exact source file, row, column, and failed rule. Adding source diagnostics to the scoped validator preserves its existing pass/fail behavior.
2. Run the mapping v1 to diagnostics to approved v2 round trip. A human approves two corrections on a new version. Reject unknown versions and verify that rejected corrections leave data unchanged.
3. Rerun validation and compare the diagnostics with the baseline. The comparison must show **2 resolved, 3 remaining, and 0 new**. The flow runs without an LLM.

Ariel owns the seeded fixture and the rerun comparison ([BLU-58](https://linear.app/stevensblueprint/issue/BLU-58), [BLU-62](https://linear.app/stevensblueprint/issue/BLU-62)). Cristiano owns source diagnostics for one validator and the versioned round trip ([BLU-59](https://linear.app/stevensblueprint/issue/BLU-59), [BLU-64](https://linear.app/stevensblueprint/issue/BLU-64)).

- [BLU-57](https://linear.app/stevensblueprint/issue/BLU-57) blocks both of Cristiano's scoped tickets until the team agrees on one versioned diagnostic JSON example, the source row convention, and how to handle missing source evidence.
- [BLU-13](https://linear.app/stevensblueprint/issue/BLU-13) tracks pinning the schema and profile and recording the validator command. Support and compliance claims require verification against the pinned setup.
- [BLU-42](https://linear.app/stevensblueprint/issue/BLU-42) tracks confirmation of the shared-contract owner, correction approval authority, and reviewers.

## Evidence for the dry run

For each demo, record the exact commit and commands, synthetic fixture paths and versions, expected and actual outputs, and comparison results. Reproduce the result from a clean checkout with the required dependencies available locally. Capture the rejected or stale approval checks and the deliberate mismatch for Demo A, plus the before-and-after diagnostic diff, rejection check, and version checks for Demo B. HTTP success alone is insufficient evidence.

## Parallel work outside the MVP critical path

- Luke owns two versioned task payloads, one for mapping suggestions and one for diagnostic and correction suggestions, plus mock-backed client examples. The payload contract formally blocks the FastAPI seam and the client examples. ([BLU-52](https://linear.app/stevensblueprint/issue/BLU-52), [BLU-56](https://linear.app/stevensblueprint/issue/BLU-56))
- Collin owns a deterministic, mock-only FastAPI seam and read-only diagnosis of the AWS 503. ([BLU-55](https://linear.app/stevensblueprint/issue/BLU-55), [BLU-51](https://linear.app/stevensblueprint/issue/BLU-51))

Model suggestions are optional. Validation rules determine pass/fail, and approvals require a human. Live or paid providers, AWS deployment, and production changes are outside scope.
