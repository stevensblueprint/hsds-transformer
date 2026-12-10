import subprocess
import sys
import json

import pytest

from scripts.diagnose_ecs import collect
from scripts import diagnose_ecs


def fake_aws(calls, *, account="123456789012", fail=None):
    def call(region, profile, *args):
        calls.append(args)
        operation = args[:2]
        if operation == fail:
            raise RuntimeError("secret sentinel must not enter evidence")
        if operation == ("sts", "get-caller-identity"):
            return {"Account": account, "Arn": "read-only-role"}
        if operation == ("ecs", "describe-services"):
            return {"failures": [], "services": [{"desired": 1, "running": 0,
                    "loadBalancers": [{"targetGroupArn": "target"}]}]}
        if operation == ("ecs", "list-tasks"):
            return [f"task-{i}" for i in range(101)] if "RUNNING" in args else []
        if operation == ("ecs", "describe-tasks"):
            requested = args[args.index("--tasks") + 1:args.index("--query")]
            return {"failures": [], "tasks": [{"arn": arn, "containers": [{"imageDigest": "sha256:example"}]} for arn in requested]}
        if operation == ("elbv2", "describe-target-health"):
            return {"TargetHealthDescriptions": []}
        raise AssertionError(operation)
    return call


def test_capture_batches_tasks_and_only_uses_read_operations():
    calls = []
    report = collect("region", None, "cluster", "service", "123456789012", fake_aws(calls))
    assert report["status"] == "captured_review_required"
    assert report["checks"]["service"]["services"][0]["running"] == 0
    batches = [c for c in calls if c[:2] == ("ecs", "describe-tasks")]
    assert len(batches) == 2
    assert "running_tasks_1" in report["checks"]
    assert {c[:2] for c in calls} == {
        ("sts", "get-caller-identity"), ("ecs", "describe-services"),
        ("ecs", "list-tasks"), ("ecs", "describe-tasks"),
        ("elbv2", "describe-target-health"),
    }


def test_wrong_account_stops_before_resource_reads():
    calls = []
    report = collect("r", None, "c", "s", "different", fake_aws(calls))
    assert len(calls) == 1
    assert report["status"] == "incomplete"


def test_denied_target_health_is_incomplete_and_does_not_leak_stderr():
    report = collect("r", None, "c", "s", "123456789012",
                     fake_aws([], fail=("elbv2", "describe-target-health")))
    assert report["status"] == "incomplete"
    assert report["errors"][0]["check"] == "target_health_0"
    assert "sentinel" not in str(report)


@pytest.mark.parametrize("error", [FileNotFoundError(), subprocess.TimeoutExpired("aws", 60)])
def test_missing_cli_or_timeout_preserves_actionable_failure(error):
    def fail(*args):
        raise error
    report = collect("r", None, "c", "s", "123456789012", fail)
    assert report["status"] == "incomplete"
    assert "AWS CLI" in report["errors"][0]["action"]


def test_resource_failures_do_not_count_as_complete():
    base = fake_aws([])
    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-tasks"):
            return {"failures": [{"reason": "MISSING"}], "tasks": []}
        return base(region, profile, *args)
    assert collect("r", None, "c", "s", "123456789012", call)["status"] == "incomplete"


@pytest.mark.parametrize("response", [
    None,
    {"failures": [], "tasks": None},
    {"failures": []},
    {"failures": [], "tasks": []},
    {"failures": [], "tasks": [{"arn": "other"}]},
    {"failures": [], "tasks": [{"arn": "task-1"}, {"arn": "task-1"}]},
])
@pytest.mark.parametrize("desired_status", ["RUNNING", "STOPPED"])
def test_missing_or_mismatched_task_batch_fails_cli(monkeypatch, capsys, response, desired_status):
    base = fake_aws([])

    def call(region, profile, *args):
        if args[:2] == ("ecs", "list-tasks"):
            return ["task-1"] if desired_status in args else []
        if args[:2] == ("ecs", "describe-tasks"):
            return response
        return base(region, profile, *args)

    report = collect("r", None, "c", "s", "123456789012", call)
    assert report["status"] == "incomplete"
    assert any(error["check"] == desired_status.lower() + "_tasks_0" for error in report["errors"])

    monkeypatch.setattr(diagnose_ecs, "collect", lambda *args: collect(*args, call=call))
    monkeypatch.setattr(sys, "argv", ["diagnose_ecs", "--region", "r", "--cluster", "c", "--service", "s", "--expected-account", "123456789012"])
    assert diagnose_ecs.main() == 1
    assert json.loads(capsys.readouterr().out)["status"] == "incomplete"


def test_healthy_target_matches_running_task_and_digest():
    base = fake_aws([])
    def call(region, profile, *args):
        operation = args[:2]
        if operation == ("ecs", "describe-services"):
            return {"services": [{"loadBalancers": [{"targetGroupArn": "tg", "containerName": "api", "containerPort": 8000}]}]}
        if operation == ("ecs", "list-tasks"):
            return ["task-1"] if "RUNNING" in args else []
        if operation == ("ecs", "describe-tasks"):
            return {"failures": [], "tasks": [{"arn": "task-1", "lastStatus": "RUNNING", "attachments": [{"details": [{"name": "privateIPv4Address", "value": "10.0.0.1"}]}],
                    "containers": [{"name": "api", "lastStatus": "RUNNING", "imageDigest": "sha256:abc"}]}]}
        if operation == ("elbv2", "describe-target-health"):
            return {"TargetHealthDescriptions": [
                {"Target": {"Id": "10.0.0.1", "Port": 8000}, "TargetHealth": {"State": "healthy"}},
                {"Target": {"Id": "10.0.0.2", "Port": 8000}, "TargetHealth": {"State": "unhealthy"}}]}
        return base(region, profile, *args)
    report = collect("r", None, "c", "s", "123456789012", call)
    matched, unknown = report["target_task_correlation"]
    assert (matched["status"], matched["health"], matched["task"], matched["digest"]) == ("matched", "healthy", "task-1", "sha256:abc")
    assert unknown["status"] == "unknown"


def test_missing_task_read_keeps_healthy_target_unknown():
    base = fake_aws([])
    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-tasks"):
            raise RuntimeError("denied")
        if args[:2] == ("elbv2", "describe-target-health"):
            return {"TargetHealthDescriptions": [{"Target": {"Id": "10.0.0.1", "Port": 80}, "TargetHealth": {"State": "healthy"}}]}
        return base(region, profile, *args)
    report = collect("r", None, "c", "s", "123456789012", call)
    assert report["status"] == "incomplete"
    assert report["target_task_correlation"][0]["status"] == "unknown"


def test_duplicate_ip_and_port_do_not_claim_a_serving_digest():
    base = fake_aws([])
    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-services"):
            return {"services": [{"loadBalancers": [{"targetGroupArn": "tg", "containerName": "api", "containerPort": 80}]}]}
        if args[:2] == ("ecs", "list-tasks"):
            return ["a", "b"] if "RUNNING" in args else []
        if args[:2] == ("ecs", "describe-tasks"):
            return {"tasks": [{"arn": arn, "lastStatus": "RUNNING", "attachments": [{"details": [{"name": "privateIPv4Address", "value": "10.0.0.1"}]}],
                               "containers": [{"name": "api", "lastStatus": "RUNNING", "imageDigest": "sha256:" + arn}]} for arn in ("a", "b")]}
        if args[:2] == ("elbv2", "describe-target-health"):
            return {"TargetHealthDescriptions": [{"Target": {"Id": "10.0.0.1", "Port": 80}, "TargetHealth": {"State": "healthy"}}]}
        return base(region, profile, *args)
    correlation = collect("r", None, "c", "s", "123456789012", call)["target_task_correlation"][0]
    assert correlation["status"] == "unknown"
    assert "digest" not in correlation


def correlation_report(task, *, target=None):
    base = fake_aws([])
    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-services"):
            return {"services": [{"loadBalancers": [{"targetGroupArn": "tg", "containerName": "api", "containerPort": 80}]}]}
        if args[:2] == ("ecs", "list-tasks"):
            return ["task-1"] if "RUNNING" in args else []
        if args[:2] == ("ecs", "describe-tasks"):
            return {"tasks": [task]}
        if args[:2] == ("elbv2", "describe-target-health"):
            return {"TargetHealthDescriptions": [target or {"Target": {"Id": "10.0.0.1", "Port": 80}, "TargetHealth": {"State": "healthy"}}]}
        return base(region, profile, *args)
    return collect("r", None, "c", "s", "123456789012", call)


def running_task():
    return {"arn": "task-1", "lastStatus": "RUNNING",
            "attachments": [{"details": [{"name": "privateIPv4Address", "value": "10.0.0.1"}]}],
            "containers": [{"name": "api", "lastStatus": "RUNNING", "imageDigest": "sha256:abc"}]}


@pytest.mark.parametrize("field", ["attachments", "containers"])
def test_null_task_collections_are_unknown(field):
    task = running_task()
    task[field] = None
    assert correlation_report(task)["target_task_correlation"][0]["status"] == "unknown"


@pytest.mark.parametrize("field", ["networkInterfaces", "networkBindings"])
def test_null_container_collections_do_not_crash(field):
    task = running_task()
    task["containers"][0][field] = None
    assert correlation_report(task)["target_task_correlation"][0]["status"] == "matched"


@pytest.mark.parametrize("task_status,container_status", [("PENDING", "RUNNING"), ("RUNNING", "STOPPED"), (None, "RUNNING"), ("RUNNING", None)])
def test_target_requires_running_task_and_container(task_status, container_status):
    task = running_task()
    task["lastStatus"] = task_status
    task["containers"][0]["lastStatus"] = container_status
    assert correlation_report(task)["target_task_correlation"][0]["status"] == "unknown"


def test_target_must_match_configured_container_and_port():
    task = running_task()
    task["containers"].append({"name": "other", "lastStatus": "RUNNING", "networkBindings": [{"containerPort": 80, "hostPort": 80}]})
    task["containers"][0]["networkBindings"] = [{"containerPort": 80, "hostPort": 81}]
    assert correlation_report(task)["target_task_correlation"][0]["status"] == "unknown"


def test_null_service_and_nested_health_collections_do_not_crash():
    base = fake_aws([])
    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-services"):
            return {"services": None}
        return base(region, profile, *args)
    assert collect("r", None, "c", "s", "123456789012", call)["status"] == "incomplete"
    task = running_task()
    task["attachments"] = [{"details": None}]
    assert correlation_report(task, target={"Target": None, "TargetHealth": None})["target_task_correlation"][0]["status"] == "unknown"


def test_null_load_balancers_leave_capture_incomplete():
    base = fake_aws([])

    def call(region, profile, *args):
        if args[:2] == ("ecs", "describe-services"):
            return {"services": [{"loadBalancers": None}]}
        return base(region, profile, *args)

    report = collect("r", None, "c", "s", "123456789012", call)
    assert report["status"] == "incomplete"
    assert any(error["check"] == "load_balancers" for error in report["errors"])
