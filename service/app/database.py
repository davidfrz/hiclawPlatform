import os
import sqlite3
from app.config import DB_PATH


def get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE,
            password_hash TEXT NOT NULL,
            oauth_provider TEXT,
            oauth_id TEXT,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tenants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            admin_user TEXT NOT NULL,
            admin_password TEXT NOT NULL,
            registration_token TEXT NOT NULL,
            manager_gateway_key TEXT NOT NULL,
            minio_password TEXT NOT NULL DEFAULT '',
            port_gateway INTEGER NOT NULL,
            port_console INTEGER NOT NULL,
            port_element INTEGER NOT NULL,
            container_id TEXT,
            container_status TEXT DEFAULT 'stopped',
            llm_provider TEXT,
            llm_api_key_encrypted TEXT,
            llm_base_url TEXT,
            default_model TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER NOT NULL,
            cpu_percent REAL,
            mem_used_gb REAL,
            mem_total_gb REAL,
            container_count INTEGER,
            tenant_count_running INTEGER
        );

        CREATE INDEX IF NOT EXISTS idx_metrics_ts ON metrics(timestamp);
    """)
    conn.commit()
    # 迁移: 添加 is_admin 列（已有库兼容）
    try:
        conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
        conn.commit()
    except Exception:
        pass  # 列已存在

    # 迁移: 添加飞书集成字段
    for col in ["feishu_app_id TEXT", "feishu_app_secret_encrypted TEXT"]:
        try:
            conn.execute(f"ALTER TABLE tenants ADD COLUMN {col}")
            conn.commit()
        except Exception:
            pass

    # 创建默认管理员（首次启动时）
    from app.auth import hash_password
    admin_user = os.getenv("PLATFORM_ADMIN_USER", "admin")
    admin_pass = os.getenv("PLATFORM_ADMIN_PASSWORD", "")
    if not admin_pass:
        import logging
        logging.warning("PLATFORM_ADMIN_PASSWORD not set — skipping auto-creation of admin user. Run scripts/init.sh first.")
        conn.close()
        return

    existing = conn.execute("SELECT id, is_admin FROM users WHERE username = ?", (admin_user,)).fetchone()
    if not existing:
        hashed = hash_password(admin_pass)
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)",
            (admin_user, hashed),
        )
        conn.commit()
    elif not existing[1]:
        # Ensure existing admin user has is_admin=1
        conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (existing[0],))
        conn.commit()
    conn.close()
