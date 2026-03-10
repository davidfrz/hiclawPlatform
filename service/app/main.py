from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import init_db
from app.auth import decode_token
from app.monitor import _ws_clients, start_collector
from app.routers import auth, tenants, admin

app = FastAPI(title="HiClaw Platform", docs_url="/api/docs")

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(tenants.router, prefix="/api/tenants", tags=["tenants"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])

# 优先使用构建好的 React 前端，降级到旧 static 目录
frontend_dir = Path(__file__).parent / "frontend"
static_dir = Path(__file__).parent / "static"

if frontend_dir.exists():
    if (frontend_dir / "assets").exists():
        app.mount("/assets", StaticFiles(directory=frontend_dir / "assets"), name="assets")

    @app.get("/")
    def spa_index():
        return FileResponse(frontend_dir / "index.html")

    @app.get("/{path:path}")
    def spa_fallback(path: str):
        file = frontend_dir / path
        if file.exists() and file.is_file():
            return FileResponse(file)
        return FileResponse(frontend_dir / "index.html")
elif static_dir.exists():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    def index():
        return FileResponse(static_dir / "index.html")


@app.websocket("/ws/monitor")
async def ws_monitor(ws: WebSocket):
    # 验证 token（通过 query param）
    token = ws.query_params.get("token", "")
    try:
        payload = decode_token(token)
        if not payload.get("is_admin"):
            await ws.close(code=4003)
            return
    except Exception:
        await ws.close(code=4001)
        return

    await ws.accept()
    _ws_clients.append(ws)
    try:
        while True:
            await ws.receive_text()  # 保持连接
    except WebSocketDisconnect:
        _ws_clients.remove(ws)


@app.on_event("startup")
def startup():
    init_db()
    start_collector()
