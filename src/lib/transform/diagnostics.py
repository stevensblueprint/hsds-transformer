"""Structured validation findings for one transform run.

Checks raise errors that carry ``Diagnostic`` records next to their usual
message. Without a collector a run fails fast exactly as before; with one,
``build_collections`` records every finding, keeps going, then fails once.

The external record shape lives only in ``diagnostic_schema`` (provisional
until BLU-57 agrees it), so the schema can be swapped without touching checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from uuid import uuid4

from . import diagnostic_schema


@dataclass(frozen=True)
class Diagnostic:
    """One finding, in internal terms. ``None`` means the check cannot know it."""

    code: str
    message: str
    stage: str
    source_file: str | None = None
    row_index: int | None = None  # 0-based data row, header excluded
    column: str | None = None
    target_path: str | None = None
    rule: str | None = None
    evidence: Any = None  # the literal source value, never a cleaned one
    mapping_file: str | None = None
    severity: str = "error"


class DiagnosticError(ValueError):
    """A ValueError whose message is unchanged but which also carries findings."""

    def __init__(self, message: str, diagnostics: list[Diagnostic]):
        super().__init__(message)
        self.diagnostics = list(diagnostics)


class DiagnosticsCollector:
    """Findings for one run. Pass a new one per run, like ``log=``; never share it."""

    def __init__(self, run_id: str | None = None):
        self.run_id = run_id or str(uuid4())
        self.diagnostics: list[Diagnostic] = []

    def __len__(self) -> int:
        return len(self.diagnostics)

    def capture(self, error: BaseException) -> None:
        self.diagnostics.extend(getattr(error, "diagnostics", ()))

    def to_records(
        self, serialize: Callable[[Diagnostic, str], dict] | None = None
    ) -> list[dict]:
        """Serialized records in a stable order (file discovery order varies by OS)."""
        serialize = serialize or diagnostic_schema.to_record
        return [serialize(d, self.run_id) for d in sorted(self.diagnostics, key=_order)]


def column_of(path: Any) -> str | None:
    """'phones.number' -> 'number'; a multi-field path list keeps the mapping's ';' form."""
    if isinstance(path, str):
        return path.split(".", 1)[-1]
    if isinstance(path, list):
        return ";".join(p.split(".", 1)[-1] for p in path if isinstance(p, str))
    return None


def _order(d: Diagnostic) -> tuple:
    row = -1 if d.row_index is None else d.row_index
    return (d.source_file or "", row, d.column or "", d.code, d.message)
