"""The external diagnostic record shape: the one swappable part.

PROVISIONAL until BLU-57 (T1) records the agreed schema. Checks never build
records; they emit ``Diagnostic`` objects and this module turns them into
dicts. To adopt T1, replace ``SCHEMA_VERSION`` and ``to_record`` here, or pass
another ``serialize`` function to ``DiagnosticsCollector.to_records``.

Open questions for T1, answered provisionally here:
- Rows are 1-based data rows, header excluded (``phones.csv`` row 4 is the
  fourth data row, CSV line 5).
- Unknown coordinates or evidence are ``null``; no reason field yet.
- No record reference: checks do not know output record IDs yet.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .diagnostics import Diagnostic

SCHEMA_VERSION = "provisional-0"


def to_record(d: Diagnostic, run_id: str) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "code": d.code,
        "severity": d.severity,
        "stage": d.stage,
        "source": {
            "file": d.source_file,
            "row": None if d.row_index is None else d.row_index + 1,
            "column": d.column,
        },
        "target_path": d.target_path,
        "rule": d.rule,
        "evidence": d.evidence,
        "mapping_file": d.mapping_file,
        "message": d.message,
    }
