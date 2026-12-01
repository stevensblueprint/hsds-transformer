# Demo evidence template

Copy this file for each run. Record **PASS**, **FAIL**, or **NOT RUN** for each applicable check with the observed result or reason. Use synthetic inputs and omit credentials and local personal paths from shared evidence.

| Run details | Evidence |
| --- | --- |
| Date and run type (mocked browser, live local smoke, MVP A, or MVP B) | |
| Exact API and UI commits and clean-checkout status | |
| Runtime and tool versions, exact setup and run commands | |
| Fixture, mapping versions, and expected output or defect list | |
| Pinned schema/profile and validator command for MVP runs | |
| Artifact locations and limitations | |

## Checks

| Check | Result and evidence |
| --- | --- |
| Mocked browser suite or real loopback API, as applicable. For live requests record method, route, status, and health response. | |
| Approved mapping/source version, approval step, and renewed approval after a change. For MVP, include rejected/stale mapping or rejected corrections and unknown-version checks as applicable. | |
| Downloaded ZIP member list, integrity result, and relevant output diff. For MVP A compare counts, IDs, fields and relationships with reviewed expectations and show a deliberate mismatch fails. | |
| MVP B baseline diagnostics with file, row, column and failed rule, approved v2, and rerun diff showing 2 resolved, 3 remaining, 0 new. | |
| Clean-checkout repeat, actual validator result if run, and any unverified criteria. | |
