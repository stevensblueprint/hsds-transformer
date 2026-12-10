# Read-only AWS recovery checkpoint (BLU-51)

Status: diagnosis tooling prepared; live AWS state and root cause NOT VERIFIED.
This checkpoint blocks BLU-54's verified release. Luke's December 1 message asks
for read-only evidence for December 8, parallel to BLU-55's offline mock demo.
No deployment, desired-count change, paid model or new resource is authorized.

## Access and evidence collection

Ask the environment owner (Luke to identify) for the actual account, region,
cluster, service, stack, approved URL and an SSO read-only role. No role name is
known yet; do not invent an ARN. Minimum collector actions are
`sts:GetCallerIdentity`, `ecs:DescribeServices`, `ecs:ListTasks`,
`ecs:DescribeTasks`, `elasticloadbalancing:DescribeTargetHealth` on the approved
resources (list actions may require wildcard resources). No PassRole, secrets,
deployment or write permissions are needed. Follow organization SSO setup;
never paste credentials into issues or commit account configuration.

With AWS CLI v2 installed and the approved SSO profile signed in, run from repo root:

```text
python scripts/diagnose_ecs.py --profile APPROVED_PROFILE --region APPROVED_REGION --expected-account APPROVED_ACCOUNT --cluster APPROVED_CLUSTER --service APPROVED_SERVICE > aws-diagnosis.json
```

The collector checks the account before ECS reads, uses only read operations,
batches DescribeTasks requests, records UTC time and keeps partial evidence on
failure. Exit 1 means incomplete capture. `captured_review_required` means reads
succeeded, not that the service is healthy or recovery is approved. Review task
and target counts, service events, stopped reasons and each running digest.
Running tasks are not necessarily serving tasks. The collector correlates target
IP/port with task network evidence when a unique match is available, and shows
the matched container digest alongside target health. An unknown or missing digest,
an unmatched or ambiguous target, and instance targets require further review;
a match is an observation, not certification of serving identity. The collector does
not retrieve environment variables, secrets, task-definition bodies or log text.
AWS events/reasons can include operational details: review/redact before sharing.
No automatic file upload occurs. Retain evidence only in approved team storage.

If capture fails, inspect CLI stderr locally using the failed read command;
record the denied action and exact approved role ARN in the issue after owner
confirmation. Do not publish tokens or unredacted debug output. Expired SSO,
wrong identifiers, absent CLI and denied permissions are distinct blockers.

## Additional read-only checks by the operator

- Request the approved `/health` URL twice, record UTC/status/server header and
  timeout separately. Do not infer AWS cause from an HTTP 503 alone.
- Inspect stack outputs and deployed service configuration with the owner.
  Request `cloudformation:DescribeStacks`, `ecs:DescribeTaskDefinition` and
  relevant ALB describe permissions as needed. Inspect locally; export only
  image/configuration identifiers and safe settings, never environment values.
- Correlate target-health reasons, task stop/start times, capacity strategy,
  deployment events, health path/port/grace period, networking and image pulls.
  For Spot capacity/scaling, inspect actual events and scaling history; source
  min=0 is not evidence of the live cause.
- If startup remains unclear, request scoped `logs:DescribeLogStreams` and
  `logs:FilterLogEvents` for the confirmed group/time window. Inspect privately;
  record a sanitized error category and evidence reference, not uploaded data.
- Recheck after capture: these API calls are sequential observations, not an
  atomic snapshot. STOPPED history is limited; an empty result is inconclusive
  and does not rule out earlier stops or establish the cause. Check service events,
  logs, and other available evidence.

## Smallest recovery proposal for Luke

| Observed evidence | Candidate action to review | Cost and rollback requirement |
| --- | --- | --- |
| Confirmed zero desired tasks with owner-approved availability requirement | Consider minimum/desired 1 | Estimate regional Fargate, ALB and logs cost; restore recorded prior scaling/count configuration |
| Confirmed Spot capacity failure | Consider one On-Demand serving task | Compare regional On-Demand cost; retain prior capacity strategy and task definition |
| Image pull/startup/health failure | Correct the proven failing setting or restore a known-good digest/config | Record exact old/new revision, expected cost difference and approved rollback command |
| Insufficient evidence or access | Request the specific read permission/owner information | No mutation; keep recovery and BLU-54 blocked |

Do not apply any row until the owner approves exact environment, change, cost
ceiling and rollback. No reliable monthly estimate is possible until region,
runtime hours, actual task size and existing shared resources are confirmed.
After separately authorized recovery, verify every serving task's digest,
target health, repeated HTTP 200 and the synthetic CSV/JSON/malformed-input
smokes in [baseline-release.md](baseline-release.md). Record failures as well as
successes. BLU-54 handles immutable rollout; BLU-12 owns final certification.

## Review evidence record

Record UTC interval, operator/owner, account/region/resource identifiers,
collector source SHA, caller role, desired/running/pending counts, target-health
reasons, stopped-task reasons/events, actual serving digests (or unknown),
sanitized relevant log evidence, HTTP observations, proven cause vs hypotheses,
missing permissions, proposed diff, regional cost calculation and rollback.

Local authoring environment on December 1: AWS CLI unavailable; no live AWS
reads or recovery executed. No approved role/account/region/service identifiers
were supplied. These limitations must remain open in the review record.
