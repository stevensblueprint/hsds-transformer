"""BLU-59 diagnostics collector: structured findings without changing pass/fail.

Tests assert on internal ``Diagnostic`` fields so they survive a schema swap;
only ``test_provisional_record_shape`` knows the external record shape.
"""

from pathlib import Path

import pytest

from src.lib.transform.collections import build_collections
from src.lib.transform.custom_transform.transforms_loader import TransformsRegistry
from src.lib.transform.diagnostic_schema import SCHEMA_VERSION
from src.lib.transform.diagnostics import DiagnosticError, DiagnosticsCollector
from src.lib.transform.parser import validate_mapping_against_parsed_data

ROOT = Path(__file__).parent.parent
STANDIN = Path(__file__).parent / "fixtures" / "diagnostics_standin"
TRANSFORMS = ROOT / "src" / "lib" / "transform" / "custom_transform" / "custom_transforms.py"
CLEAN = ROOT / "data" / "transform_test"

# Hand-written from the fixture README, not captured from a run.
# (code, source_file, row_index (0-based), column, evidence, rule)
EXPECTED = {
    ("invalid_transform", None, None, "name", None, "titlecase"),
    ("transform_failed", "phones.csv", 3, "number", "N/A", "clean_phone"),
    ("transform_failed", "phones.csv", 6, "number", "555-0199", "clean_phone"),
    ("missing_column", "services.csv", None, "Email", None, "column_exists"),
    ("missing_column", "services.csv", None, "Fees", None, "column_exists"),
}


def collect(directory=STANDIN, registry_path=TRANSFORMS, run_id="run-test"):
    collector = DiagnosticsCollector(run_id=run_id)
    with pytest.raises(DiagnosticError, match="Validation found 5 issue"):
        build_collections(str(directory), TransformsRegistry(registry_path), diagnostics=collector)
    return collector


def test_collect_mode_reports_all_five_seeded_defects():
    found = {
        (d.code, d.source_file, d.row_index, d.column, d.evidence, d.rule)
        for d in collect().diagnostics
    }
    assert found == EXPECTED


def test_row_four_keeps_literal_value_and_column():
    row4 = next(d for d in collect().diagnostics if d.row_index == 3)
    assert (row4.source_file, row4.column, row4.evidence) == ("phones.csv", "number", "N/A")
    assert row4.stage == "transform"


def test_missing_column_names_the_output_path():
    fees = next(d for d in collect().diagnostics if d.column == "Fees")
    assert fees.target_path == "fees_description"
    assert fees.mapping_file == "services_service_mapping.csv"


def test_without_collector_first_failure_still_raises_as_before():
    with pytest.raises(ValueError) as caught:
        build_collections(str(STANDIN), TransformsRegistry(TRANSFORMS))
    # Fail-fast: one check's own message and only that check's findings.
    assert "Validation found" not in str(caught.value)
    assert caught.value.diagnostics


def test_clean_run_collects_nothing_and_builds_output():
    collector = DiagnosticsCollector()
    results = build_collections(
        str(CLEAN), TransformsRegistry(CLEAN / "transforms.py"), diagnostics=collector
    )
    assert results[0][1][0]["phone"] == "303-617-2300"
    assert len(collector) == 0
    assert collector.to_records() == []


def test_missing_column_message_is_unchanged():
    rows = [{"orgs": {"id": "1"}}]
    mapping = {"name": {"path": "orgs.Name"}, "id": {"path": "orgs.id"}}
    with pytest.raises(ValueError) as caught:
        validate_mapping_against_parsed_data(mapping, rows, "orgs", "orgs_organization_mapping.csv")
    assert str(caught.value) == (
        "Invalid mapping: these columns are referenced in 'orgs_organization_mapping.csv' "
        "for input 'orgs.csv' but do not exist in the input data: Name"
    )


def test_records_are_ordered_and_schema_is_swappable():
    records = collect().to_records(serialize=lambda d, run_id: (d.source_file, d.row_index, d.column))
    assert records == [
        (None, None, "name"),
        ("phones.csv", 3, "number"),
        ("phones.csv", 6, "number"),
        ("services.csv", None, "Email"),
        ("services.csv", None, "Fees"),
    ]


def test_provisional_record_shape():
    # Replace this test with T1's example record when BLU-57 lands.
    row4 = next(r for r in collect().to_records() if r["evidence"] == "N/A")
    assert row4 == {
        "schema_version": SCHEMA_VERSION,
        "run_id": "run-test",
        "code": "transform_failed",
        "severity": "error",
        "stage": "transform",
        "source": {"file": "phones.csv", "row": 4, "column": "number"},
        "target_path": None,
        "rule": "clean_phone",
        "evidence": "N/A",
        "mapping_file": "phones_phone_mapping.csv",
        "message": "Custom transform 'clean_phone' rejected the value: Expected 10 digits, got 0",
    }
