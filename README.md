# Finance Agent

金融多智能体检索增强生成系统（Agentic RAG），基于 LangGraph 构建的多智能体协作框架，支持深度研报生成、文档智能问答等功能。

## 项目架构

```
Finance-agent/
├── frontend/                 # React 前端应用
│   ├── src/
│   │   ├── components/      # UI 组件
│   │   ├── pages/           # 页面
│   │   ├── stores/          # Zustand 状态管理
│   │   ├── hooks/           # 自定义 Hooks
│   │   └── api/             # API 请求封装
│   ├── Dockerfile
│   └── nginx.conf
├── backend/                  # FastAPI 后端服务
│   ├── agent/               # 多智能体系统
│   │   ├── agents/          # 智能体节点
│   │   │   ├── supervisor.py    # 监督者智能体
│   │   │   └── researcher.py    # 研究员智能体
│   │   ├── subgraphs/       # 子图（编辑-验证沙盒）
│   │   ├── memory/          # 记忆系统
│   │   │   ├── short_term.py    # 短期记忆
│   │   │   └── long_term.py     # 长期记忆/偏好
│   │   ├── tools/           # 工具集
│   │   └── graph.py         # 工作流编排
│   ├── rag/                 # RAG 检索增强
│   │   ├── parser/          # 文档解析
│   │   ├── splitter/        # 文本切分
│   │   ├── models/          # 向量模型
│   │   ├── retriever/       # 检索器
│   │   ├── reranker/        # 重排序
│   │   └── storage/         # 向量存储
│   ├── api/                 # API 路由
│   ├── services/            # 业务服务
│   ├── core/                # 核心配置
│   │   ├── settings.py      # 配置管理
│   │   ├── factory/         # 工厂模式
│   │   └── mcp/             # MCP 工具管理
│   ├── Dockerfile
│   └── requirements.txt
├── docker-compose.yml        # 全量部署编排
├── .env.example             # 环境变量模板
└── DOCKER_DEPLOYMENT.md     # 部署教程
```

## 核心特性

### 🤖 多智能体协作系统

基于 LangGraph 构建的多智能体工作流：

```
┌─────────────┐
│   用户请求   │
└──────┬──────┘
       ▼
┌─────────────┐     ┌─────────────┐
│  Supervisor │◄───►│  Researcher │
│  (监督者)    │     │  (研究员)    │
└──────┬──────┘     └─────────────┘
       │
       ▼
┌─────────────────────────────┐
│   Writer-Validator Subgraph  │
│  ┌─────────┐   ┌──────────┐  │
│  │ Writer  │──►│Validator │  │
│  │ (撰写)  │   │ (验证)    │  │
│  └─────────┘   └──────────┘  │
└──────────────┬──────────────┘
               ▼
       ┌─────────────┐
       │Human Approval│
       │  (人工审核)   │
       └─────────────┘
```

- **Supervisor（监督者）**：任务分发、进度监控、最终决策
- **Researcher（研究员）**：深度检索、信息收集、事实核查
- **Writer-Validator（编辑验证）**：研报撰写、内容验证、质量把控

### 📚 RAG 检索增强生成

- **文档解析**：支持 PDF 文档解析，保留结构化信息
- **智能切分**：基于语义的文本切分，保持上下文完整性
- **向量检索**：支持多种 Embedding 提供商（Local/OpenAI/DashScope/智谱）
- **重排序**：多路召回 + Rerank 精排，提升检索精度

### 🧠 记忆系统

- **短期记忆**：会话上下文管理，支持对话摘要压缩
- **长期记忆**：用户偏好提取与存储，个性化服务

### ⚡ 高性能缓存

- **L1 缓存**：Hash 模式 / 语义相似度模式
- **Redis 支持**：分布式缓存，支持会话持久化

### 🔌 MCP 工具集成

支持动态挂载 MCP（Model Context Protocol）工具，扩展智能体能力。

## 技术栈

### 后端

| 技术 | 版本 | 说明 |
|------|------|------|
| Python | 3.10+ | 运行环境 |
| FastAPI | 0.110.0 | Web 框架 |
| LangChain | 0.1.25 | LLM 框架 |
| LangGraph | 0.2.0 | 多智能体编排 |
| Elasticsearch | 8.11.0 | 向量数据库 |
| Redis | 7.x | 缓存/会话存储 |

### 前端

| 技术 | 版本 | 说明 |
|------|------|------|
| React | 18.3 | UI 框架 |
| TypeScript | 5.6 | 类型支持 |
| Vite | 6.0 | 构建工具 |
| Ant Design | 5.22 | UI 组件库 |
| Zustand | 5.0 | 状态管理 |
| Tailwind CSS | 3.4 | 样式框架 |

## 快速开始

### 环境要求

- Docker 20.10+
- Docker Compose 2.0+
- 8GB+ 内存

### 一键部署

```bash
# 1. 克隆项目
git clone <your-repo-url>
cd Finance-agent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入 API Keys

# 3. 启动所有服务
docker-compose up -d --build

# 4. 访问应用
# 前端: http://localhost
# API 文档: http://localhost:8000/api/docs
```

### 开发模式

#### 后端开发

```bash
cd backend

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 启动服务
python main.py
```

#### 前端开发

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 访问 http://localhost:3000
```

## 配置说明

### 必需配置

在 `.env` 文件中配置以下环境变量：

```env
# 大模型 API Keys（至少配置一个）
QWEN_API_KEY=your_qwen_api_key
OPENAI_API_KEY=your_openai_api_key
ZHIPU_API_KEY=your_zhipu_api_key
```

### 可选配置

```env
# Embedding 配置
EMBED_PROVIDER=local                    # local/openai/dashscope/zhipu
EMBED_MODEL_NAME=BAAI/bge-large-zh-v1.5

# LLM 配置
LLM_MODEL_NAME=qwen3.5-flash-2026-02-23
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# 数据库配置
ES_URL=http://localhost:9200
REDIS_URL=redis://localhost:6379/0

# 智能体配置
SUPERVISOR_MODEL_NAME=qwen3-max-2026-01-23
RESEARCH_MODEL_NAME=qwen3.5-flash-2026-02-23
```

完整配置请参考 [backend/.env.example](backend/.env.example)

## API 接口

### 对话接口

```bash
# 流式对话
POST /api/v1/chat/stream
Content-Type: application/json

{
  "query": "请分析长安汽车2023年的财务状况",
  "session_id": "session-001",
  "user_id": "user-001"
}

# 同步对话
POST /api/v1/chat/sync
```

### 文档处理

```bash
# 上传文档
POST /api/v1/document/ingest
Content-Type: application/json

{
  "file_path": "/path/to/document.pdf",
  "index_name": "finance_report"
}

# 查询处理状态
GET /api/v1/document/status/{task_id}
```

### API 文档

启动服务后访问：http://localhost:8000/api/docs

## Docker 部署

详细部署教程请参考 [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md)

### 部署方式

1. **全量部署**：一键启动前后端及所有依赖服务
2. **分开部署**：前后端独立部署，适合生产环境

### 服务端口

| 服务 | 端口 | 说明 |
|------|------|------|
| Frontend | 80 | Nginx 托管的 React 应用 |
| Backend | 8000 | FastAPI 后端服务 |
| Elasticsearch | 9200 | 向量数据库 |
| Redis | 6379 | 缓存服务 |

## 项目特性详解

### 智能体工作流

系统采用 LangGraph 构建状态图工作流：

1. **任务分发**：Supervisor 分析用户意图，决定路由方向
2. **深度检索**：Researcher 执行多轮检索，收集相关信息
3. **研报撰写**：Writer 基于检索结果生成深度研报
4. **内容验证**：Validator 检查研报质量和准确性
5. **人工审核**：支持 HITL（Human-in-the-Loop）人工干预

### RAG 流水线

```
PDF 文档 → 解析 → 视觉增强 → 切分 → 向量化 → 入库
                                            ↓
用户查询 → 向量检索 → 重排序 → 上下文组装 → LLM 生成
```

### 记忆管理

- **短期记忆**：保留最近 N 轮对话，超阈值自动摘要压缩
- **长期记忆**：提取用户偏好，支持个性化服务

## 开发指南

### 项目结构约定

- `backend/agent/`：智能体相关代码
- `backend/rag/`：RAG 相关代码
- `backend/api/`：API 路由和 Schema
- `backend/services/`：业务服务层
- `backend/core/`：核心配置和工具

### 代码规范

- 使用 Python 类型注解
- 遵循 PEP 8 编码规范
- 使用 Pydantic 进行数据验证

## 许可证

MIT License

## 贡献指南

欢迎提交 Issue 和 Pull Request！

---

**技术支持**：如有问题，请提交 Issue 或联系开发团队。
