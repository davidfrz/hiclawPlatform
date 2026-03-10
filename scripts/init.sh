#!/bin/bash
# init.sh — Generate secrets and populate .env for HiClaw Platform
set -e

ENV_FILE=".env"

if [ ! -f "${ENV_FILE}" ]; then
    echo "ERROR: .env file not found. Run 'cp .env.example .env' first."
    exit 1
fi

gen_secret() { openssl rand -hex "$1"; }

# Check if PLATFORM_EXTERNAL_HOST is set
HOST=$(grep -E '^PLATFORM_EXTERNAL_HOST=' "${ENV_FILE}" | cut -d= -f2-)
if [ -z "${HOST}" ] || [ "${HOST}" = "your-server-ip" ]; then
    echo "ERROR: Set PLATFORM_EXTERNAL_HOST in .env before running init.sh"
    exit 1
fi

echo "Generating secrets for HiClaw Platform..."

# Generate secrets
ADMIN_PASS=$(gen_secret 16)
JWT_SECRET=$(gen_secret 32)
HICLAW_ADMIN_PASS=$(gen_secret 16)
REG_TOKEN=$(gen_secret 32)
MINIO_PASS=$(gen_secret 16)

# Write to .env (append if not already present, replace if commented out)
update_env() {
    local key="$1" val="$2"
    if grep -qE "^${key}=" "${ENV_FILE}"; then
        sed -i.bak "s|^${key}=.*|${key}=${val}|" "${ENV_FILE}"
    elif grep -qE "^#\s*${key}=" "${ENV_FILE}"; then
        sed -i.bak "s|^#\s*${key}=.*|${key}=${val}|" "${ENV_FILE}"
    else
        echo "${key}=${val}" >> "${ENV_FILE}"
    fi
}

update_env "PLATFORM_ADMIN_PASSWORD" "${ADMIN_PASS}"
update_env "PLATFORM_JWT_SECRET" "${JWT_SECRET}"
update_env "HICLAW_ADMIN_USER" "admin"
update_env "HICLAW_ADMIN_PASSWORD" "${HICLAW_ADMIN_PASS}"
update_env "HICLAW_REGISTRATION_TOKEN" "${REG_TOKEN}"
update_env "HICLAW_MINIO_PASSWORD" "${MINIO_PASS}"

rm -f "${ENV_FILE}.bak"

echo ""
echo "Secrets generated and written to .env"
echo ""
echo "  Platform Admin:  admin / ${ADMIN_PASS}"
echo "  External Host:   ${HOST}"
echo ""
echo "Next: docker compose up -d"
