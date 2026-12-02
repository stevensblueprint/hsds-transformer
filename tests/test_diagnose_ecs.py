import subprocess

import pytest

from scripts.diagnose_ecs import collect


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
            return {"failures": [], "tasks": [{"containers": [{"imageDigest": "sha256:example"}]}]}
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
