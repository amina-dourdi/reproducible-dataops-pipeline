# Amina’s Guide: Connect to the Shared DVC Remote

Use this guide to retrieve the project dataset and, when agreed with Firdawss, upload a new version. You do not need a separate Backblaze or AWS account. Firdawss provides a separate bucket-scoped **Read and Write** key privately. Do not share your key or commit it.

## 1. Get the repository configuration

In your local repository, retrieve the latest project changes from GitHub. Confirm that `.dvc/config` defines remote `b2` and that `data/raw/hour.csv.dvc` exists. Do not run `dvc init`, `dvc remote add`, or `dvc add` just to retrieve the existing dataset.

Open PowerShell at the repository root. If `.venv` does not exist, run `python -m venv .venv` first. Then run:

```powershell
.\.venv\Scripts\python.exe -m pip install "dvc[s3]"
.\.venv\Scripts\dvc.exe remote list
```

The list should show `b2` pointing to `s3://reproducible-bike-dataops/bike-sharing`. If it does not, check that you have the Git revision containing the shared configuration.

## 2. Enter your credentials locally

In the same PowerShell session, run these lines **one at a time**:

```powershell
$env:AWS_ACCESS_KEY_ID = Read-Host "Backblaze keyID"
$secret = Read-Host "Backblaze applicationKey" -AsSecureString
$env:AWS_SECRET_ACCESS_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
Remove-Variable secret
```

- At `Backblaze keyID:`, paste the **key ID Firdawss sent you**, not the bucket ID.
- At `Backblaze applicationKey:`, paste the **matching secret**. The input is masked. In the VS Code terminal, try `Ctrl+Shift+V` to paste. `Ctrl+C` cancels the prompt. If you see `PS …>` again before entering the secret, rerun the prompt instead of pasting there.
- The last two lines run after both prompts finish. The credentials are available in this PowerShell session only. Close it when finished.

## 3. Pull and verify the tracked dataset

Use a fresh clone without the CSV or a shared DVC cache to verify that the download actually comes from Backblaze. If using your existing checkout, back up any locally edited CSV first.

```powershell
.\.venv\Scripts\dvc.exe pull -r b2 data/raw/hour.csv.dvc
Test-Path .\data\raw\hour.csv
.\.venv\Scripts\dvc.exe status
```

After a successful pull, `Test-Path` should return `True`. The CSV corresponds to the DVC pointer in the current Git revision. You can now run the local ingestion and dbt steps from the [pipeline guide](guide-amina-executer-le-pipeline.md). DuckDB stays local.

## 4. Push only when you intentionally create a new version

Agree on the dataset change with Firdawss first. After preparing the new CSV, run:

```powershell
.\.venv\Scripts\dvc.exe add data/raw/hour.csv
.\.venv\Scripts\dvc.exe push -r b2 data/raw/hour.csv.dvc
git diff -- data/raw/hour.csv.dvc
```

After the upload succeeds, commit and share the **updated pointer** through the team’s Git workflow, not the CSV itself. Do not re-add the CSV if you only want to download the existing version.

If DVC reports missing credentials or access denied, check that both values are from the same key, that you are using the same PowerShell session, and that the key is valid for the project bucket. Share only the error text, never the credentials.
