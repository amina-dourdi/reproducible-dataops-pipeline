"""Focused tests for DataOps Studio's safe report and isolated-lab helpers."""

from pathlib import Path
import shutil
import tempfile
import uuid

import pytest

from streamlit_app.services.reports import execution_report
from streamlit_app.services.rollback_lab import cleanup_lab, inject_sql_error, rollback_lab


def _test_lab() -> tuple[dict, Path]:
    """Build a minimal fixture using the same disposable path shape as the real lab."""
    lab_id = uuid.uuid4().hex[:12]
    lab_root = Path(tempfile.gettempdir()) / "dataops-studio-labs" / lab_id
    worktree = lab_root / "workspace"
    worktree.mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: test-fixture", encoding="utf-8")
    reference = lab_root / "stable_monthly_reference.csv"
    reference.write_text("rental_month,rentals_2011\n1,1\n", encoding="utf-8")
    database = worktree / "database" / "lab.duckdb"
    state = {
        "id": lab_id,
        "lab_root": str(lab_root),
        "worktree": str(worktree),
        "reference": str(reference),
        "database": str(database),
    }
    return state, lab_root


def test_execution_report_escapes_untrusted_text():
    report = execution_report({"id": "x", "status": "success", "error_summary": "<script>alert(1)</script>"})
    assert "<script>" not in report
    assert "&lt;script&gt;" in report


def test_sql_error_injection_only_changes_isolated_model():
    state, lab_root = _test_lab()
    worktree = Path(state["worktree"])
    model = worktree / "dbt_project" / "models" / "marts" / "mart_monthly_rentals.sql"
    try:
        model.parent.mkdir(parents=True)
        model.write_text("select sum(total_rentals) monthly_rentals from source", encoding="utf-8")
        state.update({"status": "prepared", "scenario": "sql"})

        result = inject_sql_error(state)

        assert "sum(total_rentals) + 1 monthly_rentals" in model.read_text(encoding="utf-8")
        assert result["status"] == "sql_error_injected"
        assert result["sql_change"]
    finally:
        shutil.rmtree(lab_root, ignore_errors=True)


def test_sql_error_injection_refuses_unexpected_model_content():
    state, lab_root = _test_lab()
    worktree = Path(state["worktree"])
    model = worktree / "dbt_project" / "models" / "marts" / "mart_monthly_rentals.sql"
    try:
        model.parent.mkdir(parents=True)
        original = "select sum(cnt) as monthly_total"
        model.write_text(original, encoding="utf-8")

        with pytest.raises(RuntimeError, match="not found exactly once"):
            state.update({"scenario": "sql"})
            inject_sql_error(state)
        assert model.read_text(encoding="utf-8") == original
    finally:
        shutil.rmtree(lab_root, ignore_errors=True)


def test_rollback_requires_explicit_confirmation():
    with pytest.raises(PermissionError, match="confirmation"):
        rollback_lab({"status": "pipeline_failed"}, confirmed=False)


def test_cleanup_rejects_a_non_lab_path(tmp_path):
    with pytest.raises(ValueError, match="Safety check"):
        cleanup_lab({"lab_root": str(tmp_path), "worktree": str(tmp_path / "workspace")})

