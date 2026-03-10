from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.database import get_db
from app.auth import decode_token
from app.crypto import encrypt_api_key, decrypt_api_key
from app.tenant_provisioner import (
    provision_tenant, start_tenant_container,
    stop_tenant_container, get_tenant_container_status,
)

router = APIRouter()
security = HTTPBearer()


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = decode_token(credentials.credentials)
        return {"user_id": int(payload["sub"]), "username": payload["username"]}
    except Exception:
        raise HTTPException(401, "Invalid token")


class SetupLLMRequest(BaseModel):
    llm_provider: str
    llm_api_key: str
    llm_base_url: str = ""
    default_model: str = ""


class SetupFeishuRequest(BaseModel):
    feishu_app_id: str
    feishu_app_secret: str


@router.post("/provision")
def provision(user=Depends(get_current_user)):
    db = get_db()
    existing = db.execute(
        "SELECT id FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if existing:
        db.close()
        raise HTTPException(409, "Tenant already provisioned")

    try:
        result = provision_tenant(user["user_id"], user["username"])
    except Exception as e:
        db.close()
        raise HTTPException(500, f"Provisioning failed: {str(e)}")

    db.execute(
        """INSERT INTO tenants
        (user_id, admin_user, admin_password, registration_token,
         manager_gateway_key, minio_password, port_gateway, port_console,
         port_element, container_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'provisioned')""",
        (
            user["user_id"], result["admin_user"], result["admin_password"],
            result["registration_token"], result["manager_gateway_key"],
            result["minio_password"],
            result["port_gateway"], result["port_console"], result["port_element"],
        ),
    )
    db.commit()
    db.close()

    return {
        "status": "provisioned",
        "admin_user": result["admin_user"],
        "port_element": result["port_element"],
    }


@router.post("/reprovision")
def reprovision(user=Depends(get_current_user)):
    """Re-provision tenant: stop container, clear stale data, generate fresh credentials."""
    db = get_db()
    existing = db.execute(
        "SELECT id FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if not existing:
        db.close()
        raise HTTPException(404, "No tenant to reprovision. Call /provision first.")

    # Stop running container if any
    stop_tenant_container(str(user["user_id"]))

    # Re-provision with fresh credentials (clears Tuwunel DB)
    try:
        result = provision_tenant(user["user_id"], user["username"])
    except Exception as e:
        db.close()
        raise HTTPException(500, f"Re-provisioning failed: {str(e)}")

    db.execute(
        """UPDATE tenants SET
        admin_user=?, admin_password=?, registration_token=?,
        manager_gateway_key=?, minio_password=?,
        port_gateway=?, port_console=?,
        port_element=?, container_id=NULL, container_status='provisioned'
        WHERE user_id=?""",
        (
            result["admin_user"], result["admin_password"],
            result["registration_token"], result["manager_gateway_key"],
            result["minio_password"],
            result["port_gateway"], result["port_console"], result["port_element"],
            user["user_id"],
        ),
    )
    db.commit()
    db.close()

    return {
        "status": "reprovisioned",
        "admin_user": result["admin_user"],
        "port_element": result["port_element"],
    }


@router.post("/llm")
def setup_llm(req: SetupLLMRequest, user=Depends(get_current_user)):
    db = get_db()
    tenant = db.execute(
        "SELECT id FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "Tenant not provisioned. Call /provision first.")

    encrypted_key = encrypt_api_key(req.llm_api_key)
    db.execute(
        """UPDATE tenants SET
        llm_provider=?, llm_api_key_encrypted=?,
        llm_base_url=?, default_model=?
        WHERE user_id=?""",
        (req.llm_provider, encrypted_key, req.llm_base_url,
         req.default_model, user["user_id"]),
    )
    db.commit()
    db.close()
    return {"status": "llm_configured"}


@router.post("/feishu")
def setup_feishu(req: SetupFeishuRequest, user=Depends(get_current_user)):
    db = get_db()
    tenant = db.execute(
        "SELECT id FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "Tenant not provisioned. Call /provision first.")

    encrypted_secret = encrypt_api_key(req.feishu_app_secret)
    db.execute(
        "UPDATE tenants SET feishu_app_id=?, feishu_app_secret_encrypted=? WHERE user_id=?",
        (req.feishu_app_id, encrypted_secret, user["user_id"]),
    )
    db.commit()
    db.close()
    return {"status": "feishu_configured"}


@router.delete("/feishu")
def remove_feishu(user=Depends(get_current_user)):
    db = get_db()
    db.execute(
        "UPDATE tenants SET feishu_app_id=NULL, feishu_app_secret_encrypted=NULL WHERE user_id=?",
        (user["user_id"],),
    )
    db.commit()
    db.close()
    return {"status": "feishu_removed"}


@router.post("/start")
def start(user=Depends(get_current_user)):
    db = get_db()
    tenant = db.execute(
        "SELECT * FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "Tenant not provisioned. Call /provision first.")

    if not tenant["llm_api_key_encrypted"]:
        db.close()
        raise HTTPException(400, "Configure LLM API key first via /llm")

    api_key = decrypt_api_key(tenant["llm_api_key_encrypted"])

    feishu_app_id = tenant["feishu_app_id"] or ""
    feishu_app_secret = ""
    if tenant["feishu_app_secret_encrypted"]:
        feishu_app_secret = decrypt_api_key(tenant["feishu_app_secret_encrypted"])

    try:
        container_id = start_tenant_container(
            str(user["user_id"]),
            dict(tenant),
            llm_provider=tenant["llm_provider"] or "openai-compat",
            llm_api_key=api_key,
            llm_base_url=tenant["llm_base_url"] or "",
            default_model=tenant["default_model"] or "",
            feishu_app_id=feishu_app_id,
            feishu_app_secret=feishu_app_secret,
        )
    except Exception as e:
        db.close()
        raise HTTPException(500, f"Failed to start container: {str(e)}")

    db.execute(
        "UPDATE tenants SET container_id=?, container_status='running' WHERE user_id=?",
        (container_id, user["user_id"]),
    )
    db.commit()
    db.close()
    return {"status": "running", "container_id": container_id}


@router.post("/stop")
def stop(user=Depends(get_current_user)):
    db = get_db()
    tenant = db.execute(
        "SELECT * FROM tenants WHERE user_id = ?", (user["user_id"],)
    ).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "No tenant found")

    stop_tenant_container(str(user["user_id"]))

    db.execute(
        "UPDATE tenants SET container_status='stopped', container_id=NULL WHERE user_id=?",
        (user["user_id"],),
    )
    db.commit()
    db.close()
    return {"status": "stopped"}


@router.get("/status")
def status(user=Depends(get_current_user)):
    db = get_db()
    tenant = db.execute(
        """SELECT container_status, admin_user, admin_password,
        port_gateway, port_console, port_element,
        llm_provider, default_model, feishu_app_id
        FROM tenants WHERE user_id = ?""",
        (user["user_id"],),
    ).fetchone()
    db.close()
    if not tenant:
        return {"status": "not_provisioned"}

    result = dict(tenant)
    result["tenant_id"] = str(user["user_id"])

    # Check actual container status
    actual_status = get_tenant_container_status(str(user["user_id"]))
    if result["container_status"] == "running" and actual_status != "running":
        result["container_status"] = actual_status

    return result
