"""Run the existing pipeline with live logs and persist local execution history."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterator

from streamlit_app.services.project_state import PROJECT_ROOT, dvc_state, git_state


APP_DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "DataOpsStudio"
APP_DATA = APP_DATA / uuid.uuid5(uuid.NAMESPACE_URL, str(PROJECT_ROOT.resolve())).hex[:12]
HISTORY_FILE = APP_DATA / "execution_history.jsonl"
LOG_DIR = APP_DATA / "logs"
LOCK_FILE = APP_DATA / "operation.lock"
_PROCESS_LOCK = threading.Lock()


class OperationBusy(RuntimeError):
    """Raised when another pipeline or rollback operation already owns the app lock."""


@contextmanager
def operation_lock() -> Iterator[None]:
    """Prevent concurrent pipeline and rollback operations across app sessions."""
    APP_DATA.mkdir(parents=True, exist_ok=True)
    if not _PROCESS_LOCK.acquire(blocking=False):
        raise OperationBusy("Another DataOps operation is already running in this app.")
    fd = None
    lock_owned = False
    try:
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            lock_owned = True
        except FileExistsError as exc:
            raise OperationBusy(f"An operation lock already exists at {LOCK_FILE}. Check whether an earlier run is still active.") from exc
        os.write(fd, f"pid={os.getpid()} started={datetime.now(timezone.utc).isoformat()}".encode("utf-8"))
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            os.close(fd)
        try:
            if lock_owned:
                LOCK_FILE.unlink(missing_ok=True)
        finally:
            _PROCESS_LOCK.release()


def read_history() -> list[dict]:
    """Read locally persisted run records; absent history is reported as an empty list."""
    if not HISTORY_FILE.is_file():
        return []
    records = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            if isinstance(item, dict):
                records.append(item)
        except json.JSONDecodeError:
            continue
    return list(reversed(records[-100:]))


def append_history(record: dict) -> None:
    """Append a completed execution or lab event to the app's local JSONL history."""
    APP_DATA.mkdir(parents=True, exist_ok=True)
    with HISTORY_FILE.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def run_streaming_command(
    command: list[str],
    cwd: Path,
    env: dict[str, str] | None = None,
    on_line: Callable[[str], None] | None = None,
) -> tuple[int, str]:
    """Run a subprocess and forward each real output line to a UI callback."""
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    captured: list[str] = []
    assert process.stdout is not None
    for line in process.stdout:
        clean = line.rstrip("\r\n")
        captured.append(clean)
        if on_line:
            on_line(clean)
    return process.wait(), "\n".join(captured)


def _test_counts() -> dict[str, int | None]:
    """Read actual latest dbt test results, if dbt has generated them."""
    path = PROJECT_ROOT / "dbt_project" / "target" / "run_results.json"
    if not path.is_file():
        return {"passed": None, "failed": None, "skipped": None, "total": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        tests = [row for row in payload.get("results", []) if row.get("unique_id", "").startswith("test.")]
        values = [str(row.get("status", "")).lower() for row in tests]
        return {
            "passed": sum(value in {"pass", "passed"} for value in values),
            "failed": sum(value in {"fail", "error", "runtime error"} for value in values),
            "skipped": sum(value in {"skipped", "warn", "no-op"} for value in values),
            "total": len(values),
        }
    except (OSError, json.JSONDecodeError):
        return {"passed": None, "failed": None, "skipped": None, "total": None}


def _python_test_counts(output: str) -> dict[str, int | None]:
    """Parse pytest's final summary line while ignoring banner separator lines."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", output)
    summary_lines = re.findall(
        r"(?m)^=+\s+.*\b\d+\s+(?:passed|failed|skipped|errors?)\b.*=+\s*$",
        clean,
    )
    if not summary_lines:
        return {"passed": None, "failed": None, "skipped": None}
    summary = summary_lines[-1]
    passed = re.search(r"(\d+)\s+passed", summary)
    failed = re.search(r"(\d+)\s+failed", summary)
    skipped = re.search(r"(\d+)\s+skipped", summary)
    return {
        "passed": int(passed.group(1)) if passed else 0,
        "failed": int(failed.group(1)) if failed else 0,
        "skipped": int(skipped.group(1)) if skipped else 0,
    }


def run_pipeline(
    raw_csv: Path,
    database: Path,
    on_line: Callable[[str], None] | None = None,
) -> dict:
    """Invoke Amina's existing orchestrator against the selected local DuckDB file."""
    raw = raw_csv.resolve()
    db = database.resolve()
    if not raw.is_file():
        raise FileNotFoundError(f"Raw CSV not found: {raw}")
    database_root = (PROJECT_ROOT / "database").resolve()
    try:
        db.relative_to(database_root)
    except ValueError as exc:
        raise ValueError("Choose a DuckDB file inside this project's database directory.") from exc

    run_id = uuid.uuid4().hex[:12]
    started_at = datetime.now(timezone.utc)
    start_clock = time.monotonic()
    steps: list[dict] = []
    current_step = None
    step_started = None
    output_lines: list[str] = []

    def consume(line: str) -> None:
        nonlocal current_step, step_started
        now = time.monotonic()
        match = re.search(r"STEP\s+(\d/4):\s*(.+)", line, flags=re.IGNORECASE)
        if match:
            if current_step:
                steps.append({"name": current_step, "status": "completed", "duration_seconds": round(now - (step_started or now), 2)})
            current_step = match.group(2).strip()
            step_started = now
        output_lines.append(line)
        if on_line:
            on_line(line)

    command = [sys.executable, "-u", "scripts/run_pipeline.py", "--input", str(raw), "--db", str(db)]
    env = os.environ.copy()
    env["DBT_DUCKDB_PATH"] = str(db)
    env["DUCKDB_PATH"] = str(db)
    env["PYTHONUNBUFFERED"] = "1"
    try:
        with operation_lock():
            returncode, output = run_streaming_command(command, PROJECT_ROOT, env, consume)
    except Exception as exc:
        output = "\n".join(output_lines)
        returncode = 1
        output_lines.append(str(exc))
        output += ("\n" if output else "") + str(exc)

    end_clock = time.monotonic()
    finished_at = datetime.now(timezone.utc)
    if current_step:
        steps.append({
            "name": current_step,
            "status": "success" if returncode == 0 else "failed",
            "duration_seconds": round(end_clock - (step_started or end_clock), 2),
        })
    status = "success" if returncode == 0 else "failed"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{run_id}.log"
    log_path.write_text(output, encoding="utf-8")
    git = git_state()
    dvc = dvc_state()
    record = {
        "id": run_id,
        "kind": "pipeline",
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_seconds": round(end_clock - start_clock, 2),
        "status": status,
        "returncode": returncode,
        "commit": (git.get("commit") or {}).get("sha"),
        "data_hash": dvc.get("raw_hash"),
        "database": str(db),
        "raw_csv": str(raw),
        "steps": steps,
        "dbt_tests": _test_counts(),
        "pytest": _python_test_counts(output),
        "error_summary": None if returncode == 0 else next((line for line in reversed(output.splitlines()) if "failed" in line.lower() or "error" in line.lower()), "Pipeline exited with a non-zero code."),
        "log_path": str(log_path),
    }
    append_history(record)
    return {"record": record, "output": output}

