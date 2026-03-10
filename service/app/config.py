import os
from pathlib import Path

DATA_DIR = Path(os.getenv("HICLAW_DATA_DIR", "/mnt/pool/hiclaw"))
# When platform runs in a container, DATA_DIR is the container-internal path (e.g. /data).
# HOST_DATA_DIR is the real host path needed for Docker volume mounts on tenant containers.
HOST_DATA_DIR = Path(os.getenv("HICLAW_HOST_DATA_DIR", str(DATA_DIR)))
PLATFORM_DIR = DATA_DIR / "platform"
TENANTS_DIR = DATA_DIR / "tenants"
DB_PATH = PLATFORM_DIR / "platform.db"

JWT_SECRET = os.getenv("PLATFORM_JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

SHARED_INFRA_HOST = os.getenv("SHARED_INFRA_HOST", "hiclaw-shared")
TUWUNEL_URL = f"http://{SHARED_INFRA_HOST}:6167"
MINIO_URL = f"http://{SHARED_INFRA_HOST}:9000"
HIGRESS_CONSOLE_URL = f"http://{SHARED_INFRA_HOST}:8001"
HIGRESS_GATEWAY_URL = f"http://{SHARED_INFRA_HOST}:8080"

HICLAW_ADMIN_USER = os.getenv("HICLAW_ADMIN_USER", "admin")
HICLAW_ADMIN_PASSWORD = os.getenv("HICLAW_ADMIN_PASSWORD", "")
HICLAW_REGISTRATION_TOKEN = os.getenv("HICLAW_REGISTRATION_TOKEN", "")
HICLAW_MINIO_USER = os.getenv("HICLAW_MINIO_USER", "admin")
HICLAW_MINIO_PASSWORD = os.getenv("HICLAW_MINIO_PASSWORD", "")
HICLAW_MATRIX_DOMAIN = os.getenv("HICLAW_MATRIX_DOMAIN", "matrix.hiclaw.local:8080")

PLATFORM_EXTERNAL_HOST = os.getenv("PLATFORM_EXTERNAL_HOST", "127.0.0.1")

ENCRYPTION_KEY = os.getenv("PLATFORM_ENCRYPTION_KEY", JWT_SECRET)

MANAGER_IMAGE = os.getenv("HICLAW_MANAGER_IMAGE", "higress-registry.cn-hangzhou.cr.aliyuncs.com/higress/hiclaw-manager:latest")
WORKER_IMAGE = os.getenv("HICLAW_WORKER_IMAGE", "higress-registry.cn-hangzhou.cr.aliyuncs.com/higress/hiclaw-worker:latest")


def validate_config():
    """Validate required config on startup."""
    missing = []
    if not JWT_SECRET:
        missing.append("PLATFORM_JWT_SECRET")
    if not PLATFORM_EXTERNAL_HOST or PLATFORM_EXTERNAL_HOST == "127.0.0.1":
        missing.append("PLATFORM_EXTERNAL_HOST")
    if missing:
        import warnings
        warnings.warn(f"Missing required config: {', '.join(missing)}. Run scripts/init.sh first.")
