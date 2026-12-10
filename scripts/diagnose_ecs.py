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


def correlate_targets(report, load_balancers):
    """Associate IP targets with a unique running task/container when evidence permits."""
    running_list = report["checks"].get("running_list")
    tasks = []
    complete = isinstance(running_list, list)
    if complete:
        for offset in range(0, len(running_list), 100):
            batch = report["checks"].get(f"running_tasks_{offset // 100}")
            if not isinstance(batch, dict) or batch.get("failures") or not isinstance(batch.get("tasks"), list):
                complete = False
                continue
            tasks.extend(batch["tasks"])
        if any(not isinstance(task, dict) for task in tasks):
            complete = False
            tasks = [task for task in tasks if isinstance(task, dict)]
        if len(tasks) != len(running_list) or {task.get("arn") for task in tasks} != set(running_list):
            complete = False
        for task in tasks:
            if not task.get("lastStatus"):
                complete = False
            if not isinstance(task.get("containers"), list) or not task["containers"]:
                complete = False
            if any(not container.get("lastStatus") or not container.get("name") for container in task.get("containers") or []):
                complete = False
            if not any(detail.get("name") == "privateIPv4Address" and detail.get("value")
                       for attachment in task.get("attachments") or [] for detail in attachment.get("details") or []) and not any(
                           interface.get("privateIpv4Address") for container in task.get("containers") or []
                           for interface in container.get("networkInterfaces") or []):
                complete = False

    results = []
    for index, lb in enumerate(load_balancers):
        health = report["checks"].get(f"target_health_{index}")
        if not isinstance(health, dict) or not isinstance(health.get("TargetHealthDescriptions"), list):
            results.append({"target_group": lb.get("targetGroupArn"), "status": "unknown", "reason": "target health unavailable"})
            continue
        for target in health["TargetHealthDescriptions"]:
            endpoint = target.get("Target") or {}
            state = (target.get("TargetHealth") or {}).get("State")
            matches = []
            for task in tasks:
                ips = {detail.get("value") for attachment in task.get("attachments") or []
                       for detail in attachment.get("details") or [] if detail.get("name") == "privateIPv4Address"}
                for container in task.get("containers") or []:
                    if task.get("lastStatus") != "RUNNING" or container.get("lastStatus") != "RUNNING" or not lb.get("containerName") or container.get("name") != lb.get("containerName") or not lb.get("containerPort"):
                        continue
                    ips_for_container = ips | {interface.get("privateIpv4Address") for interface in container.get("networkInterfaces") or []}
                    ports = {binding.get("hostPort") for binding in container.get("networkBindings") or []
                             if binding.get("containerPort") == lb.get("containerPort")}
                    if not container.get("networkBindings"):
                        ports.add(lb.get("containerPort"))
                    if endpoint.get("Id") and endpoint.get("Port") and endpoint["Id"] in ips_for_container and endpoint["Port"] in ports:
                        matches.append((task, container))
            entry = {"target_group": lb.get("targetGroupArn"), "target": endpoint, "health": state,
                     "status": "unknown"}
            if complete and len(matches) == 1:
                task, container = matches[0]
                entry.update({"task": task.get("arn"), "container": container.get("name"),
                              "digest": container.get("imageDigest"), "status": "matched"})
            results.append(entry)
    report["target_task_correlation"] = results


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
    if not services or services.get("failures") or len(services.get("services") or []) != 1:
        report["errors"].append({"check": "service", "action": "Confirm cluster/service identifiers and ecs:DescribeServices access"})
        return report
    for status in ("RUNNING", "STOPPED"):
        listed = check(status.lower() + "_list", "ecs", "list-tasks", "--cluster", cluster,
                       "--service-name", service, "--desired-status", status,
                       "--query", "taskArns")
        if listed is not None and not isinstance(listed, list):
            report["errors"].append({"check": status.lower() + "_list", "action": "Task list is unavailable or malformed"})
            continue
        if listed is None and status.lower() + "_list" in report["checks"]:
            report["errors"].append({"check": status.lower() + "_list", "action": "Task list is unavailable or malformed"})
        if listed:
            # DescribeTasks accepts at most 100 tasks. Preserve all returned identities.
            for offset in range(0, len(listed), 100):
                batch_name = f"{status.lower()}_tasks_{offset // 100}"
                requested = listed[offset:offset + 100]
                response = check(batch_name, "ecs", "describe-tasks",
                      "--cluster", cluster, "--tasks", *requested,
                      "--query", "{failures:failures,tasks:tasks[].{arn:taskArn,taskDefinition:taskDefinitionArn,lastStatus:lastStatus,health:healthStatus,stopCode:stopCode,stoppedReason:stoppedReason,attachments:attachments[].{details:details},containers:containers[].{name:name,image:image,imageDigest:imageDigest,lastStatus:lastStatus,exitCode:exitCode,reason:reason,networkInterfaces:networkInterfaces,networkBindings:networkBindings}}}")
                if batch_name in report["checks"]:
                    tasks = response.get("tasks") if isinstance(response, dict) else None
                    arns = [task.get("arn") for task in tasks if isinstance(task, dict)] if isinstance(tasks, list) else []
                    if (not isinstance(tasks, list) or len(arns) != len(tasks)
                            or any(not isinstance(arn, str) for arn in arns)
                            or len(arns) != len(requested) or set(arns) != set(requested)):
                        report["errors"].append({"check": batch_name, "action": "Task descriptions are missing or do not match the requested batch"})
    load_balancers = services["services"][0].get("loadBalancers")
    if load_balancers is None:
        report["errors"].append({"check": "load_balancers", "action": "Load balancer evidence is unavailable"})
    for index, lb in enumerate(load_balancers or []):
        if lb.get("targetGroupArn"):
            check(f"target_health_{index}", "elbv2", "describe-target-health",
                  "--target-group-arn", lb["targetGroupArn"])
    correlate_targets(report, load_balancers or [])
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
