#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

set -a
source "$PROJECT_ROOT/.env"
set +a

RUN_ID="${1:?Specify RUN_ID}"
OUTPUT_DIR="$PROJECT_ROOT/outputs/batch_inference/$RUN_ID"

aws s3 sync \
  "s3://$NEBIUS_BUCKET_NAME/runs/batch_inference/$RUN_ID/" \
  "$OUTPUT_DIR/" \
  --endpoint-url "$S3_ENDPOINT" \
  --region "${AWS_DEFAULT_REGION:-eu-north1}"

echo "Download completed: $OUTPUT_DIR"

#!/usr/bin/env bash
set -euo pipefail

CODE_DIR="$(cd "$(dirname "$0")" && pwd)"

# Load credentials FIRST
set -a
source "$CODE_DIR/.env"
set +a

# Define download parameters AFTER loading .env
JOB_NAME="${1:?Specify Job Name}"
BUCKET="$NEBIUS_BUCKET_NAME"
PREFIX="runs/batch_inference/${JOB_NAME}/"
ENDPOINT="$S3_ENDPOINT"
REGION="eu-north1"
OUTPUT_DIR="$CODE_DIR/../outputs/batch_inference/${JOB_NAME}"

# Diagnostic information (no secrets)
printf 'Bucket:   %q\n' "$BUCKET"
printf 'Prefix:   %q\n' "$PREFIX"
printf 'Endpoint: %q\n' "$ENDPOINT"
printf 'Region:   %q\n' "$REGION"

# Download job results
mkdir -p "$OUTPUT_DIR"

aws s3 sync \
    "s3://${NEBIUS_BUCKET_NAME}/${PREFIX}" \
    "$OUTPUT_DIR/" \
    --endpoint-url "$ENDPOINT" \
    --region "$REGION" \
    --no-cli-pager

echo "Download completed: $OUTPUT_DIR"