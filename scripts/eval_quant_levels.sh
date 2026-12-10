#!/usr/bin/env bash
# Run `kastell eval run --save` once per quantisation level of the model, on the UPM
# JupyterHub server, where llama-server is reachable at localhost:8080.
#
# Usage (inside tmux, from the KASTELL folder, with the conda env active):
#   bash scripts/eval_quant_levels.sh Q8_0 Q4_K_M Q2_K
# Results are appended to eval/results.md, one set of rows per level.
set -euo pipefail

MODELS_DIR="$HOME/models_q/qwen3.6-27b"
LEVELS="${*:-Q8_0 Q4_K_M}"

export LLM_BASE_URL="http://localhost:8080/v1"
export LLM_API_KEY=""
export LLM_JSON_MODE="json_schema"
export LLM_MAX_TOKENS="4096"
export LLM_BATCH_SIZE="20"

for level in $LEVELS; do
  echo "=== $level ==="
  pkill -x llama-server || true
  sleep 2
  llama-server -m "$MODELS_DIR/qwen3.6-27b-$level.gguf" -ngl 99 -c 8192 -np 1 --port 8080 \
    > "llama-$level.log" 2>&1 &

  # wait until the model is loaded (up to 10 minutes)
  for _ in $(seq 1 120); do
    if curl -sf http://localhost:8080/health > /dev/null; then break; fi
    sleep 5
  done

  # llama-server ignores the model name; KASTELL uses it to label rows and caches.
  LLM_MODEL="qwen3.6-27b-$level" kastell eval run --save
done

pkill -x llama-server || true
echo "Done. See eval/results.md"
