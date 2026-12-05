"""Focused tests for DataOps Studio's safe report and isolated-lab helpers."""

from pathlib import Path
import shutil
import uuid

import pytest

from streamlit_app.services.reports import execution_report
from streamlit_app.services.rollback_lab import cleanup_lab, inject_sql_error, rollback_lab


def test_execution_report_escapes_untrusted_text():
    report = execution_report({"id": "x", "status": "success", "error_summary": "<script>alert(1)</script>"})
    assert "<script>" not in report
    assert "&lt;script&gt;" in report


def test_sql_error_injection_only_changes_isolated_model():
    worktree = Path(__file__).parent / f".studio-test-{uuid.uuid4().hex[:8]}"
    model = worktree / "dbt_project" / "models" / "marts" / "mart_monthly_rentals.sql"
    try:
        model.parent.mkdir(parents=True)
        model.write_text("select sum(total_rentals) monthly_rentals from source", encoding="utf-8")
        state = {"worktree": str(worktree), "status": "prepared", "scenario": "sql"}

        result = inject_sql_error(state)

        assert "sum(total_rentals) + 1 monthly_rentals" in model.read_text(encoding="utf-8")
        assert result["status"] == "sql_error_injected"
        assert result["sql_change"]
    finally:
        shutil.rmtree(worktree, ignore_errors=True)


def test_sql_error_injection_refuses_unexpected_model_content():
    worktree = Path(__file__).parent / f".studio-test-{uuid.uuid4().hex[:8]}"
    model = worktree / "dbt_project" / "models" / "marts" / "mart_monthly_rentals.sql"
    try:
        model.parent.mkdir(parents=True)
        original = "select sum(cnt) as monthly_total"
        model.write_text(original, encoding="utf-8")

        with pytest.raises(RuntimeError, match="not found exactly once"):
            inject_sql_error({"worktree": str(worktree), "scenario": "sql"})
        assert model.read_text(encoding="utf-8") == original
    finally:
        shutil.rmtree(worktree, ignore_errors=True)


def test_rollback_requires_explicit_confirmation():
    with pytest.raises(PermissionError, match="confirmation"):
        rollback_lab({"status": "pipeline_failed"}, confirmed=False)


def test_cleanup_rejects_a_non_lab_path(tmp_path):
    with pytest.raises(ValueError, match="Safety check"):
        cleanup_lab({"lab_root": str(tmp_path), "worktree": str(tmp_path / "workspace")})

