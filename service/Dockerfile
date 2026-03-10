# Stage 1: 构建前端
FROM node:20-slim AS frontend
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ .
RUN npm run build

# Stage 2: Python 后端 + 前端产物
FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/* && \
    curl -sSL https://dl.min.io/client/mc/release/linux-amd64/mc -o /usr/local/bin/mc && \
    chmod +x /usr/local/bin/mc

COPY service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY service/app/ app/

# 从前端构建阶段复制产物
COPY --from=frontend /web/dist/ app/frontend/

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "18000"]
