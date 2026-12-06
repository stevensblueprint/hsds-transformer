# Proposed ECS release procedure (BLU-54)

**Design only; not an executable or approved release job.** No environment,
resource identifiers, IAM policy, rollout, alarms, or rollback have been verified.
Deployment is outside the [semester MVP](semester-mvp-plan.md). Follow the
[baseline release checkpoint](baseline-release.md) for certification and evidence.
BLU-54 is blocked by [BLU-51](https://linear.app/stevensblueprint/issue/BLU-51/recover-the-hsds-aws-backend-and-diagnose-the-live-503);
the owner must resolve that investigation before applying this design.

## Decisions required before implementation

The infrastructure owner must record the AWS account and region, ECR repository,
ECS cluster and service ARNs, container name, task definition revision and runtime
platform, load balancer and target group, approved API URL and access method,
GitHub environment and reviewers, release and alarm owners, notification route,
and rollback window. Verify each against the existing service and infrastructure
source of truth; do not infer a target from an image name. Establish an approved
previous known-good task definition and digest, confirm both images will remain
pullable, and record the approved rollback and incident procedures. Resolve who
may change the service outside the release job and how those changes are fenced.
Stop if any decision or access is missing.

## Proposed job contract

Extend the existing [publication workflow](../.github/workflows/deploy.yml),
which calls the baseline and loads its saved image. Its successful publication
must be the prerequisite: no second image build or duplicate baseline. A release
job must use `needs: deploy` with the normal success condition, run only for the
intended main-branch commit, and bind to the approved protected GitHub environment.
Canceled, skipped, failed, or partially completed publication must not promote.
Keep publication and rollout in separate jobs and AWS roles. The job should
produce a durable evidence record for successes and failures, without input data
or secret values.

Pass the full commit SHA and the digest returned by the *same successful push*
as explicit job outputs, with run ID and attempt. Validate the digest format and
query the designated ECR repository by digest; do not look up `latest` or trust
a mutable SHA tag as proof. Record the registry manifest digest, media type,
platform and selected platform-specific manifest digest. If an index is pushed,
resolve exactly one manifest matching the task runtime architecture and OS; stop
if ambiguous. Compare runtime container `imageDigest` against the platform
manifest, not blindly against an index digest. Record both for traceability.
The current workflow logs the push result but does not expose these outputs;
adding and verifying that interface is necessary before implementing promotion.

Serialize all operations on this service, including rollback, using an approved
single-writer mechanism. GitHub concurrency alone is insufficient: pending runs
may be replaced, approvals can wait, and other workflows or manual AWS actions
can modify the service. After approval and immediately before any write, verify
the candidate is still the approved main revision and the service still matches
the expected prior task definition and deployment state. Use a durable,
monotonically ordered promotion record and a lock/fencing protocol enforced by
*every* authorized writer; reject stale candidates and stale lock holders, and
recheck before each mutation. ECS update-service is not a compare-and-swap;
without an enforceable single writer and reliable fencing, stop rather than
claiming concurrency safety. Define cancellation recovery and lock expiry without
allowing an expired holder to continue. Do not cancel an in-flight rollout to
make room for a new one.

OIDC trust for the rollout role must constrain audience and the exact repository
and protected environment subject. Enforce the allowed branch through GitHub
environment deployment rules and verify the source revision in the job; an
environment subject alone does not encode the branch. The role needs only
verified read access to the relevant ECR manifests, ECS service/tasks/task
definitions, target health and alarms, plus narrowly scoped registration and
service update permissions and `iam:PassRole` for the approved task and execution
roles. Check AWS action-specific resource and condition support before writing
the policy; some registration/read actions may require `Resource: "*"` with
available conditions. The publication role retains only its required ECR push
permissions and cannot update ECS or pass task roles. Do not put credentials or
unapproved resource identifiers into the repository.

## Operator sequence once approved and implemented

1. Record the approval, UTC time, workflow run/attempt, source SHA, push digest,
   platform digest, configuration revision and expected current service revision.
   Record the previous known-good digest, complete task definition and evidence.
   Check alarms, service and target health before starting; stop on drift or an
   unhealthy baseline.
2. Under the shared lock, validate the source, artifacts, approval, current service,
   and monotonic promotion record again. Start from the verified compatible task
   definition, change only the intended container image to `repository@sha256:…`,
   and register a revision preserving all required settings, including runtime
   platform, roles, secrets references, logging, ports, health checks and mounts.
   Review and record the resulting revision; do not log secret values.
3. Recheck fencing and the expected current service, then update only the verified
   service to the new revision. Record deployment IDs and timestamps. Wait with a
   bounded timeout for the intended deployment to complete and for healthy targets;
   ECS stability alone can reflect an automatic rollback. Confirm the primary
   deployment is the new revision, desired/running/healthy counts meet the owner's
   criteria, and no old targets are serving. Inspect every running service task,
   its task definition, container image digest, and health, reconciling task and
   target lists after rollout; fail on missing, changing, or unexpected replicas.
4. Run the documented `scripts/baseline_smoke.py` command against the approved URL.
   It covers CSV ZIP, JSON ZIP, JSON multipart, invalid ZIP and recovery. Separately
   perform the runtime nonroot temp write/delete probe and quiescent post-request
   cleanup check in [baseline-release.md](baseline-release.md). Record outputs,
   actual task identities, digest comparisons, alarms and timestamps; do not retain
   uploaded contents. Mark the candidate known-good only after all gates and owner
   sign-off. Attach evidence to [BLU-12](https://linear.app/stevensblueprint/issue/BLU-12/record-a-known-good-baseline-release-and-rollback-procedure).
5. On any timeout, alarm, unexpected revision/digest, smoke failure, cancellation,
   or loss of fencing, mark the release failed and notify the owner. Preserve the
   last known state and logs. The owner follows the approved incident and rollback
   procedure under the same serialization control; restore the exact prior task
   definition and digest, wait for convergence, and repeat identity, target health,
   smoke and temp checks. Confirm actual restoration rather than assuming ECS
   automatically rolled back. If control is lost, stop writes and escalate.

## Observability and rehearsal gates

The owner must specify and provision actionable alarms for unhealthy targets,
insufficient healthy/running tasks and failed or stalled deployments, including
thresholds, evaluation windows, missing-data treatment, routing, and an on-call
owner. Set bounded log retention and verify logs exclude uploaded contents and
secrets. Record the configured resources and test alert delivery using an
approved isolated rehearsal. Prove a failed rollout is visible and that the
prior known-good configuration is retained or restored; capture actual state and
timings. Do not inject failures into an unapproved or shared service.

Implementation and hosted verification remain pending until those decisions,
permissions, an approved environment, and a known-good rollback target exist.
Local document review does not establish OIDC policy correctness, actual ECS
behavior, alarm delivery, deployment health, or rollback success.
