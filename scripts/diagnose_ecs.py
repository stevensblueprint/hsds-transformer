"""Capture selected, read-only ECS/ALB evidence; never deploy or retrieve logs."""

import argparse
import json
import subprocess
from datetime import datetime, timezone


def aws(region, profile, *args):
    command = ["aws", "--region", region, "--output", "json", "--no-cli-pager"]
    if profile:
        command += ["--profile", profile]
    result = subprocess.run(command + list(args), capture_output=True, text=True, timeout=60)
    if result.returncode:
        # AWS stderr may contain environment details; keep it out of shared evidence.
        raise RuntimeError("AWS request failed; inspect permissions/session locally")
    return json.loads(result.stdout)


def collect(region, profile, cluster, service, expected_account, call=aws):
    report = {"timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "region": region, "cluster": cluster, "service": service,
              "status": "incomplete", "checks": {}, "errors": []}

    def check(name, *args):
        try:
            result = call(region, profile, *args)
            report["checks"][name] = result
            if isinstance(result, dict) and result.get("failures"):
                report["errors"].append({"check": name, "action": "Review AWS resource failures; capture is incomplete"})
            return result
        except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError):
            report["errors"].append({"check": name, "action": "Check AWS CLI, SSO session and read-only role permissions locally"})
            return None

    identity = check("identity", "sts", "get-caller-identity", "--query", "{Account:Account,Arn:Arn}")
    if not identity or identity.get("Account") != expected_account:
        report["errors"].append({"check": "account_guard", "action": "Confirm expected account with the environment owner; no ECS reads attempted"})
        return report
    services = check("service", "ecs", "describe-services", "--cluster", cluster,
                     "--services", service, "--query",
                     "{failures:failures,services:services[].{arn:serviceArn,desired:desiredCount,running:runningCount,pending:pendingCount,taskDefinition:taskDefinition,capacity:capacityProviderStrategy,deployments:deployments[].{status:status,rolloutState:rolloutState,failedTasks:failedTasks},events:events[:10],loadBalancers:loadBalancers}}")
    if not services or services.get("failures") or len(services.get("services", [])) != 1:
        report["errors"].append({"check": "service", "action": "Confirm cluster/service identifiers and ecs:DescribeServices access"})
        return report
    for status in ("RUNNING", "STOPPED"):
        listed = check(status.lower() + "_list", "ecs", "list-tasks", "--cluster", cluster,
                       "--service-name", service, "--desired-status", status,
                       "--query", "taskArns")
        if listed:
            # DescribeTasks accepts at most 100 tasks. Preserve all returned identities.
            for offset in range(0, len(listed), 100):
                check(f"{status.lower()}_tasks_{offset // 100}", "ecs", "describe-tasks",
                      "--cluster", cluster, "--tasks", *listed[offset:offset + 100],
                      "--query", "{failures:failures,tasks:tasks[].{arn:taskArn,taskDefinition:taskDefinitionArn,lastStatus:lastStatus,health:healthStatus,stopCode:stopCode,stoppedReason:stoppedReason,containers:containers[].{name:name,image:image,imageDigest:imageDigest,lastStatus:lastStatus,exitCode:exitCode,reason:reason}}}")
    for index, lb in enumerate(services["services"][0].get("loadBalancers", [])):
        if lb.get("targetGroupArn"):
            check(f"target_health_{index}", "elbv2", "describe-target-health",
                  "--target-group-arn", lb["targetGroupArn"])
    if not report["errors"]:
        report["status"] = "captured_review_required"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("region", "cluster", "service", "expected-account"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--profile")
    args = parser.parse_args()
    report = collect(args.region, args.profile, args.cluster, args.service, args.expected_account)
    print(json.dumps(report, indent=2))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
