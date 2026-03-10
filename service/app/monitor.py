import time
import threading
import json
import psutil
import docker
from app.database import get_db

_ws_clients: list = []  # 活跃的 WebSocket 连接


def collect_metrics() -> dict:
    """采集一次系统指标"""
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    client = docker.from_env()
    containers = client.containers.list(filters={"name": "hiclaw-tenant"})
    return {
        "timestamp": int(time.time()),
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "cpu_count": psutil.cpu_count(),
        "mem_used_gb": round(mem.used / 1024**3, 2),
        "mem_total_gb": round(mem.total / 1024**3, 2),
        "mem_percent": mem.percent,
        "disk_used_gb": round(disk.used / 1024**3, 1),
        "disk_total_gb": round(disk.total / 1024**3, 1),
        "tenant_count_running": len(containers),
    }


def save_metrics(data: dict):
    """保存到 SQLite"""
    db = get_db()
    db.execute(
        """INSERT INTO metrics (timestamp, cpu_percent, mem_used_gb, mem_total_gb,
           container_count, tenant_count_running) VALUES (?, ?, ?, ?, ?, ?)""",
        (data["timestamp"], data["cpu_percent"], data["mem_used_gb"],
         data["mem_total_gb"], 0, data["tenant_count_running"]),
    )
    # 只保留最近 24 小时数据
    cutoff = int(time.time()) - 86400
    db.execute("DELETE FROM metrics WHERE timestamp < ?", (cutoff,))
    db.commit()
    db.close()


def broadcast(data: dict):
    """向所有 WebSocket 客户端广播"""
    import asyncio
    msg = json.dumps(data)
    for ws in _ws_clients[:]:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(ws.send_text(msg), loop)
            else:
                asyncio.run(ws.send_text(msg))
        except Exception:
            try:
                _ws_clients.remove(ws)
            except ValueError:
                pass


def collector_loop():
    """后台采集线程，每 10 秒一次"""
    while True:
        try:
            data = collect_metrics()
            save_metrics(data)
            broadcast(data)
        except Exception:
            pass
        time.sleep(10)


def start_collector():
    t = threading.Thread(target=collector_loop, daemon=True)
    t.start()


def get_history(hours: int = 1) -> list:
    """获取历史数据"""
    cutoff = int(time.time()) - hours * 3600
    db = get_db()
    rows = db.execute(
        "SELECT * FROM metrics WHERE timestamp > ? ORDER BY timestamp",
        (cutoff,),
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]
