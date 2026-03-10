# HiClaw Platform

面向 [HiClaw](https://github.com/higress-group/hiclaw) 的多租户 SaaS 编排层 —— 一条 `docker compose up` 为每个用户部署隔离的 AI 智能体团队。

[English](README.md)

## 这是什么？

HiClaw Platform 负责管理 HiClaw 租户的完整生命周期。每个租户拥有独立的容器，内含 Matrix 服务器 (Tuwunel)、AI 网关 (Higress)、对象存储 (MinIO)、Web 聊天 (Element Web) 和智能体运行时 (OpenClaw)。平台通过 Web 仪表盘和 REST API 提供用户注册、租户开通、LLM 配置和系统监控功能。

## 架构

```
                         ┌─────────────────────────┐
                         │      Nginx (18080)       │
                         │       反向代理            │
                         └────────┬────────────────-┘
                                  │
                    ┌─────────────┴──────────────┐
                    │                            │
             ┌──────┴──────┐           ┌─────────┴─────────┐
             │   平台服务    │           │    共享基础设施     │
             │  (FastAPI)   │           │  (Tuwunel+Higress │
             │ 认证、API    │           │   +MinIO+Element) │
             │   仪表盘     │           └───────────────────┘
             └──────┬──────┘
                    │ Docker API
      ┌─────────────┼─────────────┐
      │             │             │
┌─────┴─────┐┌─────┴─────┐┌─────┴─────┐
│  租户 1    ││  租户 2    ││  租户 N    │
│  Manager  ││  Manager  ││  Manager  │
│ + Workers ││ + Workers ││ + Workers │
│ (19010+)  ││ (19020+)  ││ (19N0+)   │
└───────────┘└───────────┘└───────────┘
```

## 快速开始

**前置要求：** Docker 24+、Docker Compose v2、8GB+ 内存

```bash
# 1. 克隆仓库
git clone https://github.com/davidfrz/hiclawPlatform.git
cd hiclaw-platform

# 2. 配置
cp .env.example .env
# 编辑 .env —— 将 PLATFORM_EXTERNAL_HOST 设为你的服务器 IP 或域名

# 3. 生成密钥
bash scripts/init.sh

# 4. 启动
docker compose up -d

# 5. 访问
# 仪表盘：http://你的服务器IP:18080
# 使用 init.sh 输出的管理员密码登录
```

## 功能特性

- **多租户隔离** —— 每个租户运行在独立的 Docker 容器中，拥有专属网络
- **自助开通** —— 用户注册后配置 LLM API Key，即可获得运行中的 HiClaw 实例
- **管理仪表盘** —— 实时系统监控（CPU、内存、磁盘），租户管理，批量操作
- **LLM 自带密钥** —— 租户自行提供 API Key，支持 OpenAI 兼容的供应商
- **零停机升级** —— 通过 API 滚动升级租户容器
- **密钥管理** —— 自动生成密钥，加密存储 API Key

## 配置说明

所有配置通过 `.env` 文件完成。完整选项请参见 [.env.example](.env.example)。

| 变量 | 必需 | 说明 |
|------|------|------|
| `PLATFORM_EXTERNAL_HOST` | 是 | 服务器公网 IP 或域名 |
| `PLATFORM_ADMIN_PASSWORD` | 自动 | 平台管理员登录密码 |
| `PLATFORM_JWT_SECRET` | 自动 | JWT 签名密钥 |
| `HICLAW_ADMIN_PASSWORD` | 自动 | HiClaw 内部管理员密码 |
| `HICLAW_REGISTRATION_TOKEN` | 自动 | Matrix 注册令牌 |
| `HICLAW_MINIO_PASSWORD` | 自动 | MinIO 管理员密码 |

标记为"自动"的变量由 `scripts/init.sh` 生成。

## 管理 API

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/admin/tenants` | 列出所有租户及资源占用 |
| GET | `/api/admin/system` | 服务器资源概览 |
| GET | `/api/admin/containers` | 列出所有 HiClaw 容器 |
| GET | `/api/admin/metrics/history` | 历史监控数据 |
| POST | `/api/admin/tenants/{id}/start` | 启动租户 |
| POST | `/api/admin/tenants/{id}/stop` | 停止租户 |
| POST | `/api/admin/tenants/{id}/upgrade` | 升级租户到最新镜像 |
| POST | `/api/admin/tenants/upgrade-all` | 批量升级所有运行中的租户 |
| DELETE | `/api/admin/tenants/{id}` | 删除租户（容器 + 数据） |

平台运行时可访问 `/api/docs`（Swagger UI）查看完整 API 文档。

## 升级租户

```bash
# 拉取最新镜像
docker pull higress-registry.cn-hangzhou.cr.aliyuncs.com/higress/hiclaw-manager:latest

# 通过 API 批量升级所有运行中的租户
curl -X POST http://localhost:18080/api/admin/tenants/upgrade-all \
  -H "Authorization: Bearer <admin-token>"
```

## 参与贡献

欢迎贡献！请先开一个 Issue 讨论你想做的改动。

## 开源协议

[Apache License 2.0](LICENSE)
