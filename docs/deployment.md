# Deployment Guide

## Prerequisites

- **Docker** 24+ with Docker Compose v2
- **RAM:** 8GB minimum (each tenant uses ~2GB, plus ~2GB for platform services)
- **CPU:** 2+ cores recommended (each tenant is capped at 2 cores)
- **Disk:** 20GB+ free space
- **OS:** Linux recommended (tested on Ubuntu 22.04 / Debian 12). macOS works for development.
- **Network:** Public IP or domain name if serving external users

## Quick Start

See the [README](../README.md) for a 5-step quick start guide.

## Production Deployment

### Firewall Rules

Open the following ports:

| Port | Service | Required |
|------|---------|----------|
| 18080 | Platform (Nginx) | Yes |
| 19000-19990 | Tenant ports (dynamically allocated) | Yes |

```bash
# Example: ufw
ufw allow 18080/tcp
ufw allow 19000:19990/tcp
```

### HTTPS with Let's Encrypt

For production, put the platform behind an HTTPS reverse proxy:

```nginx
# /etc/nginx/sites-available/hiclaw
server {
    listen 443 ssl;
    server_name hiclaw.example.com;

    ssl_certificate /etc/letsencrypt/live/hiclaw.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/hiclaw.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:18080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

### Resource Planning

| Component | RAM | CPU |
|-----------|-----|-----|
| Platform services (nginx + FastAPI + shared) | ~2 GB | 1 core |
| Each tenant container | ~2 GB (4 GB limit) | 2 cores (limit) |
| Each worker container | ~512 MB | 0.5 core |

**Rule of thumb:** Plan for 4 GB per tenant (manager + 2 workers), plus 2 GB for platform overhead.

## Backup

### What to back up

1. **Tenant data** — `data/tenants/` (Matrix databases, MinIO storage, workspaces)
2. **Platform database** — `data/platform/platform.db` (SQLite, user accounts and tenant config)
3. **Environment file** — `.env` (secrets)

### Backup script example

```bash
#!/bin/bash
BACKUP_DIR="/backup/hiclaw/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

# Stop writes during backup
docker compose pause platform

cp data/platform/platform.db "$BACKUP_DIR/"
tar czf "$BACKUP_DIR/tenants.tar.gz" data/tenants/
cp .env "$BACKUP_DIR/"

docker compose unpause platform
echo "Backup complete: $BACKUP_DIR"
```

## Monitoring

The admin dashboard at `/` shows real-time CPU, memory, and disk usage.

API endpoints for programmatic monitoring:

```bash
# System overview
curl -H "Authorization: Bearer $TOKEN" http://localhost:18080/api/admin/system

# Tenant list with resource usage
curl -H "Authorization: Bearer $TOKEN" http://localhost:18080/api/admin/tenants

# Container list
curl -H "Authorization: Bearer $TOKEN" http://localhost:18080/api/admin/containers

# Historical metrics (last N hours)
curl -H "Authorization: Bearer $TOKEN" http://localhost:18080/api/admin/metrics/history?hours=24
```

## Troubleshooting

### Tuwunel crash on tenant start

**Symptom:** Tenant container starts but Element Web cannot connect to Matrix.

**Cause:** Tuwunel's database contains a different `server_name` from a previous provisioning.

**Fix:** The platform automatically clears the Tuwunel database on reprovisioning. If the issue persists:
```bash
rm -rf data/tenants/{TENANT_ID}/data/tuwunel
# Then restart the tenant via admin API
```

### Higress API server crash (too many open files)

**Symptom:** Tenant container exits shortly after start with ulimit errors.

**Cause:** Docker's default file descriptor limit is too low for Higress.

**Fix:** The platform sets `ulimits: nofile=65535` automatically. If running containers manually, add `--ulimit nofile=65535:65535`.

### Element Web CSP errors

**Symptom:** Element Web loads but shows blank content or console errors about Content-Security-Policy.

**Cause:** Element Web's default CSP headers block connections to non-standard ports.

**Fix:** The platform's `start-element-web.sh` override automatically disables CSP via nginx `sub_filter`. This is applied by default.

### Stale openclaw.json (wrong Matrix user)

**Symptom:** Manager agent fails to join Matrix rooms.

**Cause:** `openclaw.json` contains the `allowFrom` field from a previous provisioning with a different username or domain.

**Fix:** The platform deletes `openclaw.json` on reprovisioning so it regenerates from the template. Manual fix:
```bash
rm data/tenants/{TENANT_ID}/manager/openclaw.json
# Restart the tenant
```

### CORS 403 from Higress

**Symptom:** Element Web shows CORS errors when connecting to Matrix.

**Cause:** Browser requests to Higress gateway trigger CORS rejection.

**Fix:** The platform exposes Tuwunel directly on a separate port (offset +3), bypassing Higress for Matrix client connections. `HICLAW_MATRIX_DOMAIN` is set to `<host>:<direct-tuwunel-port>`.

---

# Operations Manual

## Service Architecture

```
hiclaw-nginx          (Nginx reverse proxy, port 18080)
  ├── hiclaw-platform (FastAPI platform service, tenant management)
  └── hiclaw-shared   (Shared infrastructure)

hiclaw-tenant-{N}     (Tenant container, one per user)
  └── hiclaw-t{N}-worker-{name}  (Worker containers, created by Manager)
```

## Stopping Services

Stop in order: Workers → Tenants → Platform

```bash
# 1. Stop all worker containers
docker ps -q --filter 'name=hiclaw-t.*-worker' | xargs -r docker stop

# 2. Stop all tenant containers
docker ps -q --filter 'name=hiclaw-tenant-' | xargs -r docker stop

# 3. Stop platform services
docker compose down
```

One-liner:

```bash
docker ps -q --filter 'name=hiclaw-t.*-worker' | xargs -r docker stop \
  && docker ps -q --filter 'name=hiclaw-tenant-' | xargs -r docker stop \
  && docker compose down
```

## Starting Services

Start in order: Platform → Tenants (workers auto-recover)

```bash
# 1. Start platform services
docker compose up -d

# 2. Start all stopped tenant containers
docker ps -a --filter 'name=hiclaw-tenant-' --filter 'status=exited' -q | xargs -r docker start
```

One-liner:

```bash
docker compose up -d \
  && sleep 5 \
  && docker ps -a --filter 'name=hiclaw-tenant-' --filter 'status=exited' -q | xargs -r docker start
```

## Verifying Status

```bash
# All HiClaw containers
docker ps --filter 'name=hiclaw' --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'

# Resource usage
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' | grep hiclaw
```

## Important Notes

- **Stop order matters:** Workers → Tenants → Platform (avoids orphan processes)
- **Data persistence:** All data is in `data/`, stopping services does not lose data
- **Worker auto-recovery:** After a tenant starts, the manager detects offline workers and rebuilds them automatically
- **Port allocation:** Tenant N uses ports `19000 + N*10` (e.g., tenant 5 → 19050-19059)
