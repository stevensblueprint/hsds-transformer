# Diagnostics stand-in fixture (BLU-59)

STAND-IN ONLY. This is not the BLU-58 (T2) synthetic fixture. Replace it, and
the expectations in `tests/test_diagnostics.py`, when Ariel's reviewed fixture
lands. All data is invented.

Five seeded defects, each one caught by a check that already exists:

| # | File | Row | Column | Defect | Check |
|---|------|-----|--------|--------|-------|
| 1 | `organizations_organization_mapping.csv` | – | `name` | transform `titlecase` is not registered | `validate_mapping_transforms` |
| 2 | `services.csv` (via mapping) | – | `Fees` | mapped column is missing | `validate_mapping_against_parsed_data` |
| 3 | `services.csv` (via mapping) | – | `Email` | mapped column is missing | `validate_mapping_against_parsed_data` |
| 4 | `phones.csv` | 4 | `number` | `N/A` is not a phone number | `clean_phone` transform |
| 5 | `phones.csv` | 7 | `number` | `555-0199` has 7 digits | `clean_phone` transform |

Rows are 1-based data rows, header excluded (provisional, see `src/lib/transform/diagnostic_schema.py`).

Defects 4 and 5 are found only because `phones_phone_mapping.csv` declares the
sample `clean_phone` transform. No built-in check rejects `N/A` today.

## See the records

```bash
uv run --locked --extra api python -c "
import json; from pathlib import Path
from src.lib.transform.collections import build_collections
from src.lib.transform.custom_transform.transforms_loader import TransformsRegistry
from src.lib.transform.diagnostics import DiagnosticsCollector, DiagnosticError
c = DiagnosticsCollector(run_id='demo')
reg = TransformsRegistry(Path('src/lib/transform/custom_transform/custom_transforms.py'))
try: build_collections('tests/fixtures/diagnostics_standin', reg, diagnostics=c)
except DiagnosticError as e: print(e)
print(json.dumps(c.to_records(), indent=2))"
```
