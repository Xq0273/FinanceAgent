# Finance Agent Docker 部署教程

## 目录

- [项目架构](#项目架构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [部署方式](#部署方式)
- [配置说明](#配置说明)
- [服务管理](#服务管理)
- [数据持久化](#数据持久化)
- [常见问题](#常见问题)

---

## 项目架构

```
Finance-agent/
├── frontend/                # 前端项目 (React + Vite)
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── nginx.conf
├── backend/                 # 后端项目 (FastAPI)
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── ...
├── docker-compose.yml       # 全量部署编排文件
└── .env.example             # 环境变量模板
```

**服务组件：**

| 服务 | 端口 | 说明 |
|------|------|------|
| frontend | 80 | Nginx 托管的 React 应用 |
| backend | 8000 | FastAPI 后端服务 |
| elasticsearch | 9200 | 向量数据库 |
| redis | 6379 | 缓存服务 |

---

## 环境要求

### 硬件要求

| 资源 | 最低配置 | 推荐配置 |
|------|---------|---------|
| CPU | 2核 | 4核+ |
| 内存 | 4GB | 8GB+ |
| 磁盘 | 20GB | 50GB+ SSD |

### 软件要求

- Docker Engine 20.10+
- Docker Compose 2.0+

### 安装 Docker

**Windows:**
```bash
# 下载并安装 Docker Desktop for Windows
# https://www.docker.com/products/docker-desktop
```

**Linux (Ubuntu):**
```bash
# 安装 Docker
curl -fsSL https://get.docker.com | sh

# 安装 Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# 验证安装
docker --version
docker-compose --version
```

**macOS:**
```bash
# 下载并安装 Docker Desktop for Mac
# https://www.docker.com/products/docker-desktop
```

---

## 快速开始

### 方式一：全量部署（推荐）

一键启动所有服务（前端 + 后端 + ES + Redis）：

```bash
# 1. 进入项目根目录
cd Finance-agent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入你的 API Keys

# 3. 启动所有服务
docker-compose up -d --build

# 4. 查看服务状态
docker-compose ps

# 5. 查看日志
docker-compose logs -f
```

**访问地址：**
- 前端应用: http://localhost
- API 文档: http://localhost:8000/api/docs
- Elasticsearch: http://localhost:9200

### 方式二：分开部署

前后端独立部署，适合生产环境或需要独立扩展的场景。

#### 步骤 1：部署后端服务

```bash
# 进入后端目录
cd Finance-agent/backend

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 创建网络（前后端通信需要）
docker network create finance-network

# 启动后端服务（包含 ES 和 Redis）
docker-compose up -d --build

# 验证后端服务
curl http://localhost:8000/api/docs
```

#### 步骤 2：部署前端服务

```bash
# 进入前端目录
cd Finance-agent/frontend

# 启动前端服务
docker-compose up -d --build

# 验证前端服务
curl http://localhost
```

**注意：** 分开部署时，前端的 Nginx 会通过 `finance-network` 网络代理请求到后端服务。

---

## 部署方式

### 架构对比

| 特性 | 全量部署 | 分开部署 |
|------|---------|---------|
| 部署复杂度 | 简单 | 中等 |
| 适用场景 | 开发/测试 | 生产环境 |
| 独立扩展 | 不支持 | 支持 |
| CDN 加速 | 不适用 | 支持 |
| 服务隔离 | 共享网络 | 网络隔离 |

### 全量部署架构图

```
                    ┌─────────────────────────────────────┐
                    │         Docker Network              │
                    │         (finance-network)           │
                    │                                     │
   用户 ──► 80 ──►  │  ┌─────────┐                        │
                    │  │ Frontend│                        │
                    │  │ (Nginx) │                        │
                    │  └────┬────┘                        │
                    │       │ /api                        │
                    │       ▼                             │
                    │  ┌─────────┐    ┌────────────┐      │
                    │  │ Backend │───►│ Elasticsearch│    │
                    │  │ (FastAPI)│   └────────────┘      │
                    │  └────┬────┘                        │
                    │       │                             │
                    │       ▼                             │
                    │  ┌─────────┐                        │
                    │  │  Redis  │                        │
                    │  └─────────┘                        │
                    └─────────────────────────────────────┘
```

### 分开部署架构图

```
┌──────────────────────────────┐    ┌──────────────────────────────┐
│      Frontend Server         │    │       Backend Server         │
│                              │    │                              │
│  ┌─────────┐                 │    │  ┌─────────┐                 │
│  │ Frontend│                 │    │  │ Backend │                 │
│  │ (Nginx) │                 │    │  │ (FastAPI)│                │
│  └────┬────┘                 │    │  └────┬────┘                 │
│       │                      │    │       │                      │
└───────┼──────────────────────┘    └───────┼──────────────────────┘
        │                                   │
        │         finance-network           │
        └───────────────────────────────────┘
                                            │
                              ┌─────────────┼─────────────┐
                              ▼             ▼             ▼
                        ┌──────────┐ ┌──────────┐ ┌──────────┐
                        │   ES     │ │  Redis   │ │   ...    │
                        └──────────┘ └──────────┘ └──────────┘
```

---

## 配置说明

### 环境变量详解

#### 大模型配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `QWEN_API_KEY` | 通义千问 API Key | - |
| `OPENAI_API_KEY` | OpenAI API Key | - |
| `ZHIPU_API_KEY` | 智谱 AI API Key | - |
| `LLM_API_KEY` | 通用 LLM API Key | - |
| `LLM_MODEL_NAME` | 生成模型名称 | `qwen3.5-flash-2026-02-23` |
| `LLM_BASE_URL` | LLM API 地址 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |

#### 向量模型配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `EMBED_PROVIDER` | Embedding 提供商 | `local` |
| `EMBED_MODEL_NAME` | Embedding 模型名称 | `BAAI/bge-large-zh-v1.5` |

#### 数据库配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `ES_URL` | Elasticsearch 地址 | `http://elasticsearch:9200` |
| `ES_INDEX_NAME` | ES 索引名称 | `finance_report` |
| `ES_USER` | ES 用户名 | - |
| `ES_PASSWORD` | ES 密码 | - |
| `REDIS_URL` | Redis 连接地址 | `redis://redis:6379/0` |

#### 智能体配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `SUPERVISOR_MODEL_NAME` | 监督者模型 | `qwen3-max-2026-01-23` |
| `RESEARCH_MODEL_NAME` | 研究员模型 | `qwen3.5-flash-2026-02-23` |

### 前端 Nginx 配置

前端 Nginx 配置文件位于 `frontend/nginx.conf`，主要功能：

1. **静态文件服务**：托管 React 构建产物
2. **API 代理**：将 `/api` 请求代理到后端服务
3. **SPA 路由**：处理 React Router 的前端路由
4. **Gzip 压缩**：优化传输性能
5. **静态资源缓存**：提升加载速度

如需修改后端地址，编辑 `nginx.conf` 中的 `proxy_pass` 配置：

```nginx
location /api {
    proxy_pass http://backend:8000;  # 修改为实际后端地址
    # ...
}
```

### Docker Compose 服务说明

```yaml
services:
  frontend:        # Nginx 托管的 React 应用
  backend:         # FastAPI 后端服务
  elasticsearch:   # 向量数据库
  redis:           # 缓存服务
```

### 资源限制配置

如需限制容器资源使用，可在 `docker-compose.yml` 中添加：

```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          cpus: '1'
          memory: 2G
```

---

## 服务管理

### 基本命令

```bash
# 启动所有服务
docker-compose up -d

# 停止所有服务
docker-compose down

# 重启服务
docker-compose restart

# 重启单个服务
docker-compose restart backend

# 查看日志
docker-compose logs -f
docker-compose logs -f backend

# 进入容器
docker exec -it finance-agent-backend /bin/bash

# 查看容器状态
docker-compose ps
```

### 更新部署

```bash
# 拉取最新代码
git pull

# 重新构建并启动
docker-compose up -d --build

# 清理旧镜像
docker image prune -f
```

### 完全清理

```bash
# 停止并删除容器、网络
docker-compose down

# 同时删除数据卷（会清除所有数据）
docker-compose down -v

# 删除所有相关镜像
docker-compose down --rmi all
```

---

## 数据持久化

### 数据卷说明

| 数据卷 | 用途 |
|--------|------|
| `es_data` | Elasticsearch 索引数据 |
| `redis_data` | Redis 持久化数据 |
| `./backend/data` | 上传文件存储 |

### 数据备份

**Elasticsearch 备份：**
```bash
# 创建快照仓库
curl -X PUT "http://localhost:9200/_snapshot/backup" -H 'Content-Type: application/json' -d'
{
  "type": "fs",
  "settings": {
    "location": "/usr/share/elasticsearch/backup"
  }
}'

# 创建快照
curl -X PUT "http://localhost:9200/_snapshot/backup/snapshot_$(date +%Y%m%d)"
```

**Redis 备份：**
```bash
# 触发 RDB 快照
docker exec finance-agent-redis redis-cli BGSAVE

# 复制备份文件
docker cp finance-agent-redis:/data/dump.rdb ./redis_backup_$(date +%Y%m%d).rdb
```

### 数据恢复

```bash
# 恢复 Redis 数据
docker cp ./redis_backup.rdb finance-agent-redis:/data/dump.rdb
docker-compose restart redis
```

---

## 常见问题

### 1. Elasticsearch 启动失败

**问题**: `max virtual memory areas vm.max_map_count [65530] is too low`

**解决方案**:
```bash
# Linux 临时设置
sudo sysctl -w vm.max_map_count=262144

# 永久设置
echo "vm.max_map_count=262144" | sudo tee -a /etc/sysctl.conf
sudo sysctl -p

# Windows (Docker Desktop)
# 在 Docker Desktop 设置中调整 WSL 2 配置
```

### 2. 内存不足

**问题**: 容器因内存不足被 OOM Kill

**解决方案**:
```yaml
# 在 docker-compose.yml 中增加内存限制
services:
  elasticsearch:
    environment:
      - "ES_JAVA_OPTS=-Xms2g -Xmx2g"
```

### 3. 前端无法连接后端

**问题**: 前端页面加载但 API 请求失败

**解决方案**:
```bash
# 检查网络连接
docker network inspect finance-network

# 确保前后端在同一网络
docker network connect finance-network finance-agent-frontend
docker network connect finance-network finance-agent-backend

# 检查后端服务状态
docker-compose ps backend
curl http://localhost:8000/api/docs
```

### 4. 网络连接问题

**问题**: 容器间无法通信

**解决方案**:
```bash
# 检查网络
docker network ls
docker network inspect finance-network

# 重建网络
docker-compose down
docker-compose up -d
```

### 5. 服务启动超时

**问题**: 健康检查失败导致容器重启

**解决方案**:
```yaml
# 增加启动等待时间
services:
  backend:
    healthcheck:
      start_period: 180s  # 增加到 3 分钟
```

### 6. 本地 Embedding 模型下载慢

**问题**: 首次启动时下载 HuggingFace 模型超时

**解决方案**:
```bash
# 方案1: 使用镜像站
export HF_ENDPOINT=https://hf-mirror.com

# 方案2: 预下载模型
docker exec -it finance-agent-backend python -c "
from sentence_transformers import SentenceTransformer
SentenceTransformer('BAAI/bge-large-zh-v1.5')
"

# 方案3: 使用云端 Embedding 服务
# 在 .env 中设置
EMBED_PROVIDER=dashscope
```

### 7. API Key 配置问题

**问题**: 服务启动后 API 调用失败

**解决方案**:
```bash
# 检查环境变量是否正确加载
docker exec finance-agent-backend env | grep API_KEY

# 确保 .env 文件在 docker-compose.yml 同级目录
# 确保 .env 文件格式正确（无多余空格、引号）
```

### 8. 前端构建失败

**问题**: npm install 或 build 失败

**解决方案**:
```bash
# 使用国内镜像
# 在 Dockerfile 中已配置使用 npmmirror

# 或手动构建测试
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run build
```

---

## 生产环境建议

### 1. 安全配置

```yaml
# docker-compose.yml 添加安全配置
services:
  backend:
    read_only: true
    tmpfs:
      - /tmp
    security_opt:
      - no-new-privileges:true
```

### 2. 启用 Elasticsearch 安全认证

```yaml
services:
  elasticsearch:
    environment:
      - xpack.security.enabled=true
      - ELASTIC_PASSWORD=your_secure_password
```

### 3. 使用 HTTPS

建议在生产环境使用 Nginx 反向代理配置 HTTPS：

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://localhost:80;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### 4. 监控与日志

```yaml
# 添加日志驱动
services:
  backend:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

### 5. 分开部署时的跨服务器通信

如果前后端部署在不同服务器，需要修改前端 Nginx 配置：

```nginx
# frontend/nginx.conf
location /api {
    proxy_pass http://your-backend-server-ip:8000;
    # ...
}
```

同时需要确保后端服务器的防火墙开放 8000 端口。

---

## 联系支持

如有问题，请提交 Issue 或联系开发团队。
