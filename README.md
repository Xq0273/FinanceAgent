

# <p align="center">🏦 Finance Agent</p>

<p align="center">
  <strong>智能金融分析多智能体系统</strong>
</p>

<p align="center">
  <img src="pic/智能对话.png" width="45%" />
  <img src="pic/文档管理.png" width="45%" />
</p>

---

## ✨ 核心功能

### 🤖 多智能体协作

> Orchestrator（任务规划）→ Dispatcher（任务调度）→ Researcher / Analyst / Writer（并行执行）→ Answer Agent（输出）

- **Orchestrator** — 意图解析 · 置信度评估 · 执行计划生成 · 进度监控 · 异常重规划
- **Dispatcher** — 按依赖关系批量调度任务 · 分组派发到对应 Agent
- **Researcher** — 并行检索 PDF 年报/研报 · 提取财务数据 · 去重合并
- **Analyst** — 财务指标计算 · 杜邦分析 · 行业对标
- **Writer** — 模板驱动研报生成 · 数据缺口标注 · 引用溯源
- **Human Review** — 人工审批断点 · 驳回触发重写（最多 3 次）
- **Answer Agent** — 最终输出格式化 · SSE 流式推送

### 📄 RAG 文档处理

> PDF 解析 → 语义切分 → BGE 向量化 → Milvus 存储 → 混合检索 → BGE Reranker 重排

### ✅ 人工审核机制

> Writer 生成研报后暂停于 `human_review` 断点，支持 **审批通过 / 驳回重写**

### ⚡ SSE 流式输出

> 实时推送 Agent 状态 · 工具执行结果 · token 流 · 研报草稿

### 🧠 记忆系统

> 短期记忆（会话摘要压缩）+ 长期记忆（Redis 混合检索）

---

## 🏗 系统架构

### 多智能体协作流程

```
                    用户查询
                        │
                        ▼
           ┌──────────────────────────────┐
           │       Orchestrator           │
           │   解析意图 & 生成执行计划      │
           └──────────────────────────────┘
                        │
                        ▼
           ┌──────────────────────────────┐
           │        Dispatcher            │
           │      任务调度与派发           │
           └──────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
   ┌─────────┐    ┌──────────┐   ┌─────────┐
   │Researcher│   │ Analyst  │   │ Writer  │
   │ RAG检索  │   │指标分析   │   │研报生成  │
   └────┬────┘    └────┬─────┘   └────┬────┘
        └───────────────┼───────────────┘
                        ▼
           ┌──────────────────────────────┐
           │       Orchestrator            │
           │        监控进度               │
           └──────────────────────────────┘
                        │
           ┌────────────┴────────────┐
           ▼                         ▼
    还有待执行任务?              Human Review
    ── 是 → Dispatcher           (人工审核)
    ── 否 → Answer Agent      审批 / 驳回 / 通过
           │                         │
           ▼                         ▼
       最终回复                  Answer Agent
                                      │
                                      ▼
                                    结束
```

### RAG 文档处理流水线

```
PDF 上传
    │
    ▼
 Docling 解析 ──▶ Vision 视觉增强 ──▶ 语义切分
                                            │
                                            ▼
                              BGE 向量化 ──▶ Milvus 存储
                                                      │
                                    ┌─────────────────┘
                                    ▼
               双路混合检索 (Dense + BM25)
                           │
                           ▼
                      BGE Reranker 重排
                           │
                           ▼
                    注入 LLM 上下文
```

---

## 🛠 技术栈

| 层级 | 技术选型 |
|:-----|:---------|
| **运行时** | Python 3.10+ · FastAPI · Uvicorn |
| **智能体编排** | LangGraph 0.2+ (StateGraph + 条件路由 + Redis Checkpoint) |
| **大语言模型** | LangChain ChatOpenAI (OpenAI / 通义千问 / 智谱多端点) |
| **向量数据库** | Milvus 2.5+ (Dense + BM25 混合检索) |
| **缓存与状态** | Redis 7+ (语义缓存 · 令牌桶限流 · Graph Checkpoint · 记忆系统) |
| **Embedding** | BAAI/bge-large-zh-v1.5 (本地部署) |
| **Reranker** | BAAI/bge-reranker-base (本地部署) |
| **PDF 解析** | Docling + pypdfium2 |
| **前端** | React 18 + Vite + Ant Design + Zustand + SSE |

---

## 📁 项目结构

```
backend/
├── api/                              # FastAPI 路由与接口
│   ├── server.py                     # 应用工厂 · 全局异常处理 · 降级机制
│   ├── routers/
│   │   ├── chat.py                   # 对话接口 (SSE流式 / 同步 / 审批)
│   │   └── document.py              # 文档上传与解析状态
│   ├── schemas/                      # Pydantic 请求响应模型
│   └── deps.py                       # 依赖注入
│
├── core/                             # 核心基础设施
│   ├── harness.py                    # 资源管理器 (启动 / 降级 / shutdown)
│   ├── lifecycle.py                  # 降级等级管理
│   ├── exceptions.py                # 自定义异常
│   ├── llm_safety.py                # LLM 安全调用 (重试 / fallback / 缓存 / 截断)
│   ├── orchestration_guard.py       # 编排守护器 (步数 / 环路 / 超时检测)
│   ├── metrics.py                   # 指标收集 (调用计数 / P95 延迟)
│   ├── tool_proxy.py                 # 工具代理 (熔断 / 重试 / 超时)
│   ├── rate_limiter.py              # 令牌桶限流
│   ├── logger.py                    # 日志 (trace_id 链路追踪)
│   ├── settings.py                  # Pydantic Settings 配置
│   ├── factory/                     # LLM / Redis 工厂模式
│   └── mcp/                         # MCP 工具管理
│
├── graph/                            # LangGraph 多智能体
│   ├── state.py                     # AgentState 状态定义
│   ├── workflow.py                  # 图构建 · 条件路由 · 错误边界
│   ├── nodes/
│   │   ├── orchestrator.py          # 任务规划与监控
│   │   ├── dispatcher.py            # 任务调度与派发
│   │   ├── researcher.py            # 文档检索 (RAG)
│   │   ├── analyst.py               # 财务指标分析
│   │   ├── writer.py                # 研报生成
│   │   └── answer_agent.py          # 输出格式化
│   └── tools/
│       ├── calculate_metrics.py     # 财务比率计算
│       ├── search_reports.py         # 文档检索
│       ├── industry_benchmark.py    # 行业对标
│       └── web_search.py            # 网页搜索
│
├── memory/                           # 记忆系统
│   ├── types.py                     # 记忆数据结构
│   ├── store.py                     # Redis 存储与混合检索
│   ├── extractor.py                 # LLM 记忆提取
│   ├── short_term.py                # 短期记忆 (会话摘要压缩)
│   └── manager.py                   # 记忆读写路由
│
├── rag/                              # RAG 流水线
│   ├── pipeline.py                   # 文档入库编排
│   ├── parser/pdf_parser.py         # Docling PDF 解析
│   ├── splitter/pdf_splitter.py     # 语义切分
│   ├── store.py                      # Milvus 写入
│   ├── retriever/                  # 混合检索 (Dense + BM25)
│   ├── reranker/                    # BGE Reranker 重排
│   └── models/                      # Embedding / Reranker 模型封装
│
├── services/                         # 业务服务
│   ├── chat_service.py              # 对话服务 (SSE 流 / 状态管理)
│   ├── document_service.py          # 文档服务
│   └── cache.py                     # 语义缓存
│
└── main.py                           # 入口文件

frontend/
├── src/
│   ├── api/                         # API 调用
│   │   ├── chat.ts                  # 对话接口 (SSE 流式)
│   │   ├── document.ts              # 文档接口
│   │   └── config.ts               # 接口配置
│   ├── components/
│   │   ├── Chat/
│   │   │   ├── ChatPanel.tsx        # 对话主面板
│   │   │   ├── MessageList.tsx      # 消息列表
│   │   │   ├── MessageItem.tsx      # 单条消息
│   │   │   ├── InputArea.tsx         # 输入区域
│   │   │   ├── DraftPanel.tsx        # 研报草稿预览
│   │   │   ├── ToolPreviewCard.tsx   # 工具执行卡片
│   │   │   └── AgentStatus.tsx       # Agent 状态显示
│   │   ├── Document/
│   │   │   ├── UploadPanel.tsx       # 上传面板
│   │   │   ├── DocumentList.tsx      # 文档列表
│   │   │   └── TaskStatusPanel.tsx   # 解析状态
│   │   ├── Common/
│   │   │   ├── ApprovalModal.tsx    # 审批弹窗
│   │   │   ├── DegradationBanner.tsx # 降级提示
│   │   │   └── LoadingSpinner.tsx    # 加载动画
│   │   └── Layout/
│   │       ├── Layout.tsx            # 主布局
│   │       ├── Header.tsx             # 顶栏
│   │       └── Sidebar.tsx           # 侧边栏
│   ├── hooks/
│   │   ├── useChatStream.ts          # SSE 流式对话
│   │   ├── useHealthCheck.ts         # 健康检查
│   │   └── useSession.ts            # 会话管理
│   ├── stores/
│   │   ├── chatStore.ts             # 对话状态
│   │   ├── documentStore.ts          # 文档状态
│   │   └── sessionStore.ts         # 会话状态
│   ├── pages/
│   │   ├── ChatPage.tsx             # 对话页面
│   │   └── DocumentPage.tsx        # 文档管理页面
│   └── types/api.ts                # API 类型定义
```

---

## 🚀 快速开始

### 环境要求

- Python 3.10+ · Node.js 18+
- Milvus 2.4+ (Standalone) · Redis 7+

### 后端

```bash
cd backend

# 创建虚拟环境
python -m venv venv
source venv/bin/activate        # Linux / macOS
# .\venv\Scripts\activate       # Windows

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 API Keys 和数据库连接

# 启动服务
python main.py

# 访问 API 文档: http://localhost:8000/api/docs
```

### 前端

```bash
cd frontend

npm install
npm run dev

# 访问: http://localhost:3000
```

---

## 🔌 API 接口

> 以下接口均以 `/api/v1` 为前缀。

### 对话

| 接口 | 方式 | 说明 |
|:-----|:-----|:-----|
| `/chat/stream` | POST | SSE 流式对话 |
| `/chat/sync` | POST | 同步对话 |
| `/chat/approve` | POST | 审批 / 驳回 |

**流式对话** `POST /chat/stream`

```json
{
  "query": "贵州茅台2024年盈利能力分析",
  "session_id": "abc123",
  "user_id": "user001",
  "stream": true
}
```

**审批** `POST /chat/approve`

```json
{
  "session_id": "abc123",
  "is_approved": true,
  "feedback": ""
}
```

### 文档

**上传文档** `POST /document/upload`

```json
{
  "file": "<binary>",
  "index_name": ""
}
```

---

## ⚙️ 配置说明

| 变量 | 说明 | 默认值 |
|:-----|:-----|:-------|
| `LLM_BASE_URL` | 生成模型 base_url | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `LLM_API_KEY` | 生成模型 API Key | `-` |
| `LLM_MODEL_NAME` | 生成模型名称 | `qwen3.5-flash-2026-02-23` |
| `ROUTER_MODEL_NAME` | Router 节点模型 | `mimo-v2.5-pro` |
| `MILVUS_HOST` | Milvus 地址 | `localhost` |
| `MILVUS_PORT` | Milvus 端口 | `19530` |
| `MILVUS_COLLECTION_NAME` | 集合名称 | `financial_reports` |
| `EMBED_PROVIDER` | Embedding 提供商 | `local` |
| `EMBED_MODEL_NAME` | Embedding 模型 | `BAAI/bge-large-zh-v1.5` |
| `RERANK_MODEL_NAME` | Reranker 模型 | `BAAI/bge-reranker-base` |
| `REDIS_URL` | Redis 连接 URL | `redis://localhost:6379/0` |
| `VISUAL_ENHANCE_ENABLED` | 是否启用视觉增强 | `false` |

---

## 📖 工作流程详解

### 1. 对话流程

```
用户查询 → Orchestrator 解析意图
         → 置信度 < 0.7 ? 反问确认 : 生成执行计划
         → Dispatcher 按依赖关系派发任务
         → Researcher / Analyst 并行执行
         → Orchestrator 监控进度
         → 所有任务完成 → Writer 生成研报
         → 暂停于 human_review 断点
         → 用户审批通过 → Answer Agent 格式化输出
         → 用户驳回 → Writer 重写 (最多 3 次)
         → SSE 流式推送状态 / token / 工具结果 / 草稿
```

### 2. 文档入库流程

```
PDF 上传 → Docling 解析 → Vision 视觉增强(可选)
         → LlamaNodeChunker 语义切分
         → BGE 向量化
         → 写入 Milvus 向量数据库
```

### 3. 检索流程

```
用户查询 → BGE 向量化
        → 混合检索 (Dense + BM25) → Top-K 召回
        → BGE Reranker 重排
        → 注入 LLM 上下文用于生成
```
