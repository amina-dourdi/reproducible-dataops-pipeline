"""Run real failure and recovery scenarios inside disposable Git worktrees."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

from streamlit_app.services.execution import append_history, operation_lock, run_streaming_command
from streamlit_app.services.project_state import PROJECT_ROOT, tool_path


def _validated_lab_paths(lab: dict) -> tuple[Path, Path]:
    """Validate that every mutable lab path resolves inside its disposable temp directory."""
    lab_id = str(lab.get("id", ""))
    if not re.fullmatch(r"[0-9a-f]{12}", lab_id):
        raise ValueError("Safety check rejected the Rollback Lab identifier.")
    allowed_root = (Path(tempfile.gettempdir()) / "dataops-studio-labs").resolve()
    lab_root = Path(lab.get("lab_root", "")).resolve()
    worktree = Path(lab.get("worktree", "")).resolve()
    expected_root = (allowed_root / lab_id).resolve()
    expected_worktree = expected_root / "workspace"
    if lab_root != expected_root or worktree != expected_worktree:
        raise ValueError("Safety check rejected paths outside this disposable Rollback Lab.")
    if not (worktree / ".git").is_file() or not (lab_root / "stable_monthly_reference.csv").is_file():
        raise ValueError("Safety check could not verify the registered worktree and stable reference.")
    database = Path(lab.get("database", "")).resolve()
    reference = Path(lab.get("reference", "")).resolve()
    try:
        database.relative_to(worktree)
        reference.relative_to(lab_root)
    except ValueError as exc:
        raise ValueError("Safety check rejected a database or reference outside the isolated lab.") from exc
    if reference != (lab_root / "stable_monthly_reference.csv").resolve():
        raise ValueError("Safety check rejected an unexpected stable-reference path.")
    return lab_root, worktree


def _digest(path: Path) -> str:
    """Calculate the file MD5 used by the project's DVC data pointers."""
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dvc_lock_output(worktree: Path, relative_path: str) -> str | None:
    """Find the recorded DVC output hash in the selected commit's lock file."""
    lock_path = worktree / "dvc.lock"
    if not lock_path.is_file():
        return None
    try:
        payload = yaml.safe_load(lock_path.read_text(encoding="utf-8")) or {}
        outputs = payload.get("stages", {}).get("monthly_export", {}).get("outs", [])
        match = next((item for item in outputs if item.get("path") == relative_path), None)
        return match.get("md5") if match else None
    except (OSError, yaml.YAMLError, AttributeError):
        return None


def prepare_lab(stable_commit: str, scenario: str) -> dict:
    """Create a detached worktree, restore its local DVC cache, and verify baselines."""
    if not stable_commit or any(character not in "0123456789abcdefABCDEF" for character in stable_commit) or len(stable_commit) < 7:
        raise ValueError("The stable reference must be a Git commit hash.")
    cache = PROJECT_ROOT / ".dvc" / "cache"
    if not cache.is_dir() or not any(cache.iterdir()):
        raise RuntimeError("The local DVC cache is empty. The isolated lab is disabled to avoid fetching data from Backblaze.")
    dvc = tool_path("dvc")
    if not dvc:
        raise RuntimeError("DVC is not installed in the active environment.")

    lab_id = uuid.uuid4().hex[:12]
    lab_root = Path(tempfile.gettempdir()) / "dataops-studio-labs" / lab_id
    worktree = lab_root / "workspace"
    lab_root.mkdir(parents=True, exist_ok=False)
    git = shutil.which("git") or "git"
    try:
        added = subprocess.run(
            [git, "worktree", "add", "--detach", str(worktree), stable_commit],
            cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        if added.returncode:
            raise RuntimeError(added.stderr.strip() or added.stdout.strip() or "Could not create an isolated Git worktree.")
        destination_cache = worktree / ".dvc" / "cache"
        destination_cache.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(cache, destination_cache, dirs_exist_ok=True)

        # Keep DVC's cache and state local to this disposable worktree. On Windows,
        # the default system cache can be shared under ProgramData and may be
        # inaccessible or unsafe to modify during an isolated rollback exercise.
        cache_config = subprocess.run(
            [dvc, "config", "--local", "cache.dir", str(destination_cache)],
            cwd=worktree, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30,
        )
        if cache_config.returncode:
            raise RuntimeError(
                cache_config.stderr.strip() or cache_config.stdout.strip()
                or "Could not configure the isolated DVC cache."
            )
        site_cache = subprocess.run(
            [dvc, "config", "--local", "core.site_cache_dir", str(lab_root / "dvc-site-cache")],
            cwd=worktree, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30,
        )
        if site_cache.returncode:
            raise RuntimeError(
                site_cache.stderr.strip() or site_cache.stdout.strip()
                or "Could not configure the isolated DVC site cache."
            )

        # Restore only from the copied local cache. This preflight never invokes dvc pull or contacts B2.
        checkout = subprocess.run(
            [dvc, "checkout"], cwd=worktree, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60,
        )
        if checkout.returncode:
            raise RuntimeError(checkout.stderr.strip() or checkout.stdout.strip() or "DVC checkout failed using the local cache.")

        raw = worktree / "data" / "raw" / "hour.csv"
        reference = worktree / "data" / "processed" / "monthly_rentals.csv"
        expected_raw = None
        pointer = worktree / "data" / "raw" / "hour.csv.dvc"
        if pointer.is_file():
            metadata = yaml.safe_load(pointer.read_text(encoding="utf-8")) or {}
            expected_raw = (metadata.get("outs") or [{}])[0].get("md5")
        expected_result = _dvc_lock_output(worktree, "data/processed/monthly_rentals.csv")
        if not raw.is_file() or (expected_raw and _digest(raw) != expected_raw):
            raise RuntimeError("The selected stable raw dataset is not available from the local DVC cache.")
        if not reference.is_file() or not expected_result or _digest(reference) != expected_result:
            raise RuntimeError("The stable monthly reference is not available or does not match this commit's dvc.lock in the local cache.")

        baseline_path = lab_root / "stable_monthly_reference.csv"
        shutil.copy2(reference, baseline_path)
        database = worktree / "database" / "dataops_studio_lab.duckdb"
        database.parent.mkdir(parents=True, exist_ok=True)
        return {
            "id": lab_id,
            "scenario": scenario,
            "stable_commit": stable_commit,
            "lab_root": str(lab_root),
            "worktree": str(worktree),
            "database": str(database),
            "reference": str(baseline_path),
            "raw_hash": expected_raw,
            "monthly_hash": expected_result,
            "status": "prepared",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "evidence": [],
        }
    except Exception:
        try:
            if worktree.exists():
                subprocess.run([git, "worktree", "remove", "--force", str(worktree)], cwd=PROJECT_ROOT, capture_output=True, timeout=60)
        finally:
            shutil.rmtree(lab_root, ignore_errors=True)
        raise


def inject_data_error(lab: dict) -> dict:
    """Corrupt one row only in the disposable worktree's DVC-managed CSV."""
    _, worktree = _validated_lab_paths(lab)
    raw = worktree / "data" / "raw" / "hour.csv"
    frame = pd.read_csv(raw)
    required = {"instant", "dteday", "hr", "casual", "registered", "cnt"}
    if not required.issubset(frame.columns) or frame.empty:
        raise RuntimeError("The isolated raw dataset is missing required columns or has no rows.")
    before = frame.iloc[0][["instant", "dteday", "hr", "casual", "registered", "cnt"]].to_dict()
    frame.loc[0, "cnt"] = int(frame.loc[0, "cnt"]) + 999
    after = frame.iloc[0][["instant", "dteday", "hr", "casual", "registered", "cnt"]].to_dict()
    frame.to_csv(raw, index=False)
    lab["status"] = "data_error_injected"
    lab["injected_row_before"] = {key: str(value) for key, value in before.items()}
    lab["injected_row_after"] = {key: str(value) for key, value in after.items()}
    return lab


def inject_sql_error(lab: dict) -> dict:
    """Change only the disposable worktree's monthly aggregation formula."""
    _, worktree = _validated_lab_paths(lab)
    model = worktree / "dbt_project" / "models" / "marts" / "mart_monthly_rentals.sql"
    content = model.read_text(encoding="utf-8")
    marker = "sum(total_rentals) monthly_rentals"
    if content.count(marker) != 1:
        raise RuntimeError("The expected monthly formula was not found exactly once; no SQL file was changed.")
    model.write_text(content.replace(marker, "sum(total_rentals) + 1 monthly_rentals", 1), encoding="utf-8", newline="\n")
    lab["status"] = "sql_error_injected"
    lab["sql_change"] = "Added 1 to each monthly rental total in the isolated copy."
    return lab


def run_lab_pipeline(lab: dict, on_line: Callable[[str], None] | None = None) -> dict:
    """Execute the existing orchestrator inside the isolated worktree and capture real output."""
    _, worktree = _validated_lab_paths(lab)
    database = Path(lab["database"])
    env = os.environ.copy()
    env["DUCKDB_PATH"] = str(database)
    env["DBT_DUCKDB_PATH"] = str(database)
    env["PYTHONUNBUFFERED"] = "1"
    command = [sys.executable, "-u", "scripts/run_pipeline.py", "--input", "data/raw/hour.csv", "--db", str(database)]
    started = datetime.now(timezone.utc)
    start_time = __import__("time").monotonic()
    with operation_lock():
        returncode, output = run_streaming_command(command, worktree, env, on_line)
    record = {
        "id": f"{lab['id']}-run-{len(lab.get('evidence', [])) + 1}",
        "kind": f"rollback_lab_{lab['scenario']}",
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(__import__("time").monotonic() - start_time, 2),
        "status": "success" if returncode == 0 else "failed",
        "returncode": returncode,
        "commit": lab["stable_commit"],
        "data_hash": lab["raw_hash"],
        "database": str(database),
        "error_summary": None if returncode == 0 else next((line for line in reversed(output.splitlines()) if "failed" in line.lower() or "violated" in line.lower()), "The isolated pipeline exited with a non-zero code."),
    }
    lab.setdefault("evidence", []).append({"action": "run_pipeline", "record": record, "output": output})
    lab["pipeline_returncode"] = returncode
    lab["pipeline_output"] = output
    lab["status"] = "pipeline_succeeded" if returncode == 0 else "pipeline_failed"
    append_history(record)

    if returncode == 0 and lab["scenario"] == "sql":
        export_result = _export_and_compare(lab)
        lab["regression"] = export_result
        lab["status"] = "regression_detected" if not export_result["matches_reference"] else "no_regression_detected"
    return lab


def _export_and_compare(lab: dict) -> dict:
    """Export the generated monthly mart in the lab and compare it with the stable CSV."""
    _, worktree = _validated_lab_paths(lab)
    database = Path(lab["database"])
    output_path = worktree / "data" / "processed" / "monthly_rentals.csv"
    command = [sys.executable, "scripts/export_monthly_rentals.py", "--db", str(database)]
    completed = subprocess.run(command, cwd=worktree, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    if completed.returncode:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "Could not export the isolated monthly result.")
    actual = pd.read_csv(output_path)
    expected = pd.read_csv(lab["reference"])
    matches = actual.equals(expected)
    record = {
        "id": f"{lab['id']}-comparison",
        "kind": "rollback_lab_comparison",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": 0,
        "status": "success" if not matches else "failed_to_detect_regression",
        "commit": lab["stable_commit"],
        "data_hash": lab["raw_hash"],
        "database": str(database),
        "comparison": {"matches_reference": matches, "expected_rows": len(expected), "actual_rows": len(actual)},
    }
    append_history(record)
    return {"matches_reference": matches, "expected_rows": len(expected), "actual_rows": len(actual), "actual_path": str(output_path), "message": completed.stdout.strip()}


def rollback_lab(lab: dict, confirmed: bool, on_line: Callable[[str], None] | None = None) -> dict:
    """Call the rollback script only after confirmation and isolated-path verification."""
    if not confirmed:
        raise PermissionError("Explicit in-app rollback confirmation is required.")
    if lab.get("status") not in {"pipeline_failed", "regression_detected", "no_regression_detected", "pipeline_succeeded"}:
        raise RuntimeError("Run the isolated failure scenario before requesting rollback.")
    _, worktree = _validated_lab_paths(lab)
    rollback_source = (PROJECT_ROOT / "scripts" / "rollback.py").resolve()
    rollback_target = (worktree / "scripts" / "rollback.py").resolve()
    try:
        rollback_source.relative_to(PROJECT_ROOT.resolve())
        rollback_target.relative_to(worktree.resolve())
    except ValueError as exc:
        raise ValueError("Safety check rejected the rollback script path.") from exc
    # The lab is checked out at its stable commit, whose rollback.py may predate
    # the guarded DVC force option. Stage the currently running project's script
    # into this isolated worktree so its CLI matches the arguments below.
    shutil.copy2(rollback_source, rollback_target)
    cli_check = subprocess.run(
        [sys.executable, str(rollback_target), "--help"], cwd=worktree,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    if cli_check.returncode or "--lab-force-dvc" not in cli_check.stdout:
        raise RuntimeError("The isolated rollback script does not support the guarded DVC restore option.")
    database = Path(lab["database"])
    env = os.environ.copy()
    env["DUCKDB_PATH"] = str(database)
    env["DBT_DUCKDB_PATH"] = str(database)
    env["PYTHONUNBUFFERED"] = "1"
    command = [
        sys.executable, "-u", "scripts/rollback.py", "--target-commit", lab["stable_commit"],
        "--yes", "--force", "--lab-force-dvc",
    ]
    started = datetime.now(timezone.utc)
    start_time = __import__("time").monotonic()
    with operation_lock():
        returncode, output = run_streaming_command(command, worktree, env, on_line)
    record = {
        "id": f"{lab['id']}-rollback",
        "kind": f"rollback_lab_{lab['scenario']}_recovery",
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(__import__("time").monotonic() - start_time, 2),
        "status": "success" if returncode == 0 else "failed",
        "returncode": returncode,
        "commit": lab["stable_commit"],
        "data_hash": lab["raw_hash"],
        "database": str(database),
        "error_summary": None if returncode == 0 else next((line for line in reversed(output.splitlines()) if "failed" in line.lower() or "error" in line.lower()), "Rollback exited with a non-zero code."),
    }
    lab.setdefault("evidence", []).append({"action": "rollback", "record": record, "output": output})
    lab["rollback_output"] = output
    lab["rollback_returncode"] = returncode
    append_history(record)
    if returncode:
        lab["status"] = "rollback_failed"
        return lab

    comparison = _export_and_compare(lab)
    lab["recovery_comparison"] = comparison
    lab["status"] = "recovered_and_reproduced" if comparison["matches_reference"] else "recovery_mismatch"
    return lab


def cleanup_lab(lab: dict) -> None:
    """Remove only the application's disposable temp worktree and its registered Git metadata."""
    lab_root, worktree = _validated_lab_paths(lab)
    git = shutil.which("git") or "git"
    removed = subprocess.run(
        [git, "worktree", "remove", "--force", str(worktree)], cwd=PROJECT_ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    if removed.returncode:
        raise RuntimeError(removed.stderr.strip() or "Git could not remove the isolated worktree.")
    shutil.rmtree(lab_root)

