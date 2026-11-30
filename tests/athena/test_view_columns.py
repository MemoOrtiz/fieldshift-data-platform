"""The API rejects rows from another publication using the data_version column of each view it reads."""
from pathlib import Path

import pytest

VIEWS = Path(__file__).resolve().parents[2] / "athena" / "views"
# Views read by the API (backend main, 901bf6d). v_cell_month and v_cell_climate_summary are not used by it.
API_VIEWS = [
    "v_cell_daily", "v_cell_indicators", "v_cell_profile", "v_cell_soil",
    "v_cell_terrain", "v_cell_year", "v_cells", "v_sources",
]


@pytest.mark.parametrize("view", API_VIEWS)
def test_api_view_returns_data_version(view):
    sql = (VIEWS / f"{view}.sql").read_text(encoding="utf-8")
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    final_select = code[code.rindex("SELECT"):code.rindex("FROM")]
    columns = [c.strip().split(".")[-1] for c in final_select.removeprefix("SELECT").split(",")]
    assert "data_version" in columns
