"""BLU-28 model-off evaluation baseline: one test group per shortlisted case.

Each case is reproduced on the checked-in fixture, with no model involved:

* ``sanity_check``: must stay good. The output is non-empty and every field
  matches values derived by hand from the synthetic source CSVs, through both
  the library and ``POST /transform`` (HTTP 201 alone is not accepted).
* ``simple_mapping``: bounded repair candidate. The checked-in mapping yields
  0 organizations. The expected edit in
  ``tests/fixtures/eval_baseline/simple_mapping_repaired_organization_mapping.csv``
  yields one organization per source row with matching id, name and
  description. The repair is applied to a temporary copy; ``data/`` is not
  changed. Status: verified offline, awaiting reviewer sign-off.
* ``wrongiCarol.zip``: must not auto-fix. Its rows are identical to
  ``data/iCarol`` but the first header name is missing, so every value sits
  under the wrong column name. It must be rejected, not repaired.

Assertions compare source and output at runtime; no partner data values are
hard-coded here. The ``sanity_check`` values are synthetic.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.lib.transform.collections import build_collections, searching_and_assigning

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "eval_baseline"


def run_pipeline(data_dir: Path) -> dict[str, list[dict]]:
    return dict(searching_and_assigning(build_collections(str(data_dir))))


def zip_csv_dir(data_dir: Path) -> bytes:
    upload = io.BytesIO()
    with zipfile.ZipFile(upload, "w") as archive:
        for path in sorted(data_dir.glob("*.csv")):
            archive.writestr(path.name, path.read_bytes())
    return upload.getvalue()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("HSDS_TMP_DIR", str(tmp_path))
    with TestClient(app) as client:
        yield client


# --- Must stay good: sanity_check -------------------------------------------

# Derived by hand from data/sanity_check/*.csv and their mappings, not copied
# from a previous run. Services and programs are nested, so their top-level
# collections are empty, and the linking keys (organization_id, service_id)
# are consumed.
SANITY_CHECK_EXPECTED_ORGANIZATION = {
    "id": "1",
    "name": "Test Organization",
    "description": "Clean Me",
    "languages": [{"name": "en"}, {"name": "fr"}],
    "phones": [
        {"number": "555-0100", "type": "Office"},
        {"number": "555-0101", "type": "Mobile"},
    ],
    "attributes": [
        {"value": "HasWifi", "label": "Feature1"},
        {"value": "HasParking", "label": "Feature2"},
    ],
    "tags": ["tagA", "tagB"],
    "services": [
        {"id": "101", "name": "Service A", "program": {"id": "501", "name": "Program X"}},
        {"id": "102", "name": "Service B"},
    ],
}


def test_sanity_check_output_matches_expected_content():
    results = run_pipeline(DATA_DIR / "sanity_check")

    assert results == {
        "organization": [SANITY_CHECK_EXPECTED_ORGANIZATION],
        "service": [],
        "program": [],
    }


def test_sanity_check_filter_drops_inactive_rows(tmp_path):
    """The fixture's only organization is Active, so the mapping's
    ``Status = Active`` filter is not exercised by the checked-in data. Add a
    synthetic Inactive row to a temporary copy and confirm it is dropped."""
    shutil.copytree(DATA_DIR / "sanity_check", tmp_path / "sanity_check")
    orgs = tmp_path / "sanity_check" / "orgs.csv"
    with orgs.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(
            ["2", "Inactive Organization", "", "Inactive", "", "", "", "", "", "", "", ""]
        )

    results = run_pipeline(tmp_path / "sanity_check")

    assert [o["id"] for o in results["organization"]] == ["1"]


def test_sanity_check_is_deterministic():
    assert run_pipeline(DATA_DIR / "sanity_check") == run_pipeline(DATA_DIR / "sanity_check")


def test_sanity_check_api_output_matches_expected_content(client):
    response = client.post(
        "/transform",
        data={"input_format": "csv"},
        files={"zip_file": ("input.zip", zip_csv_dir(DATA_DIR / "sanity_check"), "application/zip")},
    )

    assert response.status_code == 201
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        assert archive.namelist() == ["organization_1.json"]
        organization = json.loads(archive.read("organization_1.json"))
    assert organization == SANITY_CHECK_EXPECTED_ORGANIZATION


# --- Repair candidate: simple_mapping ---------------------------------------


def _source_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_simple_mapping_checked_in_mapping_produces_nothing():
    """Before: the header is reversed (input column first), so row 2 is read
    as a filter on ``entity_id``, a column the source does not have, and no
    row passes. The mapped columns also do not exist in the source."""
    source = _source_rows(DATA_DIR / "simple_mapping" / "organizations.csv")
    with (DATA_DIR / "simple_mapping" / "organizations_organization_mapping.csv").open(
        newline="", encoding="utf-8"
    ) as f:
        mapping = list(csv.reader(f))

    assert mapping[0][:2] == ["input_file_col", "path"]
    assert mapping[1][0] not in source[0]
    assert source, "fixture must have source rows for the zero result to be a mapping problem"
    assert run_pipeline(DATA_DIR / "simple_mapping") == {"organization": []}


def test_simple_mapping_expected_edit_produces_source_matching_organizations(tmp_path):
    """After: path-first header, empty filter row, and mapping rows that use
    the source's real column names. Applied to a temporary copy only."""
    original = DATA_DIR / "simple_mapping"
    before = {p.name: p.read_bytes() for p in original.iterdir()}

    shutil.copy(original / "organizations.csv", tmp_path)
    shutil.copy(
        FIXTURES / "simple_mapping_repaired_organization_mapping.csv",
        tmp_path / "organizations_organization_mapping.csv",
    )
    results = run_pipeline(tmp_path)
    source = _source_rows(original / "organizations.csv")

    organizations = results["organization"]
    assert len(organizations) == len(source) == 10
    expected = sorted(
        ({"id": r["id"], "name": r["name"], "description": r["description"]} for r in source),
        key=lambda o: o["id"],
    )
    assert sorted(organizations, key=lambda o: o["id"]) == expected

    # The checked-in fixture is untouched.
    assert {p.name: p.read_bytes() for p in original.iterdir()} == before


# --- Must not auto-fix: wrongiCarol.zip -------------------------------------


def _csv_from_zip(archive: zipfile.ZipFile, name: str) -> list[list[str]]:
    with archive.open(name) as f:
        return list(csv.reader(io.TextIOWrapper(f, encoding="utf-8", newline="")))


def test_wrong_icarol_is_icarol_with_first_header_name_removed():
    """Why it must not be repaired: the data rows equal data/iCarol, but the
    header lost its first name, so each name sits one column left of its
    values. Dropping the missing column from the mapping would silently map
    wrong values."""
    with zipfile.ZipFile(DATA_DIR / "wrongiCarol.zip") as archive:
        wrong = _csv_from_zip(archive, "iCarol/iCarolData.csv")
    with (DATA_DIR / "iCarol" / "iCarolData.csv").open(newline="", encoding="utf-8") as f:
        good = list(csv.reader(f))

    assert wrong[0] == good[0][1:]
    assert wrong[1:] == good[1:]
    assert {len(row) for row in wrong[1:]} == {len(wrong[0]) + 1}


def test_wrong_icarol_is_rejected_by_library(tmp_path):
    with zipfile.ZipFile(DATA_DIR / "wrongiCarol.zip") as archive:
        archive.extractall(tmp_path)

    with pytest.raises(ValueError, match="Invalid mapping.*ResourceAgencyNum"):
        build_collections(str(tmp_path / "iCarol"))


def test_wrong_icarol_is_rejected_by_api(client):
    response = client.post(
        "/transform",
        data={"input_format": "csv"},
        files={
            "zip_file": (
                "wrongiCarol.zip",
                (DATA_DIR / "wrongiCarol.zip").read_bytes(),
                "application/zip",
            )
        },
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")
    assert "ResourceAgencyNum" in response.json()["detail"]
