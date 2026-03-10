import psutil
import docker
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.auth import decode_token
from app.database import get_db
from app.monitor import get_history

router = APIRouter()
security = HTTPBearer()


def get_admin_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = decode_token(credentials.credentials)
        if not payload.get("is_admin"):
            raise HTTPException(403, "Admin access required")
        return payload
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(401, "Invalid token")


@router.get("/tenants")
def list_tenants(user=Depends(get_admin_user)):
    """列出所有租户及其容器资源占用"""
    db = get_db()
    tenants = db.execute(
        """SELECT t.id, t.user_id, u.username, t.admin_user, t.container_status,
           t.port_gateway, t.port_console, t.port_element,
           t.llm_provider, t.default_model, t.created_at
        FROM tenants t JOIN users u ON t.user_id = u.id
        ORDER BY t.id"""
    ).fetchall()
    db.close()

    client = docker.from_env()
    result = []
    for t in tenants:
        info = dict(t)
        container_name = f"hiclaw-tenant-{t['user_id']}"
        try:
            c = client.containers.get(container_name)
            stats = c.stats(stream=False)
            mem_usage = stats["memory_stats"].get("usage", 0)
            mem_limit = stats["memory_stats"].get("limit", 0)
            cpu_delta = stats["cpu_stats"]["cpu_usage"]["total_usage"] - \
                        stats["precpu_stats"]["cpu_usage"]["total_usage"]
            sys_delta = stats["cpu_stats"]["system_cpu_usage"] - \
                        stats["precpu_stats"]["system_cpu_usage"]
            cpu_count = len(stats["cpu_stats"]["cpu_usage"].get("percpu_usage", [1]))
            cpu_percent = (cpu_delta / sys_delta * cpu_count * 100) if sys_delta > 0 else 0
            info["mem_usage_mb"] = round(mem_usage / 1024 / 1024)
            info["mem_limit_mb"] = round(mem_limit / 1024 / 1024)
            info["cpu_percent"] = round(cpu_percent, 1)
            info["container_status"] = c.status
        except docker.errors.NotFound:
            info["mem_usage_mb"] = 0
            info["mem_limit_mb"] = 0
            info["cpu_percent"] = 0
            info["container_status"] = "not_found"
        result.append(info)
    return {"tenants": result}


@router.get("/system")
def system_info(user=Depends(get_admin_user)):
    """服务器系统资源概览"""
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "cpu_count": psutil.cpu_count(),
        "mem_total_gb": round(mem.total / 1024**3, 1),
        "mem_used_gb": round(mem.used / 1024**3, 1),
        "mem_percent": mem.percent,
        "disk_total_gb": round(disk.total / 1024**3, 1),
        "disk_used_gb": round(disk.used / 1024**3, 1),
        "disk_percent": round(disk.used / disk.total * 100, 1),
    }


@router.get("/containers")
def list_containers(user=Depends(get_admin_user)):
    """列出所有 hiclaw 相关容器"""
    client = docker.from_env()
    containers = client.containers.list(all=True, filters={"name": "hiclaw"})
    result = []
    for c in containers:
        info = {"name": c.name, "status": c.status, "image": c.image.tags[0] if c.image.tags else ""}
        if c.status == "running":
            try:
                stats = c.stats(stream=False)
                mem = stats["memory_stats"].get("usage", 0)
                info["mem_usage_mb"] = round(mem / 1024 / 1024)
            except Exception:
                info["mem_usage_mb"] = 0
        else:
            info["mem_usage_mb"] = 0
        result.append(info)
    return {"containers": result}


@router.get("/metrics/history")
def metrics_history(hours: int = 1, user=Depends(get_admin_user)):
    return {"data": get_history(hours)}


@router.post("/tenants/{tenant_id}/stop")
def admin_stop_tenant(tenant_id: int, user=Depends(get_admin_user)):
    from app.tenant_provisioner import stop_tenant_container
    stop_tenant_container(str(tenant_id))
    db = get_db()
    db.execute(
        "UPDATE tenants SET container_status='stopped', container_id=NULL WHERE user_id=?",
        (tenant_id,),
    )
    db.commit()
    db.close()
    return {"status": "stopped"}


@router.post("/tenants/{tenant_id}/upgrade")
def admin_upgrade_tenant(tenant_id: int, user=Depends(get_admin_user)):
    """升级租户容器到最新镜像（停止 → 重建 → 启动，数据保留）"""
    from app.tenant_provisioner import stop_tenant_container, start_tenant_container
    from app.crypto import decrypt_api_key
    db = get_db()
    tenant = db.execute("SELECT * FROM tenants WHERE user_id = ?", (tenant_id,)).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "Tenant not found")
    if not tenant["llm_api_key_encrypted"]:
        db.close()
        raise HTTPException(400, "LLM not configured for this tenant")

    # 停止旧容器
    stop_tenant_container(str(tenant_id))

    # 用新镜像启动（start_tenant_container 会自动用最新的 MANAGER_IMAGE）
    api_key = decrypt_api_key(tenant["llm_api_key_encrypted"])
    feishu_app_id = tenant["feishu_app_id"] or ""
    feishu_app_secret = ""
    if tenant["feishu_app_secret_encrypted"]:
        feishu_app_secret = decrypt_api_key(tenant["feishu_app_secret_encrypted"])
    container_id = start_tenant_container(
        str(tenant_id), dict(tenant),
        llm_provider=tenant["llm_provider"] or "openai-compat",
        llm_api_key=api_key,
        llm_base_url=tenant["llm_base_url"] or "",
        default_model=tenant["default_model"] or "",
        feishu_app_id=feishu_app_id,
        feishu_app_secret=feishu_app_secret,
    )
    db.execute(
        "UPDATE tenants SET container_id=?, container_status='running' WHERE user_id=?",
        (container_id, tenant_id),
    )
    db.commit()
    db.close()
    return {"status": "upgraded", "container_id": container_id}


@router.post("/tenants/upgrade-all")
def admin_upgrade_all_tenants(user=Depends(get_admin_user)):
    """批量升级所有运行中的租户容器"""
    from app.tenant_provisioner import stop_tenant_container, start_tenant_container
    from app.crypto import decrypt_api_key
    db = get_db()
    tenants = db.execute(
        "SELECT * FROM tenants WHERE container_status = 'running'"
    ).fetchall()

    results = []
    for tenant in tenants:
        tid = str(tenant["user_id"])
        try:
            stop_tenant_container(tid)
            if not tenant["llm_api_key_encrypted"]:
                results.append({"tenant_id": tid, "status": "skipped", "reason": "no LLM config"})
                continue
            api_key = decrypt_api_key(tenant["llm_api_key_encrypted"])
            feishu_app_id = tenant["feishu_app_id"] or ""
            feishu_app_secret = ""
            if tenant["feishu_app_secret_encrypted"]:
                feishu_app_secret = decrypt_api_key(tenant["feishu_app_secret_encrypted"])
            container_id = start_tenant_container(
                tid, dict(tenant),
                llm_provider=tenant["llm_provider"] or "openai-compat",
                llm_api_key=api_key,
                llm_base_url=tenant["llm_base_url"] or "",
                default_model=tenant["default_model"] or "",
                feishu_app_id=feishu_app_id,
                feishu_app_secret=feishu_app_secret,
            )
            db.execute(
                "UPDATE tenants SET container_id=?, container_status='running' WHERE user_id=?",
                (container_id, tenant["user_id"]),
            )
            results.append({"tenant_id": tid, "status": "upgraded"})
        except Exception as e:
            results.append({"tenant_id": tid, "status": "failed", "error": str(e)})

    db.commit()
    db.close()
    return {"results": results}


@router.delete("/tenants/{tenant_id}")
def admin_delete_tenant(tenant_id: int, user=Depends(get_admin_user)):
    """彻底删除租户：停止容器 + 删除 Docker 网络 + 清除数据目录 + 从数据库移除"""
    import shutil
    from pathlib import Path
    from app.tenant_provisioner import stop_tenant_container
    from app.config import TENANTS_DIR

    # 1. 停止并删除容器
    stop_tenant_container(str(tenant_id))

    # 2. 停止并删除租户网络上的所有容器（包括 worker）
    client = docker.from_env()
    net_name = f"hiclaw-tenant-{tenant_id}-net"
    try:
        net = client.networks.get(net_name)
        # 断开并删除网络上的所有容器
        net_info = net.attrs.get("Containers", {})
        for cid in list(net_info.keys()):
            try:
                c = client.containers.get(cid)
                net.disconnect(c, force=True)
                c.stop(timeout=5)
                c.remove(force=True)
            except Exception:
                pass
        net.remove()
    except docker.errors.NotFound:
        pass

    # 4. 删除租户数据目录
    tenant_dir = TENANTS_DIR / str(tenant_id)
    if tenant_dir.exists():
        shutil.rmtree(tenant_dir, ignore_errors=True)

    # 5. 从数据库删除租户记录和用户记录
    db = get_db()
    tenant = db.execute("SELECT user_id FROM tenants WHERE user_id = ?", (tenant_id,)).fetchone()
    if tenant:
        db.execute("DELETE FROM tenants WHERE user_id = ?", (tenant_id,))
        db.execute("DELETE FROM users WHERE id = ?", (tenant_id,))
        db.commit()
    db.close()

    return {"status": "deleted", "tenant_id": tenant_id}


@router.post("/tenants/{tenant_id}/start")
def admin_start_tenant(tenant_id: int, user=Depends(get_admin_user)):
    from app.tenant_provisioner import start_tenant_container
    from app.crypto import decrypt_api_key
    db = get_db()
    tenant = db.execute("SELECT * FROM tenants WHERE user_id = ?", (tenant_id,)).fetchone()
    if not tenant:
        db.close()
        raise HTTPException(404, "Tenant not found")
    if not tenant["llm_api_key_encrypted"]:
        db.close()
        raise HTTPException(400, "LLM not configured for this tenant")
    api_key = decrypt_api_key(tenant["llm_api_key_encrypted"])
    feishu_app_id = tenant["feishu_app_id"] or ""
    feishu_app_secret = ""
    if tenant["feishu_app_secret_encrypted"]:
        feishu_app_secret = decrypt_api_key(tenant["feishu_app_secret_encrypted"])
    container_id = start_tenant_container(
        str(tenant_id), dict(tenant),
        llm_provider=tenant["llm_provider"] or "openai-compat",
        llm_api_key=api_key,
        llm_base_url=tenant["llm_base_url"] or "",
        default_model=tenant["default_model"] or "",
        feishu_app_id=feishu_app_id,
        feishu_app_secret=feishu_app_secret,
    )
    db.execute(
        "UPDATE tenants SET container_id=?, container_status='running' WHERE user_id=?",
        (container_id, tenant_id),
    )
    db.commit()
    db.close()
    return {"status": "running"}
