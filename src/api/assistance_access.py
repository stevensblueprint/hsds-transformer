"""Local-only credentials and atomic quota accounting; no identity/cloud service."""

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

Task = Literal["mapping_suggestions", "diagnostic_explanation"]


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class User(ConfigModel):
    user_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    token_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    tasks: list[Task] = Field(min_length=1, max_length=2)
    expires_at: int = Field(gt=0)


class Limits(ConfigModel):
    user_daily_requests: int = Field(default=100, ge=0)
    total_daily_requests: int = Field(default=500, ge=0)
    user_minute_requests: int = Field(default=10, ge=0)
    total_minute_requests: int = Field(default=60, ge=0)
    user_daily_token_budget: int = Field(default=1_000_000, ge=0)
    total_daily_token_budget: int = Field(default=10_000_000, ge=0)
    user_daily_microusd: int = Field(default=0, ge=0)
    total_daily_microusd: int = Field(default=0, ge=0)
    user_concurrent: int = Field(default=2, ge=0)
    total_concurrent: int = Field(default=4, ge=0)


class AuthConfig(ConfigModel):
    users: list[User] = Field(min_length=1, max_length=100)
    limits: Limits = Field(default_factory=Limits)


class AccessDenied(Exception):
    def __init__(self, code, status):
        self.code, self.status = code, status
        super().__init__(code)


class Ledger:
    """Reservations count against caps immediately, including uncertain charges."""

    def __init__(self, path: Path, limits: Limits, clock=time.time):
        self.path, self.limits, self.clock = path, limits, clock
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, day INTEGER NOT NULL,
                created REAL NOT NULL, tokens INTEGER NOT NULL, cost INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('active','finished','uncertain'))
            )""")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=0.25)
        try:
            with db:
                yield db
        finally:
            db.close()

    def reserve(self, attempt_id, user_id, tokens, cost_microusd):
        if any(type(value) is not int or value < 0 for value in (tokens, cost_microusd)):
            raise ValueError("Reservations require nonnegative integer units")
        now = self.clock()
        day = int(now // 86400)  # UTC admission day, not the host timezone.
        try:
            with self.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT 1 FROM attempts WHERE state='uncertain' LIMIT 1").fetchone():
                    raise AccessDenied("budget_unavailable", 503)
                for owner, prefix in ((user_id, "user"), (None, "total")):
                    clause, params = (" AND user_id=?", (owner,)) if owner is not None else ("", ())
                    requests, used_tokens, used_cost = db.execute(
                        "SELECT COUNT(*), COALESCE(SUM(tokens),0), COALESCE(SUM(cost),0) "
                        "FROM attempts WHERE day=?" + clause, (day, *params)).fetchone()
                    minute = db.execute("SELECT COUNT(*) FROM attempts WHERE created>?" + clause,
                                        (now - 60, *params)).fetchone()[0]
                    active = db.execute("SELECT COUNT(*) FROM attempts WHERE state='active'" + clause,
                                        params).fetchone()[0]
                    if active >= getattr(self.limits, prefix + "_concurrent"):
                        raise AccessDenied("busy", 429)
                    if minute >= getattr(self.limits, prefix + "_minute_requests"):
                        raise AccessDenied("rate_limited", 429)
                    if (requests >= getattr(self.limits, prefix + "_daily_requests")
                            or used_tokens + tokens > getattr(self.limits, prefix + "_daily_token_budget")
                            or used_cost + cost_microusd > getattr(self.limits, prefix + "_daily_microusd")):
                        raise AccessDenied("budget_exhausted", 429)
                db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?)",
                           (attempt_id, user_id, day, now, tokens, cost_microusd, "active"))
        except sqlite3.Error:
            raise AccessDenied("budget_unavailable", 503) from None

    def finish(self, attempt_id, actual_microusd=None):
        """Unknown billing retains its full reservation; never silently refunds it."""
        if actual_microusd is not None and (type(actual_microusd) is not int or actual_microusd < 0):
            raise ValueError("Settlement requires nonnegative integer units")
        try:
            with self.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT cost,state FROM attempts WHERE id=?", (attempt_id,)).fetchone()
                if row is None:
                    raise AccessDenied("budget_unavailable", 503)
                if row[1] != "active":
                    return  # Replayed completion cannot refund or charge twice.
                if actual_microusd is None or actual_microusd > row[0]:
                    db.execute("UPDATE attempts SET cost=?,state='uncertain' WHERE id=?",
                               (row[0] if actual_microusd is None else actual_microusd, attempt_id))
                else:
                    db.execute("UPDATE attempts SET cost=?,state='finished' WHERE id=?",
                               (actual_microusd, attempt_id))
        except sqlite3.Error:
            raise AccessDenied("budget_unavailable", 503) from None

    def usage(self, user_id):
        try:
            with self.connection() as db:
                row = db.execute(
                    "SELECT COUNT(*),COALESCE(SUM(tokens),0),COALESCE(SUM(cost),0) "
                    "FROM attempts WHERE user_id=? AND day=?",
                    (user_id, int(self.clock() // 86400))).fetchone()
                active = db.execute("SELECT COUNT(*) FROM attempts WHERE user_id=? AND state='active'",
                                    (user_id,)).fetchone()[0]
            return {"requests": row[0], "reserved_token_budget": row[1],
                    "charged_or_reserved_microusd": row[2], "active": active}
        except sqlite3.Error:
            raise AccessDenied("budget_unavailable", 503) from None


class LocalAccess:
    def __init__(self, config: AuthConfig, ledger: Ledger, clock=time.time):
        if (len({u.user_id for u in config.users}) != len(config.users)
                or len({u.token_sha256 for u in config.users}) != len(config.users)):
            raise ValueError("Local users and credentials must be unique")
        self.config, self.ledger, self.clock = config, ledger, clock
        self.kill_path = ledger.path.parent / "DISABLED"

    def disabled(self):
        try:
            return self.kill_path.exists()
        except OSError:
            raise AccessDenied("budget_unavailable", 503) from None

    @classmethod
    def from_env(cls):
        try:
            path = Path(os.environ["HSDS_ASSISTANCE_AUTH_FILE"])
            config = AuthConfig.model_validate_json(path.read_bytes())
            ledger_path = Path(os.environ.get("HSDS_ASSISTANCE_LEDGER", str(path.parent / "budget.sqlite3")))
            return cls(config, Ledger(ledger_path, config.limits))
        except (KeyError, OSError, ValueError, ValidationError, sqlite3.Error):
            raise ValueError("A valid local assistance auth file and writable ledger are required") from None

    def authenticate(self, authorization):
        if not authorization or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{32,256}", authorization):
            raise AccessDenied("unauthorized", 401)
        digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
        for user in self.config.users:
            if hmac.compare_digest(digest, user.token_sha256) and self.clock() < user.expires_at:
                return user
        raise AccessDenied("unauthorized", 401)

    @staticmethod
    def authorize(user, task):
        if task not in user.tasks:
            raise AccessDenied("forbidden", 403)


def main():
    """Generate two expiring local users; write secrets to files, never stdout."""
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=False)
    users, credentials = [], {}
    for name in ("mapping-user", "validation-user"):
        token = secrets.token_urlsafe(32)
        credentials[name] = token
        users.append({"user_id": name, "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
                      "tasks": ["mapping_suggestions", "diagnostic_explanation"],
                      "expires_at": int(time.time()) + 8 * 3600})
    for name, content in (("auth.json", {"users": users}), ("credentials.json", credentials)):
        path = args.directory / name
        with path.open("x", encoding="utf-8") as stream:
            os.chmod(path, 0o600)
            json.dump(content, stream, indent=2)
    print("Created local auth.json and credentials.json; credentials expire in eight hours.")


if __name__ == "__main__":
    main()
