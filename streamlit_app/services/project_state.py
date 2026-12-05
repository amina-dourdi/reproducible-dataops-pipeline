"""Read actual Git, DVC, dbt, DuckDB, validation, and GitHub Actions state."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import yaml
from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _command(*args: str, timeout: int = 12) -> dict[str, Any]:
    """Run a read-only project command and retain its real exit status and output."""
    try:
        result = subprocess.run(
            list(args), cwd=PROJECT_ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
        return {
            "available": True,
            "returncode": result.returncode,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "returncode": None, "stdout": "", "stderr": str(exc)}


def tool_path(name: str) -> str | None:
    """Resolve a project virtual-environment executable before falling back to PATH."""
    suffix = ".exe" if os.name == "nt" else ""
    local = PROJECT_ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin") / f"{name}{suffix}"
    return str(local) if local.is_file() else shutil.which(name)


def configured_database() -> Path:
    """Return the same DuckDB path default used by the existing pipeline scripts."""
    values = dotenv_values(PROJECT_ROOT / ".env")
    configured = os.environ.get("DUCKDB_PATH") or values.get("DUCKDB_PATH") or "database/bike_sharing.duckdb"
    path = Path(str(configured))
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def database_candidates() -> list[Path]:
    """List DuckDB files physically present in the project's database directory."""
    directory = PROJECT_ROOT / "database"
    return sorted(directory.glob("*.duckdb"), key=lambda item: (item != configured_database(), item.name)) if directory.exists() else []


def git_state() -> dict[str, Any]:
    """Read current branch, HEAD, local changes, recent commits, and tags from Git."""
    branch = _command("git", "branch", "--show-current")
    head = _command("git", "show", "-s", "--format=%H%x09%s%x09%cI", "HEAD")
    status = _command("git", "status", "--short", "--branch")
    recent = _command("git", "log", "-n", "12", "--format=%H%x09%h%x09%s%x09%cI")
    tags = _command("git", "tag", "--list", "--sort=-creatordate")
    commit = None
    if head["available"] and head["returncode"] == 0 and head["stdout"]:
        parts = head["stdout"].split("\t", 2)
        if len(parts) == 3:
            commit = {"sha": parts[0], "subject": parts[1], "date": parts[2]}
    commits = []
    if recent["available"] and recent["returncode"] == 0:
        for line in recent["stdout"].splitlines():
            parts = line.split("\t", 3)
            if len(parts) == 4:
                commits.append({"sha": parts[0], "short_sha": parts[1], "subject": parts[2], "date": parts[3]})
    dirty = []
    if status["available"] and status["returncode"] == 0:
        dirty = status["stdout"].splitlines()[1:]
    return {
        "branch": branch["stdout"] if branch["available"] and branch["returncode"] == 0 else None,
        "commit": commit,
        "status_text": status["stdout"] if status["available"] else None,
        "dirty": dirty,
        "recent_commits": commits,
        "tags": tags["stdout"].splitlines() if tags["available"] and tags["returncode"] == 0 and tags["stdout"] else [],
    }


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, dict) else {}


def dvc_metadata_state() -> dict[str, Any]:
    """Read tracked DVC pointers and lock metadata without starting the DVC CLI."""
    pointer_path = PROJECT_ROOT / "data" / "raw" / "hour.csv.dvc"
    pointer = _load_yaml(pointer_path)
    raw_out = (pointer.get("outs") or [{}])[0]
    lock = _load_yaml(PROJECT_ROOT / "dvc.lock")
    stage = (lock.get("stages") or {}).get("monthly_export") or {}
    outputs = stage.get("outs") or []
    monthly = next((item for item in outputs if item.get("path") == "data/processed/monthly_rentals.csv"), {})
    tracked = []
    for item in sorted(PROJECT_ROOT.glob("**/*.dvc")):
        if ".git" not in item.parts and ".venv" not in item.parts and ".dvc" not in item.parts:
            tracked.append(item.relative_to(PROJECT_ROOT).as_posix())
    if monthly:
        tracked.append("data/processed/monthly_rentals.csv (dvc.yaml stage output)")

    return {
        "raw_file": "data/raw/hour.csv",
        "raw_exists": (PROJECT_ROOT / "data/raw/hour.csv").is_file(),
        "raw_hash": raw_out.get("md5"),
        "monthly_hash": monthly.get("md5"),
        "monthly_size": monthly.get("size"),
        "tracked_files": tracked,
        "stage_command": stage.get("cmd"),
        "stage_deps": [item.get("path") for item in stage.get("deps", [])],
        "local_status": None,
        "local_status_json": None,
        "remote_status": None,
    }


def dvc_state(check_remote: bool = False) -> dict[str, Any]:
    """Read DVC pointers and run a local or remote DVC check only when requested."""
    state = dvc_metadata_state()
    dvc = tool_path("dvc")
    local_status: dict[str, Any] = {"available": False, "stdout": "DVC executable not found", "returncode": None}
    remote_status: dict[str, Any] | None = None
    if dvc:
        local_status = _command(dvc, "status", "--json", timeout=30)
        if check_remote:
            remote_status = _command(dvc, "status", "--remote", "b2", "--json", timeout=45)
    status_json = None
    if local_status.get("stdout"):
        try:
            status_json = json.loads(local_status["stdout"])
        except (json.JSONDecodeError, TypeError):
            pass
    state.update({"local_status": local_status, "local_status_json": status_json, "remote_status": remote_status})
    return state


def dbt_state() -> dict[str, Any]:
    """Read dbt's generated manifest and run-results artifacts without inventing status."""
    target = PROJECT_ROOT / "dbt_project" / "target"
    manifest_path = target / "manifest.json"
    results_path = target / "run_results.json"
    manifest: dict[str, Any] = {}
    results: dict[str, Any] = {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    try:
        results = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass

    models = []
    for node in manifest.get("nodes", {}).values():
        if node.get("resource_type") == "model":
            models.append({
                "name": node.get("name"),
                "unique_id": node.get("unique_id"),
                "materialized": node.get("config", {}).get("materialized", "unknown"),
                "depends_on": node.get("depends_on", {}).get("nodes", []),
                "database": node.get("database"),
                "schema": node.get("schema"),
                "alias": node.get("alias"),
            })
    models.sort(key=lambda item: item["name"] or "")
    test_results = []
    for result in results.get("results", []):
        unique_id = result.get("unique_id", "")
        if unique_id.startswith("test."):
            test_results.append({
                "name": unique_id.rsplit(".", 1)[-1],
                "status": result.get("status", "unknown"),
                "execution_time": result.get("execution_time"),
                "message": result.get("message"),
            })
    meta = manifest.get("metadata", {})
    generated = results.get("metadata", {}).get("generated_at") or meta.get("generated_at")
    if generated:
        try:
            artifact_time = datetime.fromisoformat(generated.replace("Z", "+00:00")).timestamp()
            fresh = artifact_time >= max(manifest_path.stat().st_mtime, results_path.stat().st_mtime)
        except (OSError, ValueError):
            fresh = False
    else:
        fresh = False
    return {
        "manifest_available": bool(manifest),
        "results_available": bool(results),
        "generated_at": generated,
        "artifacts_fresh": fresh,
        "dbt_version": meta.get("dbt_version"),
        "project_name": meta.get("project_name"),
        "models": models,
        "tests": test_results,
    }


def duckdb_state(database: Path, include_row_counts: bool = True) -> dict[str, Any]:
    """Inspect DuckDB objects read-only; row counts can be skipped for a fast overview."""
    info: dict[str, Any] = {"path": str(database), "exists": database.is_file(), "size": None, "objects": [], "error": None}
    if not info["exists"]:
        return info
    info["size"] = database.stat().st_size
    try:
        with duckdb.connect(str(database), read_only=True) as connection:
            objects = connection.execute(
                "SELECT table_schema, table_name, table_type FROM information_schema.tables "
                "WHERE table_schema NOT IN ('information_schema', 'pg_catalog') "
                "ORDER BY table_schema, table_name"
            ).fetchall()
            for schema, name, object_type in objects:
                qualified = '"' + str(schema).replace('"', '""') + '"."' + str(name).replace('"', '""') + '"'
                row_count = None
                if include_row_counts:
                    try:
                        row_count = connection.execute(f"SELECT COUNT(*) FROM {qualified}").fetchone()[0]
                    except duckdb.Error:
                        row_count = None
                info["objects"].append({"schema": schema, "name": name, "type": object_type, "rows": row_count})
    except (duckdb.Error, OSError) as exc:
        info["error"] = str(exc)
    return info


def dataset_quality() -> dict[str, Any]:
    """Run the project's existing Python validators against the local raw CSV."""
    source = PROJECT_ROOT / "data" / "raw" / "hour.csv"
    if not source.is_file():
        return {"available": False, "error": "data/raw/hour.csv is not present locally", "checks": []}
    try:
        from ingestion.validate_schema import (
            validate_business_rule,
            validate_column_ranges,
            validate_no_nulls,
            validate_required_columns,
        )

        frame = pd.read_csv(source)
        validators = [
            ("Required columns", validate_required_columns),
            ("Critical null values", validate_no_nulls),
            ("Allowed ranges and non-negative counts", validate_column_ranges),
            ("cnt = casual + registered", validate_business_rule),
        ]
        checks = []
        for label, validator in validators:
            passed, messages = validator(frame)
            checks.append({"name": label, "passed": bool(passed), "details": messages})
        duplicate_count = None
        if {"dteday", "hr"}.issubset(frame.columns):
            duplicate_count = int(frame.duplicated(subset=["dteday", "hr"]).sum())
        return {"available": True, "rows": len(frame), "columns": len(frame.columns), "checks": checks, "duplicate_date_hour": duplicate_count}
    except Exception as exc:  # surface a real diagnostic failure in the UI
        return {"available": False, "error": str(exc), "checks": []}


def github_state() -> dict[str, Any]:
    """Query GitHub Actions; use a local token for private repositories without displaying it."""
    try:
        from dotenv import load_dotenv
        load_dotenv(PROJECT_ROOT / ".env")
    except ImportError:
        pass

    remote = _command("git", "remote", "get-url", "origin")
    if remote["returncode"] != 0 or not remote["stdout"]:
        return {"available": False, "error": "Git origin is not configured"}
    match = re.search(r"github\.com[:/]([^/]+)/([^/.]+?)(?:\.git)?$", remote["stdout"].strip())
    if not match:
        return {"available": False, "error": "Origin is not a GitHub repository"}
    owner, repo = match.group(1), match.group(2)
    urls = [
        f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/ci.yml/runs?per_page=20",
        f"https://api.github.com/repos/{owner}/{repo}/actions/runs?per_page=20",
    ]
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "DataOps-Studio"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    last_error: str = "Unknown GitHub API error"
    payload = None
    for url in urls:
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and not token:
                last_error = "HTTP 404: dépôt privé ou workflow CI introuvable sans GH_TOKEN. Utilise la version stable locale."
            else:
                last_error = f"HTTP {exc.code}: {exc.reason}"
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)

    if payload is None:
        return {"available": False, "repo": f"{owner}/{repo}", "error": last_error}

    runs = payload.get("workflow_runs", [])
    normalized = [{
        "id": run.get("id"),
        "name": run.get("name"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "branch": run.get("head_branch"),
        "sha": run.get("head_sha"),
        "created_at": run.get("created_at"),
        "updated_at": run.get("updated_at"),
        "html_url": run.get("html_url"),
        "event": run.get("event"),
    } for run in runs]
    successful = next((run for run in normalized if run.get("conclusion") == "success" and run.get("branch") == "main"), None)
    latest = normalized[0] if normalized else None
    return {"available": True, "repo": f"{owner}/{repo}", "runs": normalized, "latest": latest, "latest_success": successful}


def parse_dbt_lock_hash() -> str | None:
    """Return the tracked DVC hash for the Gold CSV output, if declared."""
    lock = _load_yaml(PROJECT_ROOT / "dvc.lock")
    outputs = ((lock.get("stages") or {}).get("monthly_export") or {}).get("outs", [])
    found = next((item for item in outputs if item.get("path") == "data/processed/monthly_rentals.csv"), None)
    return found.get("md5") if found else None

