# Finance Agent - 金融多智能体检索增强系统

基于 **LangGraph** 构建的金融领域多智能体协作框架（Agentic RAG），支持深度研报自动生成、文档智能问答、人机协同审批等功能。

## ✨ 核心亮点

- 🤖 **多智能体协作**：Supervisor-Researcher-Writer 三级智能体架构，通过状态机实现任务路由与人工干预断点
- 📚 **四阶段 RAG 流水线**：Docling 解析 → 视觉增强 → 语义切分 → ES 双路索引，支持 BM25+向量混合检索与 RRF 融合
- 🔒 **主图/子图状态隔离**：研报撰写子图内置分析-审计双节点，支持自动校验与熔断降级
- ⚡ **高性能缓存**：语义缓存 + 长短记忆管理，相同问题响应时间显著降低
- 🔌 **MCP 工具集成**：动态挂载 MCP（Model Context Protocol）工具，扩展智能体能力
- 🌊 **SSE 流式输出**：前端使用原生 `fetch + ReadableStream` 实现流式数据接收，支持实时内容渲染
- 🐳 **容器化部署**：Docker Compose 一键部署，前后端分离架构

## 📁 项目结构

```
Finance-agent/
├── frontend/                          # React 前端应用 (Vite + TypeScript)
│   ├── src/
│   │   ├── api/                      # API 请求封装（fetch SSE 流式）
│   │   │   └── chat.ts               # 对话 API（流式/同步/审批）
│   │   ├── components/
│   │   │   ├── Chat/                 # 聊天组件
│   │   │   │   ├── ChatPanel.tsx     # 主聊天面板
│   │   │   │   ├── MessageItem.tsx   # 消息项（Markdown 渲染）
│   │   │   │   ├── InputArea.tsx     # 输入区域
│   │   │   │   └── AgentStatus.tsx   # 智能体状态显示
│   │   │   ├── Common/
│   │   │   │   ├── ApprovalModal.tsx # 审批弹窗（HITL）
│   │   │   │   └── LoadingSpinner.tsx
│   │   │   ├── Document/             # 文档管理组件
│   │   │   └── Layout/               # 布局组件
│   │   ├── hooks/
│   │   │   ├── useChatStream.ts      # 流式聊天 Hook
│   │   │   ├── useDocument.ts        # 文档操作 Hook
│   │   │   └── useSession.ts         # 会话管理 Hook
│   │   ├── stores/                   # Zustand 状态管理
│   │   │   ├── chatStore.ts          # 聊天状态
│   │   │   ├── documentStore.ts      # 文档状态
│   │   │   └── sessionStore.ts       # 会话状态
│   │   ├── pages/
│   │   │   ├── ChatPage.tsx          # 对话页面
│   │   │   └── DocumentPage.tsx      # 文档页面
│   │   └── types/                    # TypeScript 类型定义
│   ├── Dockerfile                    # 前端 Docker 配置
│   ├── nginx.conf                    # Nginx 反向代理配置
│   └── package.json                  # 前端依赖配置
│
├── backend/                           # FastAPI 后端服务 (Python)
│   ├── agent/                         # 多智能体系统
│   │   ├── graph.py                   # 工作流编排（StateGraph）
│   │   ├── state.py                   # 全局状态定义
│   │   ├── agents/                    # 智能体节点
│   │   │   ├── supervisor.py          # 监督者（任务路由）
│   │   │   ├── researcher.py          # 研究员（深度检索）
│   │   │   └── direct.py              # 直接响应
│   │   ├── subgraphs/                 # 子图（沙盒环境）
│   │   │   └── writer_validator/      # 编辑-验证子图
│   │   │       ├── graph.py           # 子图编排
│   │   │       ├── analysis.py        # 分析节点
│   │   │       └── verification.py    # 验证节点
│   │   ├── memory/                    # 记忆系统
│   │   │   ├── short_term.py          # 短期记忆（对话上下文）
│   │   │   └── long_term.py           # 长期记忆（用户偏好）
│   │   └── tools/                     # 工具集
│   │       └── retriever_tool.py      # 检索工具
│   │
│   ├── rag/                           # RAG 检索增强模块
│   │   ├── pipeline.py                # RAG 流水线入口
│   │   ├── parser/pdf_parser.py       # PDF 文档解析
│   │   ├── splitter/pdf_splitter.py   # 语义文本切分
│   │   ├── models/
│   │   │   ├── embedding_model.py     # 向量模型（多提供商）
│   │   │   └── rerank_model.py        # 重排序模型
│   │   ├── retriever/retriever.py     # 多路召回检索器
│   │   ├── reranker/reranker.py       # RRF 融合重排序
│   │   ├── storage/es_storage.py      # Elasticsearch 存储
│   │   ├── processor/
│   │   │   ├── header_processor.py    # 表头处理
│   │   │   └── vision_processor.py    # 视觉增强处理
│   │   ├── generator/generator.py     # LLM 响应生成
│   │   └── evaluation/ragas_evaluator.py  # RAG 评估
│   │
│   ├── api/                           # FastAPI 接口层
│   │   ├── server.py                  # 应用启动 & 中间件
│   │   ├── routers/
│   │   │   ├── chat.py                # 对话接口（SSE 流式）
│   │   │   └── document.py            # 文档接口
│   │   ├── schemas/                   # Pydantic Schema
│   │   └── deps.py                    # 依赖注入
│   │
│   ├── services/                      # 业务服务层
│   │   ├── chat_service.py            # 对话服务（工作流调度）
│   │   ├── document_service.py        # 文档服务
│   │   └── cache.py                   # 语义缓存服务
│   │
│   ├── core/                          # 核心基础设施
│   │   ├── settings.py                # Pydantic Settings 配置
│   │   ├── logger.py                  # 日志配置
│   │   ├── factory/
│   │   │   ├── llm_factory.py         # LLM 工厂
│   │   │   └── redis_client.py        # Redis 客户端
│   │   └── mcp/                       # MCP 工具管理
│   │       ├── manager.py             # MCP 客户端管理器
│   │       ├── config.py              # 扩展配置
│   │       └── auth.py                # OAuth 鉴权
│   │
│   ├── main.py                        # 应用入口
│   ├── Dockerfile                     # 后端 Docker 配置
│   ├── requirements.txt               # Python 依赖
│   └── .env.example                   # 环境变量模板
│
├── docker-compose.yml                 # 全量部署编排
├── .env.example                       # 全局环境变量模板
├── .gitignore                         # Git 忽略规则
├── DOCKER_DEPLOYMENT.md               # 详细部署教程
└── README.md                          # 本文件
```

## 🏗️ 系统架构

### 多智能体工作流

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户请求                                  │
└──────────────────────┬──────────────────────────────────────────┘
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Supervisor (监督者)                            │
│  • 任务意图分析                                                    │
│  • 路由决策（检索 / 撰写 / 直接响应）                               │
│  • 进度监控 & 异常处理                                             │
└──────┬──────────────────────┬──────────────────────┬────────────┘
       │                      │                      │
       ▼                      ▼                      ▼
┌─────────────┐      ┌─────────────┐      ┌──────────────────┐
│  Researcher │      │ Writer-Val  │      │ Direct Response  │
│  (研究员)    │      │ Subgraph    │      │ (直接响应)        │
│             │      │             │      │                  │
│• 多轮检索   │      │ ┌─────────┐ │      │• 简单问答        │
│• 信息收集   │◄────►│ │ Writer  │ │      │• 寒暄闲聊        │
│• 事实核查   │      │ │ (撰写)  │ │      │• 快速响应        │
│             │      │ └────┬────┘ │      │                  │
│             │      │ ┌────▼────┐ │      │                  │
│             │      │ │Validator│ │      │                  │
│             │      │ │ (验证)  │ │      │                  │
│             │      │ └─────────┘ │      │                  │
└─────────────┘      └──────┬──────┘      └──────────────────┘
                            │
                            ▼
              ┌─────────────────────────┐
              │   Human Approval (HITL)  │
              │   人机协同审批断点         │
              └─────────────────────────┘
```

### RAG 处理流水线

```
文档入库流程：
PDF 文件 → Docling 解析 → 视觉增强(可选) → 语义切分 → 向量化 → ES 双路索引(BM25+Vector)

查询响应流程：
用户问题 → 向量检索(Top-K) → 重排序(RRF) → 上下文组装 → LLM 生成 → SSE 流式输出
```

### 技术栈

#### 后端技术栈

| 技术 | 说明 | 用途 |
|------|------|------|
| **Python 3.10+** | 运行时 | 后端开发语言 |
| **FastAPI 0.110+** | Web 框架 | 高性能异步 API 服务 |
| **LangChain 0.1+** | LLM 框架 | 大模型调用抽象 |
| **LangGraph 0.2+** | 编排框架 | 多智能体状态图工作流 |
| **Elasticsearch 8.x** | 向量数据库 | 文档存储 & 混合检索 |
| **Redis 7.x** | 缓存/存储 | 语义缓存、会话锁、Checkpointer |
| **Pydantic v2** | 数据验证 | 配置管理、请求校验 |
| **Uvicorn** | ASGI 服务器 | 生产级异步服务 |

#### 前端技术栈

| 技术 | 版本 | 说明 |
|------|------|------|
| **React 18** | ^18.3 | UI 组件化开发 |
| **TypeScript 5.6** | ~5.6 | 类型安全保障 |
| **Vite 6.0** | ^6.0 | 极速构建工具 |
| **Ant Design 5** | ^5.22 | 企业级 UI 组件库 |
| **Zustand 5** | ^5.0 | 轻量级状态管理 |
| **Tailwind CSS 3.4** | ^3.4 | 原子化 CSS 框架 |
| **react-markdown 9** | ^9.0 | Markdown 渲染（支持 GFM 表格） |
| **remark-gfm 4** | ^4.0 | GitHub Flavored Markdown 插件 |
| **axios 1.7** | ^1.7 | HTTP 客户端（非流式请求） |

## 🚀 快速开始

### 方式一：Docker 一键部署（推荐）

```bash
# 1. 克隆项目
git clone <your-repo-url>
cd Finance-agent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入必要的 API Keys

# 3. 启动所有服务
docker-compose up -d --build

# 4. 访问应用
# 前端界面: http://localhost
# API 文档: http://localhost:8000/api/docs
# Elasticsearch: http://localhost:9200
# Redis: localhost:6379
```

### 方式二：本地开发模式

#### 后端启动

```bash
cd backend

# 创建虚拟环境
python -m venv venv

# Windows 激活虚拟环境
venv\Scripts\activate
# Linux/macOS 激活虚拟环境
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入 API Keys

# 启动后端服务
python main.py
# 或使用 Uvicorn
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

#### 前端启动

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器（默认端口 3000）
npm run dev

# 浏览器访问 http://localhost:3000
# Vite Proxy 会将 /api 请求转发到 http://127.0.0.1:8000
```

## ⚙️ 配置说明

### 必需配置（`.env`）

```env
# ========== 大模型 API Keys（至少配置一个） ==========
QWEN_API_KEY=sk-your-qwen-api-key
OPENAI_API_KEY=sk-your-openai-api-key
ZHIPU_API_KEY=your-zhipu-api-key
```

### 可选配置

```env
# ========== Embedding 向量模型 ==========
EMBED_PROVIDER=local                    # local/openai/dashscope/zhipu
EMBED_MODEL_NAME=BAAI/bge-large-zh-v1.5

# ========== LLM 模型 ==========
LLM_MODEL_NAME=qwen3.5-flash-2026-02-23
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# ========== 智能体专用模型 ==========
SUPERVISOR_MODEL_NAME=qwen3-max-2026-01-23
RESEARCH_MODEL_NAME=qwen3.5-flash-2026-02-23

# ========== 数据库 ==========
ES_URL=http://localhost:9200
ES_INDEX_NAME=finance_report
REDIS_URL=redis://localhost:6379/0

# ========== 缓存配置 ==========
CACHE_MODE=semantic                    # hash / semantic
L1_CACHE_TTL=3600

# ========== 视觉增强（可选） ==========
VISUAL_ENHANCE_ENABLED=false
VISION_MODEL_NAME=qwen3-vl-plus-2025-12-19
```

完整配置参考 [backend/.env.example](backend/.env.example)

## 📡 API 接口

### 对话接口

| 方法 | 路径 | 说明 | Content-Type |
|------|------|------|-------------|
| POST | `/api/v1/chat/stream` | 流式对话（SSE） | application/json |
| POST | `/api/v1/chat/sync` | 同步对话 | application/json |
| POST | `/api/v1/chat/approve` | 人机审批（SSE） | application/json |

#### 流式对话示例

```bash
curl -X POST http://localhost:8000/api/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{
    "query": "请分析比亚迪2024年的财务状况",
    "session_id": "session-001",
    "user_id": "user-001"
  }'
```

SSE 响应格式：
```
data: {"content": "根据", "role": "assistant", "done": false}

data: {"content": "财报", "role": "assistant", "done": false}

...

data: {"content": "", "role": "assistant", "done": true}
```

#### 审批接口示例

```bash
curl -X POST http://localhost:8000/api/v1/chat/approve \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "session-001",
    "is_approved": true,
    "user_id": "user-001"
  }'
```

### 文档接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/document/ingest` | 上传并解析文档 |
| GET | `/api/v1/document/status/{task_id}` | 查询处理状态 |

### Swagger UI

启动服务后访问交互式 API 文档：
- **Swagger**: http://localhost:8000/api/docs
- **ReDoc**: http://localhost:8000/redoc

## 🐳 Docker 部署

详细部署教程请参考 [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md)

### 部署方式

| 方式 | 适用场景 | 说明 |
|------|---------|------|
| **全量部署** | 开发/测试 | 一键启动所有服务（前端+后端+ES+Redis） |
| **分开部署** | 生产环境 | 前后端独立部署，独立扩缩容 |

### 服务端口映射

| 服务 | 内部端口 | 外部端口 | 说明 |
|------|---------|---------|------|
| Frontend (Nginx) | 80 | 80 | React 应用托管 |
| Backend (FastAPI) | 8000 | 8000 | RESTful API |
| Elasticsearch | 9200 | 9200 | 向量数据库 |
| Redis | 6379 | 6379 | 缓存/会话存储 |

## 💡 核心功能详解

### 1. 多智能体协作机制

采用 **LangGraph StateGraph** 编排三级智能体：

- **Supervisor（监督者）**
  - 分析用户意图，决定任务路由方向
  - 监控各节点执行状态
  - 处理异常和熔断降级
  
- **Researcher（研究员）**
  - 执行多轮深度检索（最多 2 次）
  - 收集相关事实和数据
  - 支持自动重试和错误恢复
  
- **Writer-Validator 子图（编辑验证沙盒）**
  - **Writer 节点**：基于检索结果撰写深度研报
  - **Validator 节点**：检查研报质量和准确性
  - 支持多轮修改迭代（revision_number）

### 2. 四阶段 RAG 流水线

```
Stage 1: 文档解析（Docling）
  ↓ PDF → 结构化文本（保留表格、图片位置信息）

Stage 2: 视觉增强（可选）
  ↓ 调用视觉大模型提取图表关键信息

Stage 3: 语义切分
  ↓ 基于段落边界的智能分块（chunk_size=350, overlap=50）

Stage 4: 双路索引
  ↓ BM25 关键词索引 + 向量语义索引 → Elasticsearch
```

### 3. 检索增强策略

- **双路召回**：BM25（关键词） + Vector（语义相似度）
- **RRF 融合**：Reciprocal Rank Fusion 多路结果融合
- **重排序**：Cross-Encoder 精排，提升 Top-K 准确率
- **混合查询**：同时支持关键词搜索和自然语言问答

### 4. 语义缓存系统

两种缓存模式可配置：

| 模式 | 实现方式 | 适用场景 |
|------|---------|---------|
| **Hash 模式** | MD5 摘要精确匹配 | 问题完全一致时命中 |
| **Semantic 模式** | 余弦相似度 > 0.92 | 语义相近的问题也能命中 |

### 5. 记忆管理系统

- **短期记忆**（Short-term Memory）
  - 保留最近 N 轮对话上下文
  - 超过阈值自动摘要压缩
  - 支持会话级别的上下文传递

- **长期记忆**（Long-term Memory）
  - 提取并存储用户偏好
  - 支持个性化服务定制
  - 基于 Elasticsearch 持久化存储

### 6. MCP 工具集成

支持通过 `extensions_config.json` 动态配置 MCP 工具：

```json
{
  "servers": {
    "tool_name": {
      "type": "stdio",
      "command": "node",
      "args": ["path/to/server.js"]
    }
  }
}
```

特性：
- OAuth 鉴权支持
- 配置热重载（检测文件变化自动重新加载）
- 支持 stdio/sse/http 多种传输协议

### 7. SSE 流式输出

#### 后端实现

```python
@router.post("/approve")
async def chat_approve_endpoint(request: ApprovalRequest):
    generator = chat_service.approve_workflow(
        session_id=request.session_id,
        is_approved=request.is_approved
    )
    return StreamingResponse(generator, media_type="text/event-stream")
```

#### 前端实现

```typescript
// 使用原生 fetch + ReadableStream 处理 SSE
const response = await fetch('/api/v1/chat/approve', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ session_id, is_approved: true })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  
  const text = decoder.decode(value);
  // 解析 data: {...} 格式，实时更新 UI
}
```

## 🛠️ 开发指南

### 代码规范

- **Python**：遵循 PEP 8，使用类型注解，Pydantic 数据验证
- **TypeScript**：严格模式，ESLint 检查，组件函数式写法
- **Git Commit**：Conventional Commits 规范

### 项目约定

```
backend/
  agent/          # 智能体逻辑（不涉及 HTTP）
  rag/            # RAG 管道（纯数据处理）
  api/            # FastAPI 路由和 Schema
  services/       # 业务服务层（编排逻辑）
  core/           # 基础设施（配置、工厂、日志）

frontend/src/
  api/            # API 封装（只做请求，不做业务）
  components/     # UI 组件（展示层）
  hooks/          # 自定义 Hooks（副作用处理）
  stores/         # Zustand Store（状态管理）
  pages/          # 页面组件（路由级别）
```

### 常用命令

```bash
# 后端
cd backend
python main.py                          # 启动服务
pytest tests/                           # 运行测试
ruff check .                            # 代码检查

# 前端
cd frontend
npm run dev                             # 开发服务器
npm run build                           # 生产构建
npm run lint                            # ESLint 检查
tsc --noEmit                            # TypeScript 类型检查
```

## 🔧 故障排查

### 常见问题

#### 1. 前端无法连接后端

确认 Vite Proxy 配置正确（[vite.config.ts](frontend/vite.config.ts)）：
```typescript
proxy: {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
}
```

#### 2. SSE 流式输出中断

确保前端使用 `fetch + ReadableStream`，不要使用 `axios.post`（不支持流式读取）。

#### 3. Elasticsearch 连接失败

检查 ES 是否正常运行：
```bash
curl http://localhost:9200/_cluster/health
```

#### 4. Redis 连接失败

确认 Redis 服务已启动：
```bash
redis-cli ping
# 应返回 PONG
```

## 📝 许可证

MIT License

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

---

**技术支持**：如有问题，请提交 Issue 或查看 [DOCKER_DEPLOYMENT.md](DOCKER_DEPLOYMENT.md) 部署教程。
