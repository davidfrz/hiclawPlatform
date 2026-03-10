import os
import secrets
import shutil
import logging
import docker
from pathlib import Path
from app.config import TENANTS_DIR, MANAGER_IMAGE, WORKER_IMAGE, PLATFORM_EXTERNAL_HOST, DATA_DIR, HOST_DATA_DIR

logger = logging.getLogger(__name__)

# Port allocation: each tenant gets a block of 10 ports
# Tenant 1: 19010-19019, Tenant 2: 19020-19029, etc.
PORT_BASE = 19000
PORT_BLOCK = 10

PORT_GATEWAY = 0     # Higress gateway (8080)
PORT_CONSOLE = 1     # Higress console (8001)
PORT_ELEMENT = 2     # Element Web (8088)
PORT_MATRIX  = 3     # Tuwunel Matrix API (6167) - direct access, no CORS issues


def _gen_password() -> str:
    return secrets.token_hex(16)


def _gen_token() -> str:
    return secrets.token_hex(32)


def get_tenant_ports(tenant_id: int) -> dict:
    base = PORT_BASE + tenant_id * PORT_BLOCK
    return {
        "gateway": base + PORT_GATEWAY,
        "console": base + PORT_CONSOLE,
        "element": base + PORT_ELEMENT,
        "matrix": base + PORT_MATRIX,
    }


def provision_tenant(user_id: int, username: str) -> dict:
    tenant_id = str(user_id)

    admin_password = _gen_password()
    registration_token = _gen_token()
    manager_gateway_key = _gen_token()
    minio_password = _gen_password()

    workspace = TENANTS_DIR / tenant_id / "manager"
    workspace.mkdir(parents=True, exist_ok=True)

    # Clear stale Tuwunel database so fresh credentials get registered.
    tuwunel_db = TENANTS_DIR / tenant_id / "data" / "tuwunel"
    if tuwunel_db.exists():
        shutil.rmtree(tuwunel_db)

    # Remove old openclaw.json so it gets regenerated from template
    # with the correct admin username and matrix domain in allowFrom.
    openclaw_json = workspace / "openclaw.json"
    if openclaw_json.exists():
        openclaw_json.unlink()

    # Remove Higress setup marker so consumers get recreated with new keys.
    higress_marker = TENANTS_DIR / tenant_id / "data" / ".higress-setup-done"
    if higress_marker.exists():
        higress_marker.unlink()

    ports = get_tenant_ports(user_id)

    return {
        "admin_user": username,
        "admin_password": admin_password,
        "registration_token": registration_token,
        "manager_gateway_key": manager_gateway_key,
        "minio_password": minio_password,
        "port_gateway": ports["gateway"],
        "port_console": ports["console"],
        "port_element": ports["element"],
    }


def _ensure_tenant_network(client, tenant_id: str) -> str:
    """Create (or reuse) a Docker network for tenant ↔ worker communication."""
    net_name = f"hiclaw-tenant-{tenant_id}-net"
    try:
        client.networks.get(net_name)
    except docker.errors.NotFound:
        client.networks.create(net_name, driver="bridge")
        logger.info(f"Created Docker network: {net_name}")
    return net_name


def start_tenant_container(
    tenant_id: str,
    tenant_data: dict,
    llm_provider: str = "",
    llm_api_key: str = "",
    llm_base_url: str = "",
    default_model: str = "",
    feishu_app_id: str = "",
    feishu_app_secret: str = "",
) -> str:
    client = docker.from_env()
    container_name = f"hiclaw-tenant-{tenant_id}"

    try:
        old = client.containers.get(container_name)
        old.stop(timeout=10)
        old.remove()
    except docker.errors.NotFound:
        pass

    # Use HOST_DATA_DIR for Docker volume mounts — these paths must be valid
    # on the Docker host, not inside the platform container.
    host_tenants = HOST_DATA_DIR / "tenants"
    host_overrides = HOST_DATA_DIR / "overrides"
    workspace_path = str(host_tenants / tenant_id / "manager")
    data_path = str(host_tenants / tenant_id / "data")
    # Create dirs using container-internal path (DATA_DIR maps to HOST_DATA_DIR on host)
    os.makedirs(str(TENANTS_DIR / tenant_id / "data"), exist_ok=True)

    ports = get_tenant_ports(int(tenant_id))

    # External domain for Matrix - point to Tuwunel directly (port 6167)
    # to avoid Higress CORS issues with cross-origin browser requests
    matrix_domain = f"{PLATFORM_EXTERNAL_HOST}:{ports['matrix']}"

    # Internal domain aliases (used by Higress routes inside the container)
    matrix_client_domain = f"matrix-client-local.hiclaw.io"
    ai_gateway_domain = f"aigw-local.hiclaw.io"
    fs_domain = f"fs-local.hiclaw.io"

    # Create per-tenant Docker network so workers can reach manager via DNS alias
    tenant_network = _ensure_tenant_network(client, tenant_id)

    container = client.containers.run(
        image=MANAGER_IMAGE,
        name=container_name,
        detach=True,
        restart_policy={"Name": "unless-stopped"},
        ulimits=[docker.types.Ulimit(name="nofile", soft=65535, hard=65535)],
        mem_limit="4g",
        nano_cpus=2_000_000_000,  # 2 CPU cores
        working_dir="/root/manager-workspace",
        environment={
            "HOME": "/root/manager-workspace",
            # Admin credentials
            "HICLAW_ADMIN_USER": tenant_data["admin_user"],
            "HICLAW_ADMIN_PASSWORD": tenant_data["admin_password"],
            "HICLAW_REGISTRATION_TOKEN": tenant_data["registration_token"],
            "HICLAW_MANAGER_GATEWAY_KEY": tenant_data["manager_gateway_key"],
            # MinIO credentials
            "HICLAW_MINIO_USER": tenant_data["admin_user"],
            "HICLAW_MINIO_PASSWORD": tenant_data.get("minio_password", tenant_data["admin_password"]),
            # LLM configuration
            "HICLAW_LLM_PROVIDER": llm_provider or "openai-compat",
            "HICLAW_LLM_API_KEY": llm_api_key or "not-configured",
            "HICLAW_OPENAI_BASE_URL": llm_base_url,
            "HICLAW_DEFAULT_MODEL": default_model or "qwen3.5-plus",
            # Domain configuration
            "HICLAW_MATRIX_DOMAIN": matrix_domain,
            "HICLAW_MATRIX_CLIENT_DOMAIN": matrix_client_domain,
            "HICLAW_AI_GATEWAY_DOMAIN": ai_gateway_domain,
            "HICLAW_FS_DOMAIN": fs_domain,
            # Worker image for spawning workers
            "HICLAW_WORKER_IMAGE": WORKER_IMAGE,
            # Tenant isolation — ID in worker container names, network for DNS
            "HICLAW_TENANT_ID": tenant_id,
            "HICLAW_TENANT_NETWORK": tenant_network,
            # Feishu integration (empty = disabled)
            "HICLAW_FEISHU_APP_ID": feishu_app_id,
            "HICLAW_FEISHU_APP_SECRET": feishu_app_secret,
            # Misc
            "TZ": "Asia/Shanghai",
        },
        ports={
            "8080/tcp": ports["gateway"],
            "8001/tcp": ports["console"],
            "8088/tcp": ports["element"],
            "6167/tcp": ports["matrix"],
        },
        volumes={
            workspace_path: {"bind": "/root/manager-workspace", "mode": "rw"},
            data_path: {"bind": "/data", "mode": "rw"},
            "/var/run/docker.sock": {"bind": "/var/run/docker.sock", "mode": "rw"},
            str(host_overrides / "start-element-web.sh"): {
                "bind": "/opt/hiclaw/scripts/init/start-element-web.sh",
                "mode": "ro",
            },
            str(host_overrides / "container-api.sh"): {
                "bind": "/opt/hiclaw/scripts/lib/container-api.sh",
                "mode": "ro",
            },
            str(host_overrides / "generate-worker-config.sh"): {
                "bind": "/opt/hiclaw/agent/skills/worker-management/scripts/generate-worker-config.sh",
                "mode": "ro",
            },
            str(host_overrides / "start-manager-agent.sh"): {
                "bind": "/opt/hiclaw/scripts/init/start-manager-agent.sh",
                "mode": "ro",
            },
            str(host_overrides / "manager-openclaw.json.tmpl"): {
                "bind": "/opt/hiclaw/configs/manager-openclaw.json.tmpl",
                "mode": "ro",
            },
            str(host_overrides / "worker-management-SKILL.md"): {
                "bind": "/opt/hiclaw/agent/skills/worker-management/SKILL.md",
                "mode": "ro",
            },
        },
    )

    # Connect manager to tenant network with alias "hiclaw-manager"
    # so workers can reach it by hostname instead of IP
    net = client.networks.get(tenant_network)
    net.connect(container, aliases=["hiclaw-manager"])

    return container.id


def stop_tenant_container(tenant_id: str):
    client = docker.from_env()
    try:
        container = client.containers.get(f"hiclaw-tenant-{tenant_id}")
        container.stop(timeout=10)
        container.remove()
    except docker.errors.NotFound:
        pass


def get_tenant_container_status(tenant_id: str) -> str:
    client = docker.from_env()
    try:
        container = client.containers.get(f"hiclaw-tenant-{tenant_id}")
        return container.status
    except docker.errors.NotFound:
        return "not_found"
