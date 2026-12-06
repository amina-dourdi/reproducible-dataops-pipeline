"""
Safe Interactive Rollback Script (Git + DVC + DuckDB + Tests)
Project: Reproducible DataOps Pipeline with Versioning and Rollback
Author: Amina (Phase 5 - Task A9)

Restores a previous stable version of both code and data in a controlled,
reproducible sequence:
  1. Verify the target Git commit and check working tree cleanliness
  2. Display the current state and the exact operations to be performed
  3. Require explicit human confirmation (y/N) before making any changes
  4. Restore source code via `git checkout <target_commit>`
  5. Restore matching dataset version via `dvc checkout`
  6. Rebuild DuckDB from scratch and re-run the full pipeline & test suite
"""

import os
import sys
import shutil
import logging
import argparse
import subprocess
import tempfile
from pathlib import Path
from dotenv import load_dotenv

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables (.env)
load_dotenv(PROJECT_ROOT / ".env")

# Logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def is_isolated_lab_worktree() -> bool:
    """Return True only for a registered disposable DataOps Studio lab worktree."""
    root = PROJECT_ROOT.resolve()
    lab_base = (Path(tempfile.gettempdir()) / "dataops-studio-labs").resolve()
    try:
        relative = root.relative_to(lab_base)
    except ValueError:
        return False
    if len(relative.parts) != 2 or relative.parts[1] != "workspace":
        return False
    lab_id = relative.parts[0]
    if len(lab_id) != 12 or any(char not in "0123456789abcdef" for char in lab_id.lower()):
        return False
    if not (root / ".git").is_file() or not (root.parent / "stable_monthly_reference.csv").is_file():
        return False
    result = subprocess.run(
        [shutil.which("git") or "git", "rev-parse", "--show-toplevel"],
        cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return result.returncode == 0 and Path(result.stdout.strip()).resolve() == root


def get_dvc_executable() -> str:
    """Locate the dvc executable in the active virtual environment or system PATH."""
    venv_dvc = Path(sys.executable).parent / ("dvc.exe" if os.name == "nt" else "dvc")
    if venv_dvc.exists():
        return str(venv_dvc)
    system_dvc = shutil.which("dvc")
    if system_dvc:
        return system_dvc
    raise FileNotFoundError(
        "The 'dvc' executable was not found. Make sure 'dvc' is installed in your venv."
    )


def run_capture(cmd: list[str]) -> str:
    """Run a command from the project root and return stripped stdout, raising on failure."""
    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        details = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"Command failed ({' '.join(cmd)}): {details}")
    return result.stdout.strip()


def run_live(cmd: list[str], step_name: str) -> None:
    """Run a command with live terminal output and fail-fast on non-zero exit code."""
    logger.info(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    if result.returncode != 0:
        raise RuntimeError(f"Step '{step_name}' failed with exit code {result.returncode}.")


def print_banner(title: str) -> None:
    """Print a formatted section banner."""
    separator = "=" * 70
    print(f"\n{separator}\n  {title}\n{separator}")


def get_recent_commits(limit: int = 10) -> str:
    """Return a formatted list of recent Git commits."""
    return run_capture(["git", "log", f"-n{limit}", "--oneline"])


def verify_target_commit(target_commit: str) -> tuple[str, str]:
    """Validate that the target commit exists and return its full hash and subject."""
    full_hash = run_capture(["git", "rev-parse", "--verify", f"{target_commit}^{{commit}}"])
    subject = run_capture(["git", "log", "-1", "--format=%s", full_hash])
    return full_hash, subject


def check_working_tree_clean() -> list[str]:
    """Return a list of modified tracked files that could block a safe checkout."""
    status_output = run_capture(["git", "status", "--porcelain", "--untracked-files=no"])
    if not status_output:
        return []
    return status_output.splitlines()


def perform_rollback(
    target_commit: str,
    dry_run: bool = False,
    auto_confirm: bool = False,
    force: bool = False,
    force_dvc_restore: bool = False,
) -> None:
    """Execute the guarded rollback workflow with human confirmation."""
    # 1. Inspect current state
    current_branch = run_capture(["git", "branch", "--show-current"]) or "DETACHED HEAD"
    current_commit = run_capture(["git", "rev-parse", "--short", "HEAD"])
    current_msg = run_capture(["git", "log", "-1", "--format=%s", "HEAD"])

    # 2. Validate target commit
    target_full, target_msg = verify_target_commit(target_commit)
    target_short = target_full[:7]

    lab_worktree = is_isolated_lab_worktree()
    if (force or force_dvc_restore) and not lab_worktree:
        raise PermissionError(
            "Forced Git or DVC restoration is allowed only inside a verified disposable Rollback Lab worktree."
        )
    if lab_worktree:
        try:
            duckdb_path_check = (PROJECT_ROOT / os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")).resolve()
            duckdb_path_check.relative_to(PROJECT_ROOT.resolve())
        except ValueError as exc:
            raise PermissionError("The Rollback Lab DuckDB path must remain inside its isolated worktree.") from exc

    # 3. Safety check for uncommitted changes to tracked files
    dirty_files = check_working_tree_clean()
    if dirty_files and not force:
        print("\n[ABORTED] Uncommitted changes detected in tracked files:")
        for line in dirty_files:
            print(f"  {line}")
        print("\nPlease commit or stash your changes before rolling back (or pass --force).")
        sys.exit(1)

    duckdb_path = (PROJECT_ROOT / os.getenv("DUCKDB_PATH", "database/bike_sharing.duckdb")).resolve()
    dvc_exe = get_dvc_executable()

    # 4. Display Rollback Plan
    print_banner("ROLLBACK PLAN PREVIEW")
    print(f"Current branch : {current_branch}")
    print(f"Current commit : {current_commit} ({current_msg})")
    print(f"Target commit  : {target_short} ({target_msg})")
    print(f"DuckDB target  : {duckdb_path}")
    print("\nOperations to be executed:")
    print(f"  1. Restore Git code       : git checkout {target_short}")
    dvc_preview = f"{Path(dvc_exe).name} checkout" + (" --force (isolated lab only)" if force_dvc_restore else "")
    print(f"  2. Restore DVC data       : {dvc_preview}")
    print(f"  3. Clean stale DuckDB     : remove existing DuckDB file (if present)")
    print(f"  4. Rebuild & verify       : python scripts/run_pipeline.py")

    if dry_run:
        print("\n[DRY-RUN] No changes were applied.")
        return

    # 5. Require explicit human confirmation
    if not auto_confirm:
        answer = input("\nProceed with rollback? [y/N]: ").strip().lower()
        if answer not in {"y", "yes"}:
            print("\n[CANCELLED] Rollback aborted by user. No changes were made.")
            return

    # 6. Execute rollback steps
    print_banner("STEP 1/4: Restoring Code (Git Checkout)")
    git_cmd = ["git", "checkout"]
    if force:
        git_cmd.append("--force")
    git_cmd.append(target_full)
    run_live(git_cmd, "git checkout")

    print_banner("STEP 2/4: Restoring Data (DVC Checkout)")
    try:
        checkout_cmd = [dvc_exe, "checkout"]
        if force_dvc_restore:
            checkout_cmd.append("--force")
        run_live(checkout_cmd, "dvc checkout")
    except RuntimeError:
        logger.warning("Local DVC cache miss. Attempting `dvc pull` from configured remote...")
        pull_cmd = [dvc_exe, "pull"]
        if force_dvc_restore:
            pull_cmd.append("--force")
        run_live(pull_cmd, "dvc pull")

    print_banner("STEP 3/4: Cleaning Stale DuckDB Database")
    if duckdb_path.exists():
        duckdb_path.unlink()
        logger.info(f"Removed existing DuckDB file: {duckdb_path}")
    else:
        logger.info("No existing DuckDB file to remove.")

    print_banner("STEP 4/4: Rebuilding DuckDB & Running Full Test Suite")
    run_pipeline_script = PROJECT_ROOT / "scripts" / "run_pipeline.py"
    run_live([sys.executable, str(run_pipeline_script)], "run_pipeline.py")

    print_banner(f"ROLLBACK COMPLETED SUCCESSFULLY TO {target_short}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Safely roll back code (Git), data (DVC), and DuckDB to a stable commit."
    )
    parser.add_argument(
        "--target-commit",
        type=str,
        default=None,
        help="Target Git commit hash or tag to restore.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the rollback plan without modifying files or data.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt (use with caution).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force Git checkout only in a verified disposable Rollback Lab worktree.",
    )
    parser.add_argument(
        "--lab-force-dvc",
        action="store_true",
        help="Force DVC checkout/pull only in a verified disposable Rollback Lab worktree after confirmation.",
    )

    args = parser.parse_args()

    try:
        target = args.target_commit
        if not target:
            print_banner("RECENT GIT COMMITS")
            print(get_recent_commits(10))
            target = input("\nEnter target commit hash to restore (or press Enter to cancel): ").strip()
            if not target:
                print("[CANCELLED] No commit hash provided.")
                return

        perform_rollback(
            target_commit=target,
            dry_run=args.dry_run,
            auto_confirm=args.yes,
            force=args.force,
            force_dvc_restore=args.lab_force_dvc,
        )
    except Exception as exc:
        logger.error(f"\n[ROLLBACK FAILED] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
