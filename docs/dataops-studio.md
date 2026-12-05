# DataOps Studio

DataOps Studio is a local Streamlit application for operating and inspecting the Bike Sharing DataOps project. It contains two top-level pages: **DataOps Control Center** and **Data Analytics**.

## Install and launch

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run streamlit_app\app.py
```

The app binds to `127.0.0.1` by default. Keep it local because the Control Center can execute the project pipeline and the rollback lab invokes the existing rollback script inside a disposable Git worktree.

## What the app reads

- Git branch, commit, tags, and working-tree status from local Git commands.
- DVC pointers and `dvc.lock`; local and remote status are separate checks.
- dbt `target/manifest.json` and `target/run_results.json`, when present.
- The selected DuckDB file in read-only mode for analytics and table/view inventories.
- The local raw CSV using the project's existing Python schema validators.
- GitHub Actions through the GitHub API. For private repositories, set `GH_TOKEN` or `GITHUB_TOKEN` in the local process environment before launching Streamlit; the app never displays or stores the token. Without API access, CI is shown as unavailable.

Missing files and results are reported as unavailable or not executed. The app does not infer that a DuckDB database belongs to a particular commit.

## Pipeline and local history

**Run Pipeline** calls `scripts/run_pipeline.py` with the selected local raw CSV and a DuckDB database inside `database/`. Logs and run records are stored in the current user's application-data directory, not in Git. DVC remote inspection is read-only; the app does not push data to Backblaze.

## Validation & Rollback Lab

The two failure scenarios run only inside a detached, temporary Git worktree. The lab copies the local DVC cache and verifies the selected successful `main` CI commit's raw and monthly hashes before enabling a scenario. It does not call `dvc pull`, upload corrupted data, or change the main worktree. Recovery invokes the existing `scripts/rollback.py` only after explicit confirmation and only from the disposable worktree. The lab compares the rebuilt monthly CSV with the stable DVC output and reports success only for an actual match.

If a local DVC cache artifact or successful main CI reference is unavailable, scenario preparation is disabled with the missing prerequisite shown. Use **Reset Scenario / Clean isolated worktree** after collecting the report.

## Data Analytics

All charts query existing objects in the selected DuckDB database. A model that is absent from that database is shown as unavailable. Charts export the rows they display as CSV. The seasonal model currently retains peak-hour rows only, so the app does not invent a full season-by-hour heatmap.

