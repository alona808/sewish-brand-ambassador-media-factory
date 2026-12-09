#!/usr/bin/env bash
# Submit the batch as a Job (course 04, step 2).
# Usage: bash scripts/submit_image_job.sh [--dry-run]
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
set -a; source .env; set +a

MODEL="${MODEL:-sana}"
RESOLUTION="${RESOLUTION:-1024x1024}"
JOB_NAME="sewish-${MODEL}-${RESOLUTION}-$(date -u +%Y%m%d-%H%M%S)"

DRY_RUN="${1:-}"

# the course's prebuilt worker, pinned to a release tag
export WORKER_IMAGE=docker.io/mnrozhkov/santa-worker:v0.1.0
export BUCKET="$NEBIUS_BUCKET_NAME"   # set in .env
export RUN_ID="$JOB_NAME"


# Verify the data is uploaded to the bucket
aws s3 ls "s3://$NEBIUS_BUCKET_NAME/inputs/sewish_v1/" --endpoint-url "$S3_ENDPOINT"


echo "Run ID: $RUN_ID"
nebius ai job create $DRY_RUN --name "$JOB_NAME" --image "$WORKER_IMAGE" \
  --platform gpu-h100-sxm --preset 1gpu-16vcpu-200gb \
  --disk-size 500Gi \
  --preemptible --follows-spot-price \
  --timeout 2h --restart-policy never \
  --volume "$NEBIUS_BUCKET_ID:/data:rw" \
  --container-command bash \
    --args "-c 'PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/data/inputs/sewish/src \
    python -m media_agent.orchestration.batch_inference \
    --kids /data/inputs/sewish/prompts_batch_of_10.json \
    --n 10 \
    --step text \
    --step illustration \
    --out /data/runs/batch_inference/$JOB_NAME \
    --region eu-north1 \
    --platform gpu-h100-sxm \
    --preset 1gpu-16vcpu-200gb \
    --billing preemptible \
    --model $MODEL'"
   
   # Using python -m preserves the relative imports in the existing Python package.