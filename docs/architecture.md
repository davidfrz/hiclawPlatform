# Architecture

## System Overview

HiClaw Platform is a two-layer system:

1. **Platform layer** — Manages users, tenants, and infrastructure. Built with FastAPI (backend) and React + Arco Design (frontend). Runs as a Docker Compose stack with Nginx, the platform service, and a shared infrastructure container.

2. **HiClaw runtime layer** — The actual AI agent team environment. Each tenant gets a dedicated container running the full HiClaw stack. The platform provisions and manages these containers via the Docker API.

```
┌──────────────────────────────────────────────────────────────┐
│                    Platform Layer                            │
│  ┌────────┐  ┌──────────────┐  ┌──────────────────────────┐ │
│  │ Nginx  │→ │  FastAPI      │  │  Shared Infra Container  │ │
│  │ :18080 │  │  (platform)   │  │  (template for tenants)  │ │
│  └────────┘  └──────┬───────┘  └──────────────────────────┘ │
│                     │ Docker API                             │
├─────────────────────┼────────────────────────────────────────┤
│                HiClaw Runtime Layer                          │
│  ┌──────────────────┴───────────────────────────────────┐   │
│  │  Tenant Container (one per user)                      │   │
│  │  ┌──────────┐ ┌─────────┐ ┌───────┐ ┌─────────────┐ │   │
│  │  │ Tuwunel  │ │ Higress │ │ MinIO │ │ Element Web │ │   │
│  │  │ (Matrix) │ │ (GW)    │ │ (S3)  │ │ (Chat UI)   │ │   │
│  │  └──────────┘ └─────────┘ └───────┘ └─────────────┘ │   │
│  │  ┌──────────────────────────────────────────────────┐ │   │
│  │  │  OpenClaw (Manager Agent + Worker Agents)        │ │   │
│  │  └──────────────────────────────────────────────────┘ │   │
│  └───────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

## Tenant Isolation

Each tenant is fully isolated:

- **Container isolation** — One Docker container per tenant, with CPU (2 cores) and memory (4GB) limits.
- **Network isolation** — Each tenant gets a dedicated Docker bridge network (`hiclaw-tenant-{id}-net`). Worker containers join this network and communicate with the manager via DNS alias `hiclaw-manager`.
- **Data isolation** — Tenant data stored in `data/tenants/{id}/`. Each tenant has its own Tuwunel database, MinIO storage, and workspace directory.
- **Credential isolation** — Each tenant has unique Matrix admin credentials, registration tokens, and MinIO passwords, all generated at provisioning time.

## Port Allocation

Ports are allocated deterministically based on tenant ID:

```
Base = 19000
Block size = 10

Tenant N → base port = 19000 + N * 10

Offsets:
  +0  Higress Gateway (8080)
  +1  Higress Console  (8001)
  +2  Element Web      (8088)
  +3  Tuwunel Matrix   (6167)
```

Example: Tenant 3 gets ports 19030 (gateway), 19031 (console), 19032 (element), 19033 (matrix).

## Per-Tenant Services

Each tenant container runs these services:

| Service | Port (internal) | Purpose |
|---------|----------------|---------|
| **Tuwunel** | 6167 | Matrix homeserver — handles real-time messaging between agents |
| **Higress** | 8080 (gateway), 8001 (console) | API gateway — routes LLM requests, serves AI endpoint |
| **MinIO** | 9000 | S3-compatible object storage — file sharing between agents |
| **Element Web** | 8088 | Web chat UI — human interface to agent conversations |
| **OpenClaw** | — | Agent runtime — manager orchestrates worker agents via Matrix |

## Data Flow

```
User → Element Web → Matrix (Tuwunel) → Manager Agent
                                              │
                                              ├→ Higress → LLM Provider (BYOK)
                                              ├→ MinIO ← file storage
                                              └→ Worker Agents (spawned via Docker)
                                                    │
                                                    ├→ Higress → LLM Provider
                                                    └→ MinIO ← file access
```

1. User sends a message through Element Web.
2. Message arrives at Tuwunel (Matrix homeserver) and is delivered to the manager agent.
3. Manager agent plans the work and spawns worker agents as needed.
4. Workers execute tasks, using Higress to route LLM API calls and MinIO for file operations.
5. Results flow back through Matrix to the user.

## File Storage

- **MinIO** is the source of truth for tenant files. Each tenant has its own MinIO instance within its container.
- **hiclaw-fs** provides a FUSE-mounted local mirror so agents can access files via standard filesystem paths.
- Files are synchronized bidirectionally: agent writes to local fs → synced to MinIO, and vice versa.

## LLM Routing

HiClaw uses a **Bring Your Own Key (BYOK)** model:

1. Tenant configures their LLM provider, API key, and base URL through the platform dashboard.
2. The API key is encrypted at rest (AES) in the platform database.
3. At container startup, the decrypted key is passed as an environment variable.
4. Inside the container, Higress AI Gateway proxies all LLM requests, adding the API key header.
5. Supports any OpenAI-compatible provider (OpenAI, Anthropic via adapter, Qwen, DeepSeek, etc.).

## Override Mechanism

The platform customizes default HiClaw behavior by bind-mounting override scripts into tenant containers:

| Override File | Mounts To | Purpose |
|---------------|-----------|---------|
| `start-element-web.sh` | `/opt/hiclaw/scripts/init/start-element-web.sh` | Adds CSP header fix via nginx sub_filter |
| `container-api.sh` | `/opt/hiclaw/scripts/lib/container-api.sh` | Tenant-aware Docker operations |
| `generate-worker-config.sh` | Worker management skill | Tenant-aware worker config generation |
| `start-manager-agent.sh` | `/opt/hiclaw/scripts/init/start-manager-agent.sh` | Custom manager startup with overrides |
| `manager-openclaw.json.tmpl` | `/opt/hiclaw/configs/manager-openclaw.json.tmpl` | Manager agent configuration template |
| `worker-management-SKILL.md` | Worker management skill | Enhanced worker management instructions |

These overrides are read-only mounted, so tenant containers cannot modify them. When upgrading the base HiClaw image, overrides are preserved since they live outside the container.
