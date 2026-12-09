# SEWish — Terminal command reference

Module 1 — Model benchmarking | Revised 2026-12-09

Run from the repository root in WSL. The S3 environment variables must already be loaded.
The examples assume the reviewed naming change to `JOB_NAME` and the current submission interface: `--dry-run` or no argument (billable Job). The resolution label is not an inference override.

## 1. Upload changed files only

### Python worker

```bash
aws s3 cp src/media_agent/orchestration/batch_inference.py \
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/src/media_agent/orchestration/batch_inference.py" \
  --endpoint-url "$S3_ENDPOINT"
```

### Model configuration

```bash
aws s3 cp src/media_agent/generation/models.py \
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/src/media_agent/generation/models.py" \
  --endpoint-url "$S3_ENDPOINT"
```

Ensure `SANA.width` and `SANA.height` are both 1024 in the deployed configuration before using the 1024x1024 label.

### JSON dataset (only if changed)

```bash
aws s3 cp data/prompts_batch_of_10.json \
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/prompts_batch_of_10.json" \
  --endpoint-url "$S3_ENDPOINT"
```

### Prompt templates (only if changed)

Keep the original benchmark prompts unchanged. Do not overwrite inputs during an active Job.

```bash
aws s3 sync prompts/ \
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/prompts/" \
  --exclude "*" \
  --include "*.md" \
  --endpoint-url "$S3_ENDPOINT"
```

## 2. Verify inputs

```bash
aws s3 ls \
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/" \
  --recursive \
  --endpoint-url "$S3_ENDPOINT"
```

Check dataset, prompt templates, Python worker and model configuration. Listing confirms presence, not contents or runtime compatibility. Ensure the submission script's own preflight checks the same `inputs/sewish/` prefix.

## 3. Dry runs Examples — no GPU Job creation

```bash
bash -n scripts/submit_image_job.sh
```

### SANA

```bash
MODEL=sana RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh --dry-run
```

### FLUX.2 Klein 4B

```bash
MODEL=flux RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh --dry-run
```

### Qwen-Image-2512

```bash
MODEL=qwen RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh --dry-run
```

Review model argument, input and output paths, GPU configuration and job name. Dry runs do not validate model loading or GPU inference.

## 4. Submit a batch — billable GPU Job

Run one model at a time, after its dry run passes. Do not execute this section as one script.

### SANA

```bash
MODEL=sana RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh
```

### FLUX.2 Klein 4B

```bash
MODEL=flux RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh
```

### Qwen-Image-2512

```bash
MODEL=qwen RESOLUTION=1024x1024 \
  bash scripts/submit_image_job.sh
```

### ERNIE

```
MODEL=ernie RESOLUTION=1024x1024 \
bash scripts/submit_image_job.sh
```

### Z-Image

```
MODEL=zimage RESOLUTION=1024x1024 \
bash scripts/submit_image_job.sh
```

Record the actual Nebius Job ID and Job name. Keep prompts, seed, record set and resolution fixed. Record GPU type and billing mode: the reviewed submission script uses preemptible H100, which may differ from the original SANA baseline.

## 5. Monitor the Job

Replace the placeholder value with the actual Nebius resource ID.

```bash
JOB_ID="REPLACE_WITH_NEBIUS_JOB_ID"
nebius ai job get "$JOB_ID"
nebius ai job logs "$JOB_ID" --follow
```

## 6. Download results

Replace the value with the actual Job name used as the output folder name.

```bash
JOB_NAME="REPLACE_WITH_JOB_NAME"
bash scripts/download_job_results.sh "$JOB_NAME"
```

The download script itself was not available in its latest version for validation. Check that it points to `runs/batch_inference/$JOB_NAME`.

## 7. Optional local cache cleanup

Run from the repository root, only when needed. Scope to existing project folders; do not clean during active local development or inference.

### Python caches

```bash
find src scripts -type d -name "__pycache__" -prune -exec rm -rf {} +
find src scripts -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete
```

### Development and Jupyter caches

Preview matching directories before removing them; this excludes Git and common virtual environments.

```bash
find . \( -name .git -o -name .venv -o -name venv \) -prune -o \
  -type d \( \
    -name ".pytest_cache" -o \
    -name ".mypy_cache" -o \
    -name ".ruff_cache" -o \
    -name ".ipynb_checkpoints" \
  \) -prune -print
```

# replace `-print` with `-exec rm -rf {} +`.
