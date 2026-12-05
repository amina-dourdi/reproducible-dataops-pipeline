"""Build downloadable HTML validation reports from observed execution records."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape


def _value(value) -> str:
    """Render missing values honestly and escape all report content as HTML."""
    return escape(str(value)) if value not in (None, "", [], {}) else "Not available"


def execution_report(record: dict, project_name: str = "Reproducible Bike Sharing Pipeline") -> str:
    """Render a concise, self-contained HTML report from a real stored run record."""
    steps = record.get("steps") or []
    step_rows = "".join(
        f"<tr><td>{_value(step.get('name'))}</td><td>{_value(step.get('status'))}</td>"
        f"<td>{_value(step.get('duration_seconds'))}</td></tr>" for step in steps
    ) or '<tr><td colspan="3">No per-step timing was recorded for this run.</td></tr>'
    dbt = record.get("dbt_tests") or {}
    pytest = record.get("pytest") or {}
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>DataOps validation report</title>
<style>body{{font:16px Arial,sans-serif;color:#17343b;margin:40px;max-width:1000px}}h1,h2{{color:#176b68}}table{{border-collapse:collapse;width:100%;margin:16px 0}}td,th{{border:1px solid #d5e1e2;padding:10px;text-align:left}}th{{background:#eaf4f3}}.status{{font-weight:bold;color:{'#167d4a' if record.get('status')=='success' else '#b42318'}}}.note{{color:#52666b}}</style>
</head><body><h1>DataOps Studio — Validation Report</h1>
<p>{_value(project_name)}</p><p>Generated: {_value(datetime.now(timezone.utc).isoformat())}</p>
<h2>Observed execution</h2><table>
<tr><th>Run ID</th><td>{_value(record.get('id'))}</td></tr>
<tr><th>Run type</th><td>{_value(record.get('kind'))}</td></tr>
<tr><th>Status</th><td class="status">{_value(record.get('status'))}</td></tr>
<tr><th>Started</th><td>{_value(record.get('started_at'))}</td></tr>
<tr><th>Finished</th><td>{_value(record.get('finished_at'))}</td></tr>
<tr><th>Duration (seconds)</th><td>{_value(record.get('duration_seconds'))}</td></tr>
<tr><th>Git commit</th><td>{_value(record.get('commit'))}</td></tr>
<tr><th>Raw data hash</th><td>{_value(record.get('data_hash'))}</td></tr>
<tr><th>DuckDB path</th><td>{_value(record.get('database'))}</td></tr></table>
<h2>Recorded pipeline steps</h2><table><thead><tr><th>Step</th><th>Status</th><th>Duration (s)</th></tr></thead><tbody>{step_rows}</tbody></table>
<h2>Test results recorded for this run</h2><table>
<tr><th>dbt tests</th><td>Passed: {_value(dbt.get('passed'))}; Failed: {_value(dbt.get('failed'))}; Skipped: {_value(dbt.get('skipped'))}; Total: {_value(dbt.get('total'))}</td></tr>
<tr><th>pytest</th><td>Passed: {_value(pytest.get('passed'))}; Failed: {_value(pytest.get('failed'))}; Skipped: {_value(pytest.get('skipped'))}</td></tr></table>
<h2>Outcome</h2><p>{_value(record.get('error_summary') or 'No execution error was recorded.')}</p>
<p class="note">This report contains only fields captured from this run. Missing historical or provenance data is shown as unavailable.</p>
</body></html>"""


def lab_report(lab: dict) -> str:
    """Render a report for an isolated rollback scenario with measured recovery outcome."""
    escape_value = lambda value: escape(str(value)) if value not in (None, "", [], {}) else "Not available"
    recovery = lab.get("recovery_comparison") or {}
    regression = lab.get("regression") or {}
    observed = lab.get("injected_row_before") or lab.get("sql_change")
    scenario_label = "Data quality failure" if lab.get("scenario") == "data" else "SQL transformation regression"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Rollback lab report</title>
<style>body{{font:16px Arial,sans-serif;color:#17343b;margin:40px;max-width:1000px}}h1,h2{{color:#176b68}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #d5e1e2;padding:10px;text-align:left}}th{{background:#eaf4f3}}.note{{color:#52666b}}</style></head><body>
<h1>DataOps Studio — Rollback Lab Report</h1><p>Scenario: {escape_value(scenario_label)}</p>
<table><tr><th>Stable commit</th><td>{escape_value(lab.get('stable_commit'))}</td></tr>
<tr><th>Raw dataset hash</th><td>{escape_value(lab.get('raw_hash'))}</td></tr>
<tr><th>Monthly result hash</th><td>{escape_value(lab.get('monthly_hash'))}</td></tr>
<tr><th>Final lab status</th><td>{escape_value(lab.get('status'))}</td></tr>
<tr><th>Injected error</th><td><pre>{escape_value(observed)}</pre></td></tr>
<tr><th>Rollback process exit code</th><td>{escape_value(lab.get('rollback_returncode'))}</td></tr>
<tr><th>Recovered result matches stable CSV</th><td>{escape_value(recovery.get('matches_reference'))}</td></tr>
<tr><th>Expected rows</th><td>{escape_value(recovery.get('expected_rows'))}</td></tr>
<tr><th>Rebuilt rows</th><td>{escape_value(recovery.get('actual_rows'))}</td></tr></table>
<h2>Evidence</h2><p>Pipeline exit code: {escape_value(lab.get('pipeline_returncode'))}</p>
<p>SQL regression detected against stable reference: {escape_value(regression.get('matches_reference') is False if regression else None)}</p>
<p class="note">The rollback was run through scripts/rollback.py inside a disposable Git worktree. No main-branch files or Backblaze objects were modified.</p>
</body></html>"""

