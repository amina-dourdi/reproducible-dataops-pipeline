# DVC Remote Setup with Backblaze B2

This guide records Firdawss’s setup of the shared cloud storage for the project. [Initial DVC and dbt configuration](configuration-dvc-et-dbt.md) remains separate. For Amina’s instructions, see [Connect to the shared DVC remote](guide-amina-dvc-backblaze-b2.md).

## 1. Create the shared bucket

1. Sign up for **Backblaze B2 Cloud Storage**, not Computer Backup, and select **EU Central**.
2. In **Buckets → Create a Bucket**, create the private bucket `reproducible-bike-dataops`.
3. Leave default encryption enabled, keep all file versions, and leave Object Lock disabled. DVC identifies dataset versions through Git-tracked metadata; Object Lock is not required for rollback.
4. Note the S3 endpoint displayed for the bucket: `s3.eu-central-003.backblazeb2.com`. DVC does not need the bucket ID.

## 2. Create separate application keys

Under **Application Keys**, create a **Read and Write** key restricted to this bucket for the initial upload. Create a separate bucket-scoped **Read and Write** key for Amina so she can both pull and push. Send her key ID and application key privately. The application key is shown only when created. Never put it in Git, documentation, or screenshots.

## 3. Configure the remote

Run these commands in PowerShell from the repository root. The CSV is already tracked by DVC, so do not repeat `dvc init` or `dvc add`. These commands document the initial setup; if `b2` already exists, inspect it with `dvc remote list` rather than adding it again.

```powershell
.\.venv\Scripts\python.exe -m pip install "dvc[s3]"
.\.venv\Scripts\dvc.exe remote add -d b2 "s3://reproducible-bike-dataops/bike-sharing"
.\.venv\Scripts\dvc.exe remote modify b2 endpointurl "https://s3.eu-central-003.backblazeb2.com"
.\.venv\Scripts\dvc.exe remote modify b2 region "eu-central-003"
```

`-d` makes `b2` the default remote. `bike-sharing` is a prefix inside the bucket. DVC uses the S3 protocol but connects to Backblaze through the configured endpoint; no AWS account is required.

## 4. Upload and verify the baseline

In the same PowerShell session, run each prompt separately. Paste the matching Backblaze key ID and application key only when prompted; the second input is hidden.

```powershell
$env:AWS_ACCESS_KEY_ID = Read-Host "Backblaze keyID"
$secret = Read-Host "Backblaze applicationKey" -AsSecureString
$env:AWS_SECRET_ACCESS_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
Remove-Variable secret
.\.venv\Scripts\dvc.exe push -r b2 data/raw/hour.csv.dvc
```

The initial upload returned `1 file pushed`, and the Backblaze dashboard showed **one object, approximately 1.2 MB**. In **Browse Files**, the object is under the `bike-sharing` prefix and is named by its content hash rather than `hour.csv`. This verifies upload, not yet retrieval on Amina’s machine.

## 5. Share the remote configuration

Review `git diff -- .dvc/config`. Share the remote name, bucket URL, endpoint, and region in Git, but never include credentials. Git keeps `data/raw/hour.csv.dvc`; Backblaze keeps the dataset content. Do not commit the CSV or generated DuckDB database. Close the PowerShell session when done to clear its temporary credentials.

For the report, keep only screenshots with no application keys, key IDs, or personal account details. A screenshot of the empty bucket documents setup; the push output and the dashboard showing one object document the upload.
