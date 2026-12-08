# Project Improvements & Automation — TO REVIEW

**Date:** 2026-12-08
**Scope:** Module 1 / Homework 1 — Nebius Object Storage and Serverless Jobs
**Environment:** Windows 11, WSL Ubuntu, VS Code, AWS CLI, Nebius CLI
**Status:** Troubleshooting findings documented; final write-access verification pending.

## IMP-001 — Explicit bucket identifiers

### Problem in the course workflow

In the Step 2 command supplied during the course discussion, the generic variable `BUCKET` is used in `--volume "$BUCKET:/data:rw"`. The variable name alone does not communicate whether the expected value is a bucket name or a Nebius resource ID. The project encountered `NoSuchBucket` when the resource ID was used in an S3 URI.

Use two clearly named variables instead. This is a proposed course documentation improvement, not a claim that the entire lesson lacks a definition: the current lesson URL could not be retrieved during this documentation pass.

| Variable               | Placeholder                               | Usage                                                           |
| ---------------------- | ----------------------------------------- | --------------------------------------------------------------- |
| `NEBIUS_BUCKET_NAME` | `<bucket-name>`                         | AWS CLI, boto3, S3 URIs                                         |
| `NEBIUS_BUCKET_ID`   | `storagebucket-<resource-id>`           | Nebius managed-storage volume source, resource-level operations |
| `AWS_ENDPOINT_URL`   | `https://storage.<region>.nebius.cloud` | S3-compatible API endpoint                                      |
| `AWS_DEFAULT_REGION` | `<region>`                              | Region containing the bucket                                    |

For managed storage, use the resource ID explicitly, rather than relying on name resolution. Some SDK/CLI versions may support alternative source forms; check the installed CLI help. For S3 API operations, use the actual S3 bucket name, not the resource ID.

```bash
# S3 API: bucket NAME
aws s3 ls "s3://${NEBIUS_BUCKET_NAME}/" \
  --endpoint-url "$S3_ENDPOINT"

# Nebius Job: managed storage resource ID (argument fragment only)
--volume "${NEBIUS_BUCKET_ID}:/data:rw"
```

The second line is a flag for the full `nebius ai job create` command, not a standalone command. The Job mount exposes existing data; it does not upload local files. A dry run is a configuration check, not proof of runtime access or successful inference.

## IMP-002 — Centralized configuration and shell initialization

Maintain a sanitized `.env.example` in Git and a private `.env` locally. Replace all placeholders before using the commands. Reuse the existing access key for the intended storage service account if it is still active.

```dotenv
NEBIUS_PROJECT_ID="project-<project-id>"
NEBIUS_BUCKET_ID="storagebucket-<resource-id>"
NEBIUS_BUCKET_NAME="<bucket-name>"
AWS_REGION="<region>"
S3_ENDPOINT="https://storage.<region>.nebius.cloud"
AWS_ACCESS_KEY_ID="<s3-access-key-id>"
AWS_SECRET_ACCESS_KEY="<s3-secret-access-key>"
```

```gitignore
.env
.env.*
!.env.example
```

Run in the repository root in WSL. Source only a trusted, Bash-compatible `.env`; sourcing executes shell code. Activating a Python virtual environment does not automatically export these variables.

```bash
set -a
source ./.env
set +a
aws configure list
```

The diagnostic shows the credential source with masked key values. Environment credentials can take precedence over previously configured shared credentials. Never print or share the full access key or secret, use `set -x` with secrets, or commit real credentials to a public repository. Use `chmod 600 .env` on the WSL Linux filesystem where appropriate. Resource IDs and bucket names are identifiers, not authentication secrets, but are also redacted here for public sharing.

## IMP-003 — Troubleshooting S3 access and least-privilege IAM

### Observed failure sequence

| Error or result                                        | Meaning in this session                               | Correction                                                               |
| ------------------------------------------------------ | ----------------------------------------------------- | ------------------------------------------------------------------------ |
| `Bad value for --endpoint-url "": scheme is missing` | Endpoint variable was empty                           | Define and export the regional HTTPS endpoint                            |
| `NoSuchBucket` on `PutObject`                      | Resource ID was used as S3 bucket name                | Use `NEBIUS_BUCKET_NAME` in `s3://` URIs                             |
| `Invalid bucket name ""`                             | Renamed environment variable was not exported         | Source `.env`; use consistent variable names                           |
| Successful bucket listing                              | Existing bucket was visible to the active credentials | Continue with an object write test; listing is not proof of write access |
| `AccessDenied` on `PutObject`                      | Write operation was denied                            | Check actual key ownership and effective bucket permissions              |

`aws configure list` showed that credentials came from environment variables. The IAM console showed that the existing Object Storage service account belonged to `viewers`, while the separate MLflow service account belonged to `editors`. The personal user had administrator access, which does not automatically extend to service accounts. The storage account's read-only membership is the likely cause, conditional on confirming it owns the active S3 key. Bucket policies and other applicable access constraints may also matter.

### Recommended IAM configuration (one-time setup)

```mermaid
flowchart TD
    A[Local AWS CLI] --> B[S3 access key]
    B --> C[Existing storage service account]
    C --> D[Dedicated project-level storage-editors group]
    D --> E[storage.object-editor permit]
    E --> F[Only the target Object Storage bucket]
```

1. In Nebius Console, open **Administration → IAM → Service accounts** and select `<storage-service-account>`. Check the access-key identifier against the masked suffix from `aws configure list` if the account's key listing is available; do not disclose the key or secret. Do not confuse a service account ID with a bucket ID.
2. In **IAM → Groups**, create a dedicated group named `storage-editors` within `<project-name>` (or reuse a suitable existing dedicated group).
3. In the group's **Access permits**, select `<bucket-name>` / `storagebucket-<resource-id>` as the resource and assign `storage.object-editor` under Object Storage. If the console does not offer bucket-level selection, use the documented access-permit workflow or contact the project administrator rather than silently broadening the scope to the entire tenant.
4. In the group's **Members**, add the existing `<storage-service-account>`. Preserve existing read-only membership if still required. Do not change the shared `viewers` or `editors` group, grant admin to the storage account, or repurpose the MLflow identity.
5. Save, allow for permission propagation, then retry the upload. The same active keys should remain usable if they belong to the storage account; no rotation is required solely for a role change.

The `storage.object-editor` role allows object modifications (including deletion); scope it to the intended bucket. If the upload still fails, verify actual key ownership, effective permits, bucket policy, region, and any access restrictions before creating new credentials or granting broader access.

## IMP-004 — Automated preflight and dataset upload

The following proposed script can be saved as `scripts/upload_batch_input.sh`. Run it from the repository root. It validates configuration and JSON before uploading, uses an explicit destination, and checks the uploaded object's reported size. It does not create GPU resources. Repeating it for the same destination may overwrite the object; use a versioned or run-specific key if prior inputs must be preserved.

```bash
#!/usr/bin/env bash
set -euo pipefail

# Load only a trusted, local configuration file.
set -a
source ./.env
set +a

: "${NEBIUS_BUCKET_NAME:?Missing bucket name}"
: "${NEBIUS_BUCKET_ID:?Missing bucket resource ID}"
: "${S3_ENDPOINT:?Missing S3 endpoint}"
: "${AWS_REGION:?Missing region}"
: "${AWS_ACCESS_KEY_ID:?Missing S3 access key}"
: "${AWS_SECRET_ACCESS_KEY:?Missing S3 secret key}"

[[ "$NEBIUS_BUCKET_ID" == storagebucket-* ]] || {
  echo "Expected a Nebius bucket resource ID" >&2; exit 1;
}
[[ "$NEBIUS_BUCKET_NAME" != storagebucket-* ]] || {
  echo "Use the S3 bucket name, not the resource ID" >&2; exit 1;
}
[[ "$S3_ENDPOINT" == "https://storage.${AWS_REGION}.nebius.cloud" ]] || {
  echo "Check the regional S3 endpoint" >&2; exit 1;
}

INPUT_FILE="${1:-data/prompts_batch_of_10.json}"
OBJECT_KEY="${2:-inputs/sewish/prompts_batch_of_10.json}"
[[ -s "$INPUT_FILE" ]] || { echo "Input file missing or empty" >&2; exit 1; }

python - "$INPUT_FILE" <<'PY'
import json, sys
from pathlib import Path
rows = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert isinstance(rows, list) and len(rows) == 10, "Expected 10 prompts"
assert all(isinstance(r, dict) for r in rows), "Expected JSON records"
assert all(isinstance(r.get("record_id"), str) and r["record_id"].strip()
           and isinstance(r.get("prompt"), str) and r["prompt"].strip()
           and isinstance(r.get("negative_prompt"), str) for r in rows), "Invalid prompt record"
assert len({r["record_id"] for r in rows}) == 10, "Duplicate record IDs"
print("Input validated: 10 unique prompt records")
PY

aws configure list
S3_ARGS=(--endpoint-url "$S3_ENDPOINT" --region "$AWS_REGION")
aws s3 ls "s3://$NEBIUS_BUCKET_NAME/" "${S3_ARGS[@]}"
aws s3 cp "$INPUT_FILE" "s3://$NEBIUS_BUCKET_NAME/$OBJECT_KEY" "${S3_ARGS[@]}"

remote_size=$(aws s3api head-object --bucket "$NEBIUS_BUCKET_NAME" \
  --key "$OBJECT_KEY" "${S3_ARGS[@]}" --query ContentLength --output text)
local_size=$(wc -c < "$INPUT_FILE" | tr -d '[:space:]')
[[ "$remote_size" == "$local_size" ]] || {
  echo "Size verification failed" >&2; exit 1;
}
printf 'Upload verified (size): %s bytes\n' "$local_size"
```

Run:

```bash
bash scripts/upload_batch_input.sh
```

Object size verification is not a content checksum. For stronger integrity assurance, download and compare a SHA-256 hash or use an explicitly supported checksum mechanism. The script's regional endpoint rule and ten-record validation are intentionally specific to the current Homework 1 workflow; generalize them later if needed.

## IMP-005 — Separate storage preflight from GPU execution

```text
Compile 10 prompts locally
  → load private environment
  → validate bucket name, ID and regional endpoint
  → validate JSON schema and record IDs
  → verify S3 permissions by upload + head-object
  → prepare image-only worker
  → validate Nebius Job configuration with --dry-run
  → execute Job, save images and metrics
  → download and evaluate outputs
```

The mounted object path for the default input is `/data/inputs/sewish/prompts_batch_of_10.json`. The `/data` mount path is a container filesystem path, not a local WSL directory. Local S3 access and Job-managed volume access are separate checks. A successful upload is not proof that the Job's identity can read or write the mount.

## Implementation status

- [X] Identified environment-variable initialization and naming errors.
- [X] Confirmed bucket listing succeeded and the upload was denied.
- [X] Identified the storage service account's viewer group membership.
- [ ] Verify the active key belongs to the storage service account.
- [ ] Confirm the new group, bucket-specific permit and membership were saved.
- [ ] Confirm successful upload and object verification after IAM changes.
- [ ] Adopt and run the proposed upload automation in the user's WSL environment.
- [ ] Validate the Job volume and worker against the actual Nebius environment.

## Suggested course clarification

Replace generic `<bucket>` placeholders with `<bucket-name>` or `<bucket-resource-id>` according to the operation. Introduce separate variables, clarify how to obtain each value in the console, provide a read/write permission check before GPU execution, and distinguish the local AWS credentials from Nebius managed-volume authorization.

## References

- [Course Module 1 — Serving vs. Batch, Step 2](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/blob/main/01-consistent-media-generation-on-serverless-gpus/04-serving-vs-batch.md#step-2-run-the-batch-as-a-job) — user-provided command and reported ambiguity; live page inaccessible during this documentation pass.
- [Nebius — Managing custom groups](https://docs.nebius.com/iam/authorization/groups/manage) — group creation and resource-scoped permits.
- [Nebius SDK — JobSpec.VolumeMount](https://nebius.github.io/pysdk/nebius.api.nebius.ai.v1.JobSpec.VolumeMount.html) — managed storage volume source.
- [Nebius cookbook — Build a Document Search Index with a Serverless Job](https://dev.nebius.com/cookbook/document-search-serverless-job) — storage service account with bucket-level object-editor role.

**Validation limitation:** This document records the troubleshooting session and proposes automation. It does not claim that permissions were changed, the upload succeeded, or a GPU Job ran. No live cloud credentials or resources were accessed while preparing it.
