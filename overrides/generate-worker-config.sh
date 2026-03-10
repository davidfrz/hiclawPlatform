#!/bin/bash
# generate-worker-config.sh - Generate Worker openclaw.json (OVERRIDE)
# Changes from original:
#   - Use "hiclaw-manager" Docker DNS alias instead of external IP for
#     Matrix homeserver connection (workers on same Docker network)
#   - AI gateway also uses "hiclaw-manager" hostname

set -e
source /opt/hiclaw/scripts/lib/base.sh

WORKER_NAME="$1"
WORKER_MATRIX_TOKEN="$2"
WORKER_GATEWAY_KEY="$3"
MODEL_NAME="${4:-${HICLAW_DEFAULT_MODEL:-qwen3.5-plus}}"
MODEL_NAME="${MODEL_NAME#hiclaw-gateway/}"

if [ -z "${WORKER_NAME}" ] || [ -z "${WORKER_MATRIX_TOKEN}" ] || [ -z "${WORKER_GATEWAY_KEY}" ]; then
    echo "Usage: generate-worker-config.sh <WORKER_NAME> <MATRIX_TOKEN> <GATEWAY_KEY> [MODEL_ID]"
    exit 1
fi

MATRIX_DOMAIN="${HICLAW_MATRIX_DOMAIN:-matrix-local.hiclaw.io:8080}"
AI_GATEWAY_DOMAIN="${HICLAW_AI_GATEWAY_DOMAIN:-aigw-local.hiclaw.io}"
ADMIN_USER="${HICLAW_ADMIN_USER:-admin}"

# Matrix Domain for user IDs (keep original port like :19013)
MATRIX_DOMAIN_FOR_ID="${MATRIX_DOMAIN}"

# >>> OVERRIDE: Use Docker network alias "hiclaw-manager" for server connection
# Workers connect to Tuwunel directly on port 6167 via the Docker network
MATRIX_SERVER_HOST="hiclaw-manager"
MATRIX_SERVER_PORT="6167"

case "${MODEL_NAME}" in
    gpt-5.3-codex|gpt-5-mini|gpt-5-nano)
        CTX=400000; MAX=128000 ;;
    claude-opus-4-6)
        CTX=1000000; MAX=128000 ;;
    claude-sonnet-4-6)
        CTX=1000000; MAX=64000 ;;
    claude-haiku-4-5)
        CTX=200000; MAX=64000 ;;
    qwen3.5-plus)
        CTX=960000; MAX=64000 ;;
    deepseek-chat|deepseek-reasoner|kimi-k2.5)
        CTX=256000; MAX=128000 ;;
    glm-5|MiniMax-M2.5)
        CTX=200000; MAX=128000 ;;
    *)
        CTX=200000; MAX=128000 ;;
esac

GATEWAY_AUTH_TOKEN=$(openssl rand -hex 32)

export WORKER_NAME
export WORKER_GATEWAY_AUTH_TOKEN="${GATEWAY_AUTH_TOKEN}"
export WORKER_MATRIX_TOKEN
export WORKER_GATEWAY_KEY
# >>> OVERRIDE: Use Docker alias for Matrix server connection
export HICLAW_MATRIX_SERVER="http://${MATRIX_SERVER_HOST}:${MATRIX_SERVER_PORT}"
export HICLAW_MATRIX_DOMAIN="${MATRIX_DOMAIN_FOR_ID}"
# AI gateway keeps using aigw-local.hiclaw.io (Higress routes by Host header)
# Workers already have ExtraHosts mapping this domain to manager IP
export HICLAW_AI_GATEWAY="http://${AI_GATEWAY_DOMAIN}:8080"
export HICLAW_ADMIN_USER="${ADMIN_USER}"
export HICLAW_DEFAULT_MODEL="${MODEL_NAME}"
export MODEL_REASONING=true
export MODEL_CONTEXT_WINDOW="${CTX}"
export MODEL_MAX_TOKENS="${MAX}"

OUTPUT_DIR="/root/hiclaw-fs/agents/${WORKER_NAME}"
mkdir -p "${OUTPUT_DIR}"

envsubst < /opt/hiclaw/agent/skills/worker-management/references/worker-openclaw.json.tmpl > "${OUTPUT_DIR}/openclaw.json"

log "Generated ${OUTPUT_DIR}/openclaw.json (model=${MODEL_NAME}, ctx=${CTX}, max=${MAX}, server=${MATRIX_SERVER_HOST})"
