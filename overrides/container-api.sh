#!/bin/bash
# container-api.sh - Container runtime API helper (OVERRIDE)
# Changes from original:
#   - After creating a worker container, connect it to HICLAW_TENANT_NETWORK
#     so workers can reach the manager via Docker DNS alias "hiclaw-manager"
#   - Worker container prefix includes tenant ID for multi-tenant isolation

CONTAINER_SOCKET="${HICLAW_CONTAINER_SOCKET:-/var/run/docker.sock}"
CONTAINER_API_BASE="http://localhost"
WORKER_IMAGE="${HICLAW_WORKER_IMAGE:-hiclaw/worker-agent:latest}"
# Include tenant ID in prefix to avoid cross-tenant name collisions
WORKER_CONTAINER_PREFIX="hiclaw-t${HICLAW_TENANT_ID:-0}-worker-"

_log() {
    echo "[hiclaw-container $(date '+%Y-%m-%d %H:%M:%S')] $1"
}

_api() {
    local method="$1"
    local path="$2"
    local data="$3"
    if [ -n "${data}" ]; then
        curl -s --unix-socket "${CONTAINER_SOCKET}" \
            -X "${method}" \
            -H 'Content-Type: application/json' \
            -d "${data}" \
            "${CONTAINER_API_BASE}${path}"
    else
        curl -s --unix-socket "${CONTAINER_SOCKET}" \
            -X "${method}" \
            "${CONTAINER_API_BASE}${path}"
    fi
}

_api_code() {
    local method="$1"
    local path="$2"
    local data="$3"
    if [ -n "${data}" ]; then
        curl -s -o /dev/null -w '%{http_code}' --unix-socket "${CONTAINER_SOCKET}" \
            -X "${method}" \
            -H 'Content-Type: application/json' \
            -d "${data}" \
            "${CONTAINER_API_BASE}${path}"
    else
        curl -s -o /dev/null -w '%{http_code}' --unix-socket "${CONTAINER_SOCKET}" \
            -X "${method}" \
            "${CONTAINER_API_BASE}${path}"
    fi
}

container_api_available() {
    if [ ! -S "${CONTAINER_SOCKET}" ]; then
        return 1
    fi
    local version
    version=$(_api GET /version 2>/dev/null)
    if echo "${version}" | grep -q '"ApiVersion"' 2>/dev/null; then
        return 0
    fi
    return 1
}

container_get_manager_ip() {
    hostname -I 2>/dev/null | awk '{print $1}'
}

# Connect a container to the tenant network (if configured)
_connect_to_tenant_network() {
    local container_id="$1"
    local network="${HICLAW_TENANT_NETWORK:-}"
    if [ -z "${network}" ]; then
        return 0
    fi
    _log "Connecting container to network: ${network}"
    local connect_resp
    connect_resp=$(_api POST "/networks/${network}/connect" \
        "{\"Container\":\"${container_id}\"}")
    if echo "${connect_resp}" | grep -q '"message"' 2>/dev/null; then
        _log "WARNING: Network connect response: ${connect_resp}"
    else
        _log "Connected to network ${network}"
    fi
}

container_create_worker() {
    local worker_name="$1"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    local manager_ip
    manager_ip=$(container_get_manager_ip)

    if [ -z "${manager_ip}" ]; then
        _log "ERROR: Cannot determine Manager container IP"
        return 1
    fi

    local fs_domain="${HICLAW_FS_DOMAIN%%:*}"
    local fs_endpoint="http://${fs_domain}:8080"
    local fs_access_key="${2:-${HICLAW_MINIO_USER:-${HICLAW_ADMIN_USER:-admin}}}"
    local fs_secret_key="${3:-${HICLAW_MINIO_PASSWORD:-${HICLAW_ADMIN_PASSWORD:-admin}}}"
    local extra_env="${4:-[]}"

    # Build ExtraHosts for local domains
    local extra_hosts=""
    local matrix_host="${HICLAW_MATRIX_DOMAIN%%:*}"
    local matrix_client_host="${HICLAW_MATRIX_CLIENT_DOMAIN:-matrix-client-local.hiclaw.io}"
    local ai_gw_host="${HICLAW_AI_GATEWAY_DOMAIN:-aigw-local.hiclaw.io}"
    local fs_host="${HICLAW_FS_DOMAIN:-fs-local.hiclaw.io}"

    for h in "${matrix_host}" "${matrix_client_host}" "${ai_gw_host}" "${fs_host}"; do
        if [[ "${h}" == *-local.hiclaw.io ]]; then
            extra_hosts="${extra_hosts}\"${h}:${manager_ip}\","
        fi
    done
    extra_hosts="${extra_hosts%,}"

    _log "Creating Worker container: ${container_name}"
    _log "  Image: ${WORKER_IMAGE}"
    _log "  FS endpoint: ${fs_endpoint}"
    _log "  Manager IP: ${manager_ip}"

    # Remove existing container with same name (if any)
    local existing
    existing=$(_api GET "/containers/${container_name}/json" 2>/dev/null)
    if echo "${existing}" | grep -q '"Id"' 2>/dev/null; then
        _log "Removing existing container: ${container_name}"
        _api DELETE "/containers/${container_name}?force=true" > /dev/null 2>&1
        sleep 1
    fi

    local host_config="{}"
    if [ -n "${extra_hosts}" ]; then
        host_config="{\"ExtraHosts\":[${extra_hosts}]}"
        _log "  ExtraHosts: ${extra_hosts}"
    fi

    local worker_home="/root/hiclaw-fs/agents/${worker_name}"

    local base_env='["HOME='"${worker_home}"'","HICLAW_WORKER_NAME='"${worker_name}"'","HICLAW_FS_ENDPOINT='"${fs_endpoint}"'","HICLAW_FS_ACCESS_KEY='"${fs_access_key}"'","HICLAW_FS_SECRET_KEY='"${fs_secret_key}"'"]'

    local all_env
    if [ "${extra_env}" != "[]" ] && [ -n "${extra_env}" ]; then
        all_env=$(echo "${base_env} ${extra_env}" | jq -s 'add')
    else
        all_env="${base_env}"
    fi

    local create_payload
    create_payload=$(cat <<PAYLOAD
{
    "Image": "${WORKER_IMAGE}",
    "Env": ${all_env},
    "WorkingDir": "${worker_home}",
    "HostConfig": ${host_config}
}
PAYLOAD
)

    local create_resp
    create_resp=$(_api POST "/containers/create?name=${container_name}" "${create_payload}")
    local container_id
    container_id=$(echo "${create_resp}" | jq -r '.Id // empty' 2>/dev/null)

    if [ -z "${container_id}" ]; then
        _log "ERROR: Failed to create container. Response: ${create_resp}"
        return 1
    fi

    _log "Container created: ${container_id:0:12}"

    # >>> OVERRIDE: Connect worker to tenant network for DNS resolution
    _connect_to_tenant_network "${container_id}"

    # Start the container
    local start_code
    start_code=$(_api_code POST "/containers/${container_id}/start")
    if [ "${start_code}" != "204" ] && [ "${start_code}" != "304" ]; then
        _log "ERROR: Failed to start container (HTTP ${start_code})"
        return 1
    fi

    _log "Worker container ${container_name} started successfully"
    echo "${container_id}"
    return 0
}

container_start_worker() {
    local worker_name="$1"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    local code
    code=$(_api_code POST "/containers/${container_name}/start")
    if [ "${code}" = "204" ] || [ "${code}" = "304" ]; then
        _log "Worker ${container_name} started"
        return 0
    fi
    _log "WARNING: Start returned HTTP ${code}"
    return 1
}

container_stop_worker() {
    local worker_name="$1"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    local code
    code=$(_api_code POST "/containers/${container_name}/stop?t=10")
    if [ "${code}" = "204" ] || [ "${code}" = "304" ]; then
        _log "Worker ${container_name} stopped"
        return 0
    fi
    _log "WARNING: Stop returned HTTP ${code}"
    return 1
}

container_remove_worker() {
    local worker_name="$1"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    _api DELETE "/containers/${container_name}?force=true" > /dev/null 2>&1
    _log "Worker ${container_name} removed"
}

container_logs_worker() {
    local worker_name="$1"
    local tail="${2:-50}"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    _api GET "/containers/${container_name}/logs?stdout=true&stderr=true&tail=${tail}"
}

container_status_worker() {
    local worker_name="$1"
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"
    local inspect
    inspect=$(_api GET "/containers/${container_name}/json" 2>/dev/null)
    if echo "${inspect}" | grep -q '"Id"' 2>/dev/null; then
        echo "${inspect}" | jq -r '.State.Status // "unknown"' 2>/dev/null
    else
        echo "not_found"
    fi
}

container_exec_worker() {
    local worker_name="$1"
    shift
    local container_name="${WORKER_CONTAINER_PREFIX}${worker_name}"

    local cmd_json
    cmd_json=$(jq -cn --args '$ARGS.positional' -- "$@")

    local exec_create
    exec_create=$(_api POST "/containers/${container_name}/exec" \
        "{\"AttachStdout\":true,\"AttachStderr\":true,\"Tty\":false,\"Cmd\":${cmd_json}}")

    local exec_id
    exec_id=$(echo "${exec_create}" | jq -r '.Id // empty' 2>/dev/null)

    if [ -z "${exec_id}" ]; then
        return 1
    fi

    _api POST "/exec/${exec_id}/start" '{"Detach":false,"Tty":false}'
    return 0
}

container_wait_worker_ready() {
    local worker_name="$1"
    local timeout="${2:-120}"
    local elapsed=0

    _log "Waiting for Worker ${worker_name} to be ready (timeout: ${timeout}s)..."

    while [ "${elapsed}" -lt "${timeout}" ]; do
        local cstatus
        cstatus=$(container_status_worker "${worker_name}")
        if [ "${cstatus}" != "running" ]; then
            _log "Worker container ${worker_name} stopped unexpectedly (status: ${cstatus})"
            return 1
        fi

        if container_exec_worker "${worker_name}" openclaw gateway health --json 2>/dev/null \
                | grep -q '"ok"' 2>/dev/null; then
            _log "Worker ${worker_name} is ready!"
            return 0
        fi

        sleep 5
        elapsed=$((elapsed + 5))
        _log "Waiting for Worker ${worker_name}... (${elapsed}s/${timeout}s)"
    done

    _log "Worker ${worker_name} did not become ready within ${timeout}s"
    return 1
}

container_list_workers() {
    _api GET "/containers/json?all=true&filters=%7B%22name%22%3A%5B%22${WORKER_CONTAINER_PREFIX}%22%5D%7D" 2>/dev/null | \
        jq -r '.[] | "\(.Names[0] | ltrimstr("/") | ltrimstr("'"${WORKER_CONTAINER_PREFIX}"'"))\t\(.State)\t\(.Status)"' 2>/dev/null
}
