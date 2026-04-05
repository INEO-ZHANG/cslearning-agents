# 系统智能学习伙伴

基于 `LangGraph + FastAPI + Vue 3` 的前后端分离项目骨架，围绕计算机科学与编程学习场景，提供三条核心能力：

- 根据学习进度推荐学习资源
- 生成练习题并给出 AI 点评
- 基于引用资料进行答疑解惑

## 目录结构

```text
.
├── apps
│   ├── api        # 独立后端：FastAPI + LangGraph
│   └── web        # 独立前端：Vue 3 + Vite + Pinia + Element Plus
├── packages
│   └── shared-types  # 前端与 API SDK 共用的类型定义
└── docker-compose.yml
```

这套实现是物理目录分离的前后端架构：

- 前端入口在 `apps/web`
- 后端入口在 `apps/api`
- 前后端通过 `REST + SSE` 通信

当前支持按主题保存学习进度：

- 首页可切换 `Python 基础`、`数据结构`、`算法思维`
- 同一用户会按 `(learner_id, theme_id)` 分别保存学习画像
- 仪表盘、推荐、练习、答疑都会跟随当前主题切换

## 当前实现

### 后端

- `GET /api/themes`：返回当前支持的学习主题
- `GET /api/dashboard`：返回某个主题下的学习画像、掌握度、路线图、今日任务与最近活动
- `POST /api/recommendations/generate`：通过 `RecommendationSubgraph` 生成资源推荐；每次都会联网搜索，并与本地资料融合排序
- `POST /api/exercises/generate`：通过 `ExerciseSubgraph` 生成 3 题练习包
- `POST /api/exercises/{id}/submit`：提交答案，优先由大模型评分并更新掌握度
- `POST /api/qa/ask`：通过 `TutorSubgraph` 流式返回答疑结果
- `POST /api/content/upload`：模拟内容导入、切块与知识点打标

后端当前默认优先使用 `PostgreSQL + Redis + pgvector`：

- PostgreSQL 持久化学习画像、练习、推荐记录和资料库
- pgvector 存储资源向量，支持语义检索
- Redis 缓存学习快照和热点练习数据
- 首次建库时会自动写入 demo 学习画像与一批内置基础资料，避免完全空库启动
- 当数据库不可用时，后端会按配置回退到内存仓储层，避免本地开发直接起不来

后端现在已经接入 `embedding` 检索链路：

- 资料入库时会自动向量化
- 推荐和答疑会优先走 embedding 语义检索
- 当前持久化模式下使用 `pgvector + 余弦相似度召回`
- 不连接数据库时会自动回退为“内存向量索引 + 余弦相似度召回”

内容导入支持两种模式：

- 直接上传正文：传 `markdown/pdf` 的 `content`
- 传真实网页链接：传 `link + url`，后端会自动抓取网页正文、打标签并入库

资源推荐也支持自动补库：

- 推荐流程会先查本地资料库
- 每次生成推荐都会联网搜索公开网页
- 如果配置了 `SERPAPI_API_KEY`，会优先走 `SerpApi MCP` 搜索；未配置时回退到内置网页搜索策略
- 抓取成功后会把正文入库，再参与本次推荐和后续问答引用
- 最终推荐结果会把“本地资料 + 本次联网结果”一起融合排序
- 搜索层会优先尝试 `DuckDuckGo HTML/Lite`，如果搜索引擎没有返回结果，会退回到一组按知识点维护的公开资料目录

### 前端

- 学习仪表盘：主题切换、知识图谱掌握度、今日任务、近期学习活动
- 资源推荐页：一键生成推荐并查看推荐理由
- 练习工作台：选择知识点、生成练习、提交答案、查看 AI 点评
- 导师问答页：通过 SSE 流式显示答疑过程、最终回答和引用资料

当前内置三条主题化学习路径：

- `Python 基础`：变量、条件、循环、函数、集合、字符串
- `数据结构`：栈/队列、链表、树、图、堆
- `算法思维`：递归、复杂度、排序/查找、二分查找、动态规划

## 本地启动

### 一键启动前后端

如果你已经激活了自己的 Python 环境，并完成过依赖安装，可以直接在项目根目录执行：

```bash
npm run dev:all
```

这条命令会自动：

- 尝试启动 `docker compose` 中的 PostgreSQL / Redis
- 启动后端 `uvicorn`
- 启动前端 `Vite`
- 将日志写入 `.logs/`
- 将进程 PID 写入 `.run/`

停止前后端：

```bash
npm run stop:all
```

如果脚本提示缺少依赖，请先确保：

- 已激活你的 Python 环境，例如 `conda activate agent`
- 后端依赖已安装：`cd apps/api && pip install -e .`
- 前端依赖已安装：项目根目录执行 `npm install`

### 1. 启动基础设施

```bash
docker compose up -d
```

默认会创建两个命名卷：

- `pgdata`：持久化 PostgreSQL 数据与 pgvector 资源索引
- `redisdata`：持久化 Redis 数据

这意味着只要你不主动删除 volume，学习画像、资料库、练习记录和向量索引不会因为重启容器而丢失。

### 2. 启动后端

先配置后端环境变量：

```bash
cd apps/api
cp .env.example .env
```

然后至少填写：

```env
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-5-mini
STORAGE_BACKEND=postgres
STORAGE_FALLBACK_TO_MEMORY=true
POSTGRES_URL=postgresql://cslearning:cslearning@localhost:5432/cslearning
REDIS_URL=redis://localhost:6379/0
CACHE_ENABLED=true
REDIS_CACHE_TTL_SECONDS=300
OPENAI_EMBEDDING_API_KEY=
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_EMBEDDING_BASE_URL=
SERPAPI_API_KEY=
SERPAPI_MCP_URL=
SERPAPI_ENGINE=google
WEB_SEARCH_LITE_ENGINE_URL=https://lite.duckduckgo.com/lite/
WEB_SEARCH_USER_AGENT=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36
```

说明：

- `OPENAI_API_KEY` 只放后端 `apps/api/.env`
- 不要放到前端 `apps/web/.env`
- 如果没有配置 `OPENAI_API_KEY`，系统会自动回退到 `MockTeachingModel`
- 如果 `STORAGE_BACKEND=postgres`，系统会自动初始化表结构、`vector` 扩展和 demo 学习画像
- 初始化数据库时还会自动写入一批 Python / 数据结构基础资料，供推荐与 Tutor 页直接检索
- 如果 PostgreSQL 不可用且 `STORAGE_FALLBACK_TO_MEMORY=true`，系统会自动回退到内存仓储
- 如果聊天模型和 embedding 模型不是同一家，可以分别配置 `OPENAI_BASE_URL` 与 `OPENAI_EMBEDDING_BASE_URL`
- 如果没有配置 embedding 接口，系统会自动回退到本地 hash embedding，方便开发和测试
- 如果配置了 `SERPAPI_API_KEY`，推荐链路会优先使用官方托管的 `SerpApi MCP` 做联网搜索
- `SERPAPI_MCP_URL` 可选；留空时默认使用 `https://mcp.serpapi.com/{SERPAPI_API_KEY}/mcp`
- 如果未配置 `SerpApi` 或调用失败，系统会自动回退到当前内置网页搜索实现

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. 启动前端

```bash
npm install
npm run dev:web
```

默认前端地址为 `http://localhost:5173`，后端地址为 `http://localhost:8000`。

开发模式下，前端默认通过 `Vite /api proxy` 转发到后端，所以浏览器不需要直接访问 `localhost:8000`。这对 `WSL/Windows` 混合环境更稳定。

如果你需要自定义后端地址，可在 `apps/web/.env.local` 中设置：

```env
VITE_API_BASE_URL=
VITE_DEV_PROXY_TARGET=http://127.0.0.1:8000
```

后端启动后可以检查：

```bash
curl http://localhost:8000/api/health
```

如果 `model_backend` 返回 `openai`，说明已经走 OpenAI 接口；如果是 `mock`，通常说明没有读取到 `OPENAI_API_KEY`。

健康检查还会返回：

- `embedding_backend`
- `embedding_model`
- `storage_backend`
- `cache_backend`

如果这里显示 `openai`，说明当前 RAG 检索已使用真实 embedding 模型；如果显示 `hash`，则说明当前仍在使用本地回退向量器。
如果 `storage_backend` 显示 `postgres`，说明当前数据不会因为重启而丢失；如果显示 `memory`，则仍然是临时内存模式。

### 4. 导入引用资料

直接上传正文：

```bash
curl -X POST http://localhost:8000/api/content/upload \
  -H "Content-Type: application/json" \
  -d '{
    "source_type": "markdown",
    "theme_id": "algorithms",
    "title": "递归笔记",
    "content": "递归 的关键是终止条件与递推关系。"
  }'
```

从真实网页抓取并入库：

```bash
curl -X POST http://localhost:8000/api/content/upload \
  -H "Content-Type: application/json" \
  -d '{
    "source_type": "link",
    "theme_id": "algorithms",
    "url": "https://real-site.example.com/recursion-guide"
  }'
```

说明：

- `link` 类型会自动抓取网页正文，而不是只保存 URL
- 在 `postgres` 存储模式下，抓取后的资料会持久化到数据库并写入 pgvector
- 抓取后的正文会自动做关键词打标，再进入推荐与问答引用链路

## 测试与验证

后端测试：

```bash
cd apps/api
pytest
```

前端测试：

```bash
npm run test:web
```

本轮实现已完成的本地静态验证：

- `python -m compileall apps/api/app apps/api/tests`

## 后续扩展建议

- 为 `pgvector` 补充 HNSW / IVFFlat 索引与迁移脚本
- 为内容上传补充 PDF 解析与异步任务队列
- 为练习题增加在线代码执行与判题沙箱
