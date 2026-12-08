# GitHub pull command

git pull --ff-only

# Upload the updated Python worker

aws s3 cp src/media_agent/orchestration/batch_inference.py
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/src/media_agent/orchestration/batch_inference.py"
  --endpoint-url "$S3_ENDPOINT"

# Upload the updated JSON dataset

aws s3 cp data/prompts_batch_of_10.json
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish_v1/prompts_batch_of_10.json"
  --endpoint-url "$S3_ENDPOINT"

# Verify the uploaded dataset

aws s3 cp
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/prompts_batch_of_10.json" -
  --endpoint-url "$S3_ENDPOINT"

# Run the Job

Usage: `bash scripts/submit_image_job.sh <model> [--dry-run]`

## SANA — dry run (validates only, creates nothing):

%%bash
bash scripts/submit_image_job.sh sana --dry-run

## SANA — actual batch:

%%bash
bash scripts/submit_image_job.sh

## FLUX — dry run:

%%bash
bash scripts/submit_image_job.sh flux --dry-run

## FLUX — actual batch:

%%bash
bash scripts/submit_image_job.sh flux

# Watch the Job

nebius ai job get <job_ID>
nebius ai job logs <job_ID> --follow

# Download the Job results from Nebius Cloud

bash scripts/download_job_results.sh <job_NAME> # copy your job Name on  Cloud

# Upload all prompt templates

aws s3 sync prompts/
  "s3://$NEBIUS_BUCKET_NAME/inputs/sewish/prompts/"
  --exclude "*"
  --include "*.md"
  --endpoint-url "$S3_ENDPOINT"


# Remove Python cache

find . -type d -name "__pycache__" -prune -exec rm -rf {} +
find . -type f -name "*.pyc" -delete
find . -type f -name "*.pyo" -delete

# Remove development and Jupyter caches

find . -type d \( \
  -name ".pytest_cache" -o \
  -name ".mypy_cache" -o \
  -name ".ruff_cache" -o \
  -name ".ipynb_checkpoints" \
\) -prune -exec rm -rf {} +
