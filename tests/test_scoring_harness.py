"""BLU-66: repeatable, model-off scoring harness.

Each check sends a reviewed input + mapping through the real local transform
(POST /transform, the same path the UI uses), opens the returned ZIP and
compares it to an expected output that was written by hand.

Run it with:
    uv run --locked --extra api python -m pytest tests/test_scoring_harness.py -v

Fixtures live in tests/fixtures/scoring/<case>/:
    input/          source files + approved mapping files (never edited by tests)
    expected.json   hand-written expected output (see its "review" block)
    repair/         optional: a broken mapping and the one agreed edit that fixes it
"""
import copy
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import app

SCORING_DIR = Path(__file__).resolve().parent / "fixtures" / "scoring"
CASE_DIR = SCORING_DIR / "clean_orgs"


# ---------------------------------------------------------------------------
# Helper 1: run the real transform and read the output
# ---------------------------------------------------------------------------

def run_transform(client, input_dir):
    """Zip every file in input_dir, POST it to /transform, return the output.

    The return value is a dict like {"organization_org-1.json": {...}, ...}.
    To score a proposed mapping later, copy the input folder, swap in the
    proposed mapping file and pass that folder here. Nothing else changes.
    """
    upload = io.BytesIO()
    with zipfile.ZipFile(upload, "w") as archive:
        for path in sorted(Path(input_dir).iterdir()):
            archive.writestr(path.name, path.read_bytes())

    response = client.post(
        "/transform",
        data={"input_format": "csv"},
        files={"zip_file": ("input.zip", upload.getvalue(), "application/zip")},
    )
    assert response.status_code == 201, response.text

    output = {}
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None, "returned ZIP is corrupt"
        for name in archive.namelist():
            # Only file contents matter. ZIP order and timestamps are ignored.
            if name.endswith(".json"):
                output[Path(name).name] = json.loads(archive.read(name))
    return output


# ---------------------------------------------------------------------------
# Helper 2: compare expected vs actual and describe every difference
# ---------------------------------------------------------------------------

def compare_values(expected, actual, where, problems):
    """Compare two JSON values and add a readable line to problems per mismatch."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in expected:
            if key not in actual:
                problems.append(f"{where}: missing field '{key}' (expected {expected[key]!r})")
            else:
                compare_values(expected[key], actual[key], f"{where}.{key}", problems)
        for key in actual:
            if key not in expected:
                problems.append(f"{where}: unexpected field '{key}' = {actual[key]!r}")

    elif isinstance(expected, list) and isinstance(actual, list):
        # Lists of records with ids (like services) are matched by id,
        # so a different order is not a failure but a missing link is.
        if all(isinstance(item, dict) and "id" in item for item in expected + actual):
            expected_by_id = {item["id"]: item for item in expected}
            actual_by_id = {item["id"]: item for item in actual}
            for item_id in expected_by_id:
                if item_id not in actual_by_id:
                    problems.append(f"{where}: missing linked record id={item_id!r}")
                else:
                    compare_values(expected_by_id[item_id], actual_by_id[item_id],
                                   f"{where}[id={item_id}]", problems)
            for item_id in actual_by_id:
                if item_id not in expected_by_id:
                    problems.append(f"{where}: unexpected linked record id={item_id!r}")
        elif expected != actual:
            problems.append(f"{where}: expected {expected!r}, got {actual!r}")

    elif expected != actual:
        problems.append(f"{where}: expected {expected!r}, got {actual!r}")


def score(expected, output):
    """Return a list of problems. An empty list means the output matches."""
    problems = []
    if len(output) != expected["record_count"]:
        problems.append(
            f"record count: expected {expected['record_count']}, got {len(output)}"
        )
    for filename in expected["records"]:
        if filename not in output:
            problems.append(f"{filename}: missing from output")
    for filename in output:
        if filename not in expected["records"]:
            problems.append(f"{filename}: not expected in output")
    for filename, expected_record in expected["records"].items():
        if filename in output:
            compare_values(expected_record, output[filename], filename, problems)
    return problems


def report(problems):
    return "Output does not match expected:\n  " + "\n  ".join(problems)


# ---------------------------------------------------------------------------
# Shared setup
# ---------------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("HSDS_TMP_DIR", str(tmp_path / "api_tmp"))
    with TestClient(app) as client:
        yield client


def load_expected():
    return json.loads((CASE_DIR / "expected.json").read_text(encoding="utf-8"))


def snapshot_files(folder):
    """Remember the exact bytes of every file, to prove inputs were not changed."""
    return {path.name: path.read_bytes() for path in sorted(Path(folder).iterdir())}


# ---------------------------------------------------------------------------
# Check 1: known-good
# ---------------------------------------------------------------------------

def test_known_good_matches_expected(client):
    expected = load_expected()
    output = run_transform(client, CASE_DIR / "input")
    problems = score(expected, output)
    assert problems == [], report(problems)


# ---------------------------------------------------------------------------
# Check 2: a deliberately wrong expectation fails with a useful diff
# ---------------------------------------------------------------------------

def test_wrong_expectation_gives_record_and_field_diff(client):
    output = run_transform(client, CASE_DIR / "input")

    wrong = copy.deepcopy(load_expected())
    wrong["records"]["organization_org-2.json"]["name"] = "Wrong Name On Purpose"
    problems = score(wrong, output)
    assert problems == [
        "organization_org-2.json.name: expected 'Wrong Name On Purpose', "
        "got 'Hoboken Youth Tutoring'"
    ]

    # Restored (the real expected file) passes again.
    assert score(load_expected(), output) == []


# ---------------------------------------------------------------------------
# Check 3: one mapping repair
# ---------------------------------------------------------------------------

def test_mapping_repair_fixes_only_the_broken_field(client, tmp_path):
    expected = load_expected()
    repair = json.loads((CASE_DIR / "repair" / "repair.json").read_text(encoding="utf-8"))
    original_inputs = snapshot_files(CASE_DIR / "input")

    # Work on a temporary copy that uses the broken mapping.
    work_dir = tmp_path / "repair_case"
    shutil.copytree(CASE_DIR / "input", work_dir)
    mapping_path = work_dir / repair["mapping_file"]
    shutil.copyfile(CASE_DIR / "repair" / "broken_organization_mapping.csv", mapping_path)

    # 1. Baseline: the broken mapping fails, and only on the field we expect.
    baseline_output = run_transform(client, work_dir)
    baseline_problems = score(expected, baseline_output)
    assert baseline_problems, "the broken mapping should fail before the repair"
    for problem in baseline_problems:
        assert any(f".{field}:" in problem for field in repair["expected_changed_fields"]), (
            f"baseline failure outside the agreed field: {problem}"
        )

    # 2. Apply exactly the one agreed edit to the temporary mapping.
    text = mapping_path.read_text(encoding="utf-8")
    assert text.count(repair["edit"]["replace"]) == 1, "edit must match exactly one line"
    mapping_path.write_text(text.replace(repair["edit"]["replace"], repair["edit"]["with"]),
                            encoding="utf-8")

    # 3. Rerun: now it matches expected.
    repaired_output = run_transform(client, work_dir)
    problems = score(expected, repaired_output)
    assert problems == [], report(problems)

    # 4. No unrelated changes: baseline and repaired differ only in the agreed field.
    changes = []
    compare_values(baseline_output, repaired_output, "baseline->repaired", changes)
    assert changes, "the repair should change something"
    for change in changes:
        assert any(f".{field}:" in change for field in repair["expected_changed_fields"]), (
            f"repair changed something unrelated: {change}"
        )

    # 5. The checked-in input folder was never touched.
    assert snapshot_files(CASE_DIR / "input") == original_inputs
