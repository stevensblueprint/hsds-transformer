import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from src.api.assistance import create_app, mock_provider
from src.api.assistance_access import AccessDenied, AuthConfig, Ledger, Limits, LocalAccess

ALICE_TOKEN = "a" * 43
BOB_TOKEN = "b" * 43


def access_at(tmp_path, **limits):
    config = AuthConfig.model_validate({"users": [
        {"user_id": name, "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
         "tasks": tasks, "expires_at": int(time.time()) + 3600}
        for name, token, tasks in [
            ("alice", ALICE_TOKEN, ["mapping_suggestions"]),
            ("bob", BOB_TOKEN, ["mapping_suggestions", "diagnostic_explanation"])]
    ], "limits": limits})
    return LocalAccess(config, Ledger(tmp_path / "budget.sqlite3", config.limits))


@pytest.fixture
def mapping():
    return json.loads((Path(__file__).parent / "fixtures/assistance/mapping.json").read_text())


def header(token):
    return {"Authorization": "Bearer " + token}


@pytest.mark.parametrize("headers", [{}, header("x" * 43), {"Authorization": "Basic abc"},
                                    {"X-User-ID": "alice"}, {"Authorization": "Bearer short"}])
def test_unauthorized_requests_never_reach_provider_or_ledger(tmp_path, mapping, headers):
    access = access_at(tmp_path)
    async def forbidden_provider(_):
        pytest.fail("unauthorized call reached provider")
    with TestClient(create_app(mode="mock", access=access, provider=forbidden_provider)) as client:
        response = client.post("/v0/assist", json=mapping, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert access.ledger.usage("alice")["requests"] == 0


def test_expiry_scope_and_user_isolation(tmp_path, mapping):
    access = access_at(tmp_path)
    diagnostic = json.loads((Path(__file__).parent / "fixtures/assistance/diagnostic.json").read_text())
    with TestClient(create_app(mode="mock", access=access)) as client:
        assert client.post("/v0/assist", json=diagnostic, headers=header(ALICE_TOKEN)).status_code == 403
        assert client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN)).status_code == 200
        bob = client.get("/v0/budget?user_id=alice", headers=header(BOB_TOKEN))
        assert bob.json()["user_id"] == "bob"
        assert bob.json()["usage"]["requests"] == 0
        assert bob.headers["Cache-Control"] == "no-store"
        assert client.get("/v0/budget").status_code == 401
        access.clock = lambda: int(time.time()) + 7200
        assert client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN)).status_code == 401


def test_startup_without_credentials_fails_closed(monkeypatch):
    monkeypatch.delenv("HSDS_ASSISTANCE_AUTH_FILE", raising=False)
    with pytest.raises(ValueError, match="valid local assistance auth file"):
        create_app(mode="mock")


def test_kill_switch_and_daily_quota_stop_provider(tmp_path, mapping, monkeypatch):
    access = access_at(tmp_path, user_daily_requests=1)
    called = 0
    async def provider(payload):
        nonlocal called
        called += 1
        return await mock_provider(payload)
    with TestClient(create_app(mode="mock", access=access, provider=provider)) as client:
        assert client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN)).status_code == 200
        denied = client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN))
        assert denied.json()["error"]["code"] == "budget_exhausted"
        monkeypatch.setenv("HSDS_ASSISTANCE_KILL_SWITCH", "1")
        assert client.post("/v0/assist", json=mapping, headers=header(BOB_TOKEN)).status_code == 503
    assert called == 1


def test_rate_and_token_limits_do_not_reset_with_new_app(tmp_path, mapping):
    access = access_at(tmp_path, user_minute_requests=1)
    with TestClient(create_app(mode="mock", access=access)) as client:
        client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN))
    restarted = access_at(tmp_path, user_minute_requests=1)
    with TestClient(create_app(mode="mock", access=restarted)) as client:
        response = client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN))
        assert response.json()["error"]["code"] == "rate_limited"
    restricted = access_at(tmp_path, user_daily_token_budget=1)
    with TestClient(create_app(mode="mock", access=restricted)) as client:
        response = client.post("/v0/assist", json=mapping, headers=header(BOB_TOKEN))
        assert response.json()["error"]["code"] == "budget_exhausted"


def test_sqlite_failure_does_not_call_provider(tmp_path, mapping):
    access = access_at(tmp_path)
    access.ledger.path = tmp_path / "absent" / "budget.sqlite3"
    async def forbidden_provider(_):
        pytest.fail("budget unavailable call reached provider")
    with TestClient(create_app(mode="mock", access=access, provider=forbidden_provider)) as client:
        response = client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "budget_unavailable"


def test_operator_kill_file_stops_new_calls_without_restart(tmp_path, mapping):
    access = access_at(tmp_path)
    with TestClient(create_app(mode="mock", access=access)) as client:
        access.kill_path.touch()
        assert client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN)).status_code == 503
        assert access.ledger.usage("alice")["requests"] == 0
        access.kill_path.unlink()
        assert client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN)).status_code == 200


def test_authentication_failures_do_not_log_tokens_or_headers(tmp_path, mapping, capsys):
    access = access_at(tmp_path)
    with TestClient(create_app(mode="mock", access=access)) as client:
        client.post("/v0/assist", json=mapping, headers=header("secret_sentinel" * 3))
        client.post("/v0/assist", json=mapping, headers=header(ALICE_TOKEN))
    logs = capsys.readouterr().err
    assert ALICE_TOKEN not in logs and "secret_sentinel" not in logs
    assert "outcome=unauthorized" in logs and "outcome=available" in logs


def test_positive_cost_cannot_be_reserved_under_default_zero_budget(tmp_path):
    ledger = Ledger(tmp_path / "budget.sqlite3", Limits())
    with pytest.raises(AccessDenied, match="budget_exhausted"):
        ledger.reserve("one", "alice", 1, 1)
    assert ledger.usage("alice")["requests"] == 0


@pytest.mark.parametrize("same_user", [True, False])
def test_parallel_reservations_cannot_overspend(tmp_path, same_user):
    limits = Limits(user_daily_microusd=10, total_daily_microusd=10)
    ledgers = [Ledger(tmp_path / "budget.sqlite3", limits) for _ in range(2)]
    barrier = Barrier(2)
    def reserve(index):
        barrier.wait()
        try:
            ledgers[index].reserve(str(index), "alice" if same_user or index == 0 else "bob", 1, 7)
            return "reserved"
        except AccessDenied as exc:
            return exc.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, [0, 1])) == ["budget_exhausted", "reserved"]


def test_settlement_refunds_only_known_unused_cost_and_is_idempotent(tmp_path):
    ledger = Ledger(tmp_path / "budget.sqlite3", Limits(user_daily_microusd=10, total_daily_microusd=10))
    ledger.reserve("one", "alice", 1, 10)
    ledger.finish("one", 4)
    ledger.finish("one", 0)
    assert ledger.usage("alice")["charged_or_reserved_microusd"] == 4
    ledger.reserve("two", "alice", 1, 6)
    with pytest.raises(AccessDenied, match="budget_exhausted"):
        ledger.reserve("three", "bob", 1, 1)


@pytest.mark.parametrize("actual", [None, 12])
def test_uncertain_or_overrun_charge_stops_new_admissions(tmp_path, actual):
    path = tmp_path / "budget.sqlite3"
    limits = Limits(user_daily_microusd=10, total_daily_microusd=10)
    ledger = Ledger(path, limits)
    ledger.reserve("one", "alice", 1, 10)
    ledger.finish("one", actual)
    reopened = Ledger(path, limits)
    with pytest.raises(AccessDenied, match="budget_unavailable"):
        reopened.reserve("two", "bob", 1, 0)
    assert ledger.usage("alice")["charged_or_reserved_microusd"] == (10 if actual is None else 12)


def test_crashed_reservation_remains_charged_and_occupies_slot(tmp_path):
    path = tmp_path / "budget.sqlite3"
    limits = Limits(user_concurrent=1, user_daily_microusd=10, total_daily_microusd=10)
    Ledger(path, limits).reserve("one", "alice", 1, 7)
    reopened = Ledger(path, limits)
    assert reopened.usage("alice")["charged_or_reserved_microusd"] == 7
    with pytest.raises(AccessDenied, match="busy"):
        reopened.reserve("two", "alice", 1, 0)


def test_utc_window_reset_does_not_reset_active_reservations(tmp_path):
    moment = [86400 - 1]
    ledger = Ledger(tmp_path / "budget.sqlite3", Limits(user_daily_requests=1, user_minute_requests=100,
                    user_concurrent=1), clock=lambda: moment[0])
    ledger.reserve("one", "alice", 1, 0)
    moment[0] += 86400
    with pytest.raises(AccessDenied, match="busy"):
        ledger.reserve("two", "alice", 1, 0)
    ledger.finish("one", 0)
    ledger.reserve("two", "alice", 1, 0)


def test_duplicate_identities_and_shared_tokens_rejected(tmp_path):
    access = access_at(tmp_path)
    users = [access.config.users[0], access.config.users[0]]
    with pytest.raises(ValueError, match="unique"):
        LocalAccess(AuthConfig(users=users), access.ledger)
