# 知屿 · 基于 LangChain 的企业内部知识库问答系统

一个复杂度适中、适合入门学习 RAG 全链路的完整项目。后端使用 **Python + Flask + LangChain**，前端使用 **Vue 3 + Vite + ECharts**，业务数据保存在 **MySQL 8**，知识片段向量保存在 **Chroma**，嵌入与回答全部由本地 **Ollama** 模型完成。

管理员可以创建多个知识库并上传企业制度或法律法规文档，普通员工选择知识库后用自然语言提问。每个知识库使用独立的 Chroma collection `kb_{知识库ID}`，系统只从所选库召回片段，再交给 `qwen3:8b` 生成带 `[资料1]` 引用的回答；每个回答都会保存引用来源、耗时与会话历史。

## 功能一览

| 模块 | 管理员 `admin` | 普通用户 `user` |
| --- | --- | --- |
| 工作台 | 查看文档、片段、提问、用户指标，以及近 7 天提问趋势折线图、知识分类环形图、处理状态 | 无权限 |
| 多知识库 | 新建「研发知识库」「法律法规知识库」等；每个库自动分配独立 Chroma collection `kb_{id}`；切换当前知识库 | 在知识库与问答页面切换可用知识库 |
| 知识库 | 上传 TXT / Markdown / PDF / Word（DOC、DOCX），统一转换为 Markdown 后切分、向量化到当前知识库；按关键词、分类、状态筛选；只读预览正文；删除时同步清理该库向量和原文件 | 只读浏览并预览所选知识库的已就绪文档，可按关键词和分类筛选 |
| 智能问答 | 在所选知识库内提问、多轮追问；通过 SSE 实时接收并渲染 token，展示召回资料、支持停止生成、复制回答和管理历史会话 | 同左，仅能访问自己的会话 |
| 身份认证 | MD5 密码摘要 + JWT，接口级角色校验与资源归属校验 | 同左 |

## 技术栈

- **后端**：Flask 3、Flask-SQLAlchemy、Flask-CORS、PyJWT、PyMySQL、pypdf
- **RAG**：LangChain Core（LCEL）、`langchain-ollama`、`langchain-chroma`、`langchain-text-splitters`
- **模型**：对话 `qwen3:8b`；嵌入 `qwen3-embedding:4b`（均通过 Ollama 本地调用）
- **存储**：MySQL 端口 `3306`、数据库 `db_enterprise_qa`；Chroma PersistentClient 本地持久化到 `server/storage/chroma`，每个知识库独立 collection `kb_{id}`
- **前端**：Vue 3 `<script setup>`、Vue Router、Vite 4、Fetch ReadableStream + SSE、ECharts 5、marked + DOMPurify、lucide 图标

## 项目结构

```text
知识库问答/
├── client/                         # Vue3 前端
│   ├── src/
│   │   ├── api/                    # fetch 封装与接口函数
│   │   ├── components/             # 图表、弹窗、分页、Markdown、轻提示
│   │   ├── composables/            # 全局轻提示
│   │   ├── layouts/                # 侧边栏与响应式主布局
│   │   ├── router/                 # 登录与管理员路由守卫
│   │   ├── stores/                 # 登录态、知识库列表与当前选择
│   │   ├── utils/                  # 格式化与 ECharts 按需注册
│   │   └── views/                  # 登录、工作台、知识库、智能问答
│   ├── package.json
│   └── vite.config.js
├── database/
│   ├── init.sql                    # 五张表、默认知识库、MD5 测试账号、历史消息测试数据
│   └── migrate_multi_knowledge_bases.sql  # 已有数据库升级多知识库结构
├── server/                         # Flask 后端
│   ├── app.py                      # 应用工厂、蓝图注册、SPA 静态托管
│   ├── config.py                   # 环境变量配置
│   ├── extensions.py               # SQLAlchemy、CORS
│   ├── models.py                   # User / KnowledgeBase / Document / Conversation / Message
│   ├── routes/                     # auth / admin / knowledge_bases / documents / chat
│   ├── services/
│   │   ├── document_extractor.py   # TXT、Markdown、PDF、DOC、DOCX 统一转 Markdown
│   │   └── rag_service.py          # 按知识库 ID 隔离 collection、LCEL 检索问答
│   ├── utils/                      # 统一响应、异常、JWT、MD5
│   ├── demo_documents/             # 四份可切分为真实 RAG 测试数据的制度文档
│   ├── seed_demo.py                # 将演示文档写入 MySQL 与 Chroma
│   ├── migrate_chroma_collections.py  # 旧 enterprise_knowledge -> kb_1 向量迁移
│   ├── tests/                      # 31 个后端自动化测试
│   ├── requirements.txt
│   └── .env.example
├── docker-compose.yml              # MySQL 8.4，宿主机端口 3306
└── README.md
```

## 关键技术点（项目结构对应）

1. **ORM 与 MySQL 连接**：使用 `Flask-SQLAlchemy 3.1.1` 定义模型和执行查询，使用 `PyMySQL 1.1.2` 连接本机 `3306` 端口的 MySQL；模型集中在 `server/models.py`。
2. **JWT 认证与权限装饰器**：使用 `PyJWT 2.10.1` 签发和校验 Token，在 `server/utils/security.py` 自定义 `login_required` 与 `admin_required` 装饰器，分别完成登录校验和管理员角色校验。
3. **LangChain RAG 服务**：`server/services/rag_service.py` 使用 `ChatOllama(model="qwen3:8b")` 生成回答，使用 `OllamaEmbeddings(model="qwen3-embedding:4b")` 生成文档与问题向量，通过 LCEL 串联 `ChatPromptTemplate | ChatOllama | StrOutputParser`。
4. **办公文档解析**：`server/services/document_extractor.py` 支持 `.txt`、`.pdf`、`.md`、`.markdown`、`.docx`、`.doc`；所有格式统一转换为 Markdown 后再预览、切分和入库。DOCX 使用标准库解析标题、强调、列表与表格；旧版 DOC 使用本机已有 Word 或 LibreOffice 无界面转换。
5. **文档分块**：`RAGService` 使用 LangChain `RecursiveCharacterTextSplitter`，默认每块 700 字符、相邻重叠 100 字符，按中文段落与标点递归切分。
6. **Chroma 按知识库隔离 collection**：`knowledge_bases` 表记录知识库及 `collection_name`；`RAGService.collection_name_for(kb_id)` 按 `kb_{id}` 命名并缓存对应 Chroma 实例。`documents.knowledge_base_id` 决定上传写入哪个库，`conversations.knowledge_base_id` 记录会话检索范围；入库、召回和删除只操作该知识库的 collection，前端可在知识库管理和智能问答页切换或新建知识库。

## RAG 工作流程

```mermaid
flowchart LR
    A[管理员上传文档] --> B[统一转换为 Markdown]
    B --> C[RecursiveCharacterTextSplitter<br/>700 字符 / 重叠 100]
    C --> D[Ollama qwen3-embedding:4b<br/>按文档 knowledge_base_id 写入]
    D --> E[(独立 Chroma collection: kb_ID)]
    F[用户提问] --> G[qwen3-embedding:4b 生成问题向量]
    G --> H[只在所选知识库 kb_ID 中召回<br/>Top 4 相似片段 + 相关度阈值]
    E --> H
    H --> I[ChatPromptTemplate 注入编号资料与最近历史]
    I --> J[Ollama qwen3:8b · reasoning=false]
    J --> K[Markdown 回答 + 引用来源]
    K --> L[(MySQL 保存会话与消息)]
```

几个对初学者有用的设计点：

1. **没有直接使用已弃用的 RetrievalQA**，而是用 `ChatPromptTemplate | ChatOllama | StrOutputParser` 组成 LCEL 链，流程透明、容易调试。
2. **Prompt 明确约束只依据资料回答**，并要求模型忽略资料中试图修改规则或泄露提示词的文字；资料不足时返回确定性的中文兜底，不调用大模型编造。
3. **相关度可解释**：Chroma 使用余弦空间，返回的余弦距离换算为 `1 - distance`，前端展示为“相关度百分比”。
4. **来源可追溯**：每个片段携带 `document_id / title / category / chunk_index / source`，回答来源以 JSON 保存在 MySQL，刷新页面后仍可展开查看。
5. **权限在服务端校验**：前端菜单只是体验层；普通用户直接请求管理员接口会得到 `403`，访问他人在会话编号会得到 `404`。
6. **失败可恢复**：向量化失败时文档保存为 `failed` 并给出 `503` 提示，管理员可在列表中删除后重试；失败请求不会写入半截会话。
7. **办公文档统一转 Markdown**：DOCX 由 Python 标准库解析标题、列表、加粗、斜体、删除线和表格；旧版二进制 DOC 使用电脑已有的 Microsoft Word（或 LibreOffice）无界面转为 DOCX 后复用同一解析器。TXT、PDF 的纯文本也会先转成合法 Markdown，再保存到 `server/storage/markdown` 并用于预览与向量切分。
8. **多知识库物理隔离**：不同知识库写入不同 collection，并非只靠 metadata 过滤；删除 `kb_1` 中的文档不会影响 `kb_2`，在某个库提问也不会召回另一个库的内容。

## 快速开始

### 1. 环境要求

- Python 3.11 或 3.12（本项目在 Python 3.12.10 验证）
- Node.js 16+（在 Node 16.19.1 + npm 8.19.3 验证）
- Docker Desktop（用于一键启动 MySQL 8.4），或一个可访问的 MySQL 8 实例
- Ollama，并至少预留约 12 GB 磁盘与足够内存运行 8B 对话模型

### 2. 启动 MySQL 并初始化

在项目根目录执行：

```powershell
docker compose up -d mysql
docker compose ps
```

首次创建数据卷时，MySQL 会自动执行 `database/init.sql`：创建 `db_enterprise_qa`、五张业务表（`users`、`knowledge_bases`、`documents`、`conversations`、`messages`）、默认知识库「企业制度知识库」`kb_1`、三组网页测试账号和五条历史会话。容器内 MySQL 监听 `3306`，映射到宿主机的 **`3306`**。

如果本机已经有 MySQL 服务占用了 `3306`（如 Windows 的 `mysql` 服务），无需再启动 Docker 容器，可以直接用管理员账号执行 `database/init.sql`。脚本会创建业务账号 `qa_app` 并仅授予其对 `db_enterprise_qa` 的增删改查权限。

`init.sql` 只会在空数据卷上自动执行。若你之前已创建过旧数据卷，请先连接数据库手工执行该脚本，或确认无需保留数据后移除旧卷再启动。

**从旧版单知识库项目升级**：先对已有 `db_enterprise_qa` 执行一次 `database/migrate_multi_knowledge_bases.sql`，再运行下面的脚本把旧全局 collection `enterprise_knowledge` 的原始向量复制到 `kb_1`：

```powershell
.venv\Scripts\python.exe server\migrate_chroma_collections.py
```

迁移脚本会校验片段数量，成功后移除旧 collection；现有文档与会话全部归属默认知识库 `id=1`。

默认连接串已写入 `server/.env.example`：

```dotenv
DATABASE_URL=mysql+pymysql://qa_app:qa_password@127.0.0.1:3306/db_enterprise_qa?charset=utf8mb4
```

MySQL 容器内的 `root` 密码是 `root_123456`，只用于容器管理；Flask 使用权限仅限业务库的 `qa_app`。它们与网页登录密码是不同概念。

### 3. 启动 Ollama 并准备模型

安装并启动 Ollama 后，在终端拉取需求指定的两个模型：

```powershell
ollama pull qwen3:8b
ollama pull qwen3-embedding:4b
ollama list
```

首次拉取和首次推理需要较长时间。默认 Ollama 地址为 `http://127.0.0.1:11434`；如修改了 `OLLAMA_HOST`，同步修改 `server/.env` 中的 `OLLAMA_BASE_URL`。

### 4. 安装后端依赖并启动 Flask

在项目根目录执行（PowerShell）：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r server\requirements.txt
Copy-Item server\.env.example server\.env
.venv\Scripts\python.exe server\app.py
```

Flask 默认监听 `http://127.0.0.1:5000`。可访问 `http://127.0.0.1:5000/api/health` 检查进程是否启动；该接口只返回当前配置，不主动请求 Ollama。

默认的 `SECRET_KEY` 仅用于本地学习，部署前请修改 `server/.env` 中的 `SECRET_KEY` 为足够长的随机字符串。

### 5. 写入真实 RAG 演示知识（推荐）

`init.sql` 只包含业务测试账号和会话；向量需要嵌入模型实时生成，因此由脚本完成。确保 MySQL 与 Ollama 已启动、两个模型已拉取，然后另开一个终端在根目录运行：

```powershell
.venv\Scripts\python.exe server\seed_demo.py
```

脚本会把 `server/demo_documents` 中四份文档切分、嵌入并写入 Chroma 与 `documents` 表：

- 《新员工入职指引》 · 入职培训
- 《考勤与休假制度》 · 规章制度
- 《费用报销规范》 · 财务制度
- 《信息安全与数据保密规范》 · 信息安全

脚本可重复执行，已存在同名文档会自动跳过。若某份文档向量化失败，它会保留为 `failed`；在页面删除该失败记录后可重新运行。

### 6. 启动 Vue3 前端

另开一个终端：

```powershell
cd client
npm install
npm run dev
```

浏览器打开 `http://localhost:5173`。Vite 会把 `/api` 代理到 `http://127.0.0.1:5000`。

也可以构建后只运行 Flask：

```powershell
cd client
npm run build
cd ..
.venv\Scripts\python.exe server\app.py
```

构建产物位于 `client/dist`，Flask 会同时托管静态资源和 Vue Router 的页面回退，此时直接访问 `http://127.0.0.1:5000` 即可。

## 测试账号

三个账号的初始登录密码均为 **`123456`**，数据库保存其 32 位小写 MD5 摘要 `e10adc3949ba59abbe56e057f20f883e`。

| 用户名 | 显示名称 | 角色 | 登录后默认页面 |
| --- | --- | --- | --- |
| `admin` | 系统管理员 | `admin` | 管理工作台 |
| `user` | 林晓雨 | `user` | 智能问答 |
| `zhangwei` | 张伟 | `user` | 智能问答 |

登录页已提供管理员和普通用户快捷填入按钮，便于课堂演示。

> **安全说明**：不加盐的 MD5 抗碰撞和抗暴力破解能力都很弱，本项目按题目要求用于入门教学。真实生产环境请改用 Argon2id 或 bcrypt，并为密码加盐；同时启用 HTTPS、登录限流和令牌撤销机制。

## 配置说明

复制 `server/.env.example` 为 `server/.env` 后按需修改：

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `SECRET_KEY` | 本地演示值 | JWT HS256 签名密钥，部署必须替换 |
| `JWT_EXPIRE_HOURS` | `24` | 登录令牌有效小时数 |
| `DATABASE_URL` | `mysql+pymysql://qa_app:...@127.0.0.1:3306/db_enterprise_qa` | MySQL 连接串 |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama 服务地址 |
| `LLM_MODEL` | `qwen3:8b` | 对话模型 |
| `EMBEDDING_MODEL` | `qwen3-embedding:4b` | 嵌入模型 |
| `CHROMA_DIR` | `server/storage/chroma` | Chroma 持久化目录 |
| `MARKDOWN_FOLDER` | `server/storage/markdown` | 上传文档统一转换后的 Markdown 缓存目录 |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `700` / `100` | 文本切分窗口与重叠字符数 |
| `RETRIEVE_TOP_K` | `4` | 每次召回片段数 |
| `MIN_RELEVANCE` | `0.2` | 最低相关度，低于阈值的片段不进入 Prompt |
| `LLM_TEMPERATURE` | `0.2` | 生成随机度，较低值让回答更稳定 |
| `LLM_THINKING` | `false` | 是否保留 Qwen3 思考过程；关闭可降低延迟并避免思维链出现在答案中 |
| `MAX_UPLOAD_MB` | `10` | 单个上传文件大小上限 |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | 开发环境允许的前端来源 |

## 数据库设计

```mermaid
erDiagram
    users ||--o{ documents : uploads
    users ||--o{ conversations : owns
    users ||--o{ knowledge_bases : creates
    knowledge_bases ||--o{ documents : contains
    knowledge_bases ||--o{ conversations : scopes
    conversations ||--|{ messages : contains
    users { int id PK string username string password_hash string role }
    knowledge_bases { int id PK string name string description string collection_name int created_by FK }
    documents { int id PK int knowledge_base_id FK string title string category string status int chunk_count int uploaded_by FK }
    conversations { int id PK int user_id FK int knowledge_base_id FK string title datetime updated_at }
    messages { int id PK int conversation_id FK string role text content json sources int latency_ms }
```

- `users.password_hash`：`CHAR(32)`，保存 MD5 摘要，不保存明文。
- `knowledge_bases`：记录知识库名称、说明、创建者及唯一 `collection_name`；默认知识库为 `id=1 / kb_1`，新建知识库自动使用 `kb_{id}`。
- `documents`：记录所属 `knowledge_base_id`、磁盘随机文件名、分类、处理状态与片段数；Chroma 元数据同时保存 `knowledge_base_id` 与 `document_id`。
- `conversations` / `messages`：会话记录 `knowledge_base_id`，每个用户只能读取自己的会话；删除会话时 ORM 与 MySQL 外键都会级联清理消息。
- `messages.sources`：JSON 列，保存回答引用的标题、分类、片段序号、相关度与摘录。

## 主要 API

所有业务响应统一为 `{ "code": 0, "message": "操作成功", "data": ... }`；失败时 `code` 与 HTTP 状态码对应。

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| `POST` | `/api/auth/login` | 公开 | 用户名、密码登录，返回 JWT 与用户公开信息 |
| `GET` | `/api/auth/me` | 登录 | 校验令牌并获取当前用户 |
| `POST` | `/api/auth/logout` | 登录 | 客户端退出提示（JWT 无状态，由前端清除令牌） |
| `GET` | `/api/admin/dashboard` | 管理员 | 首页指标、7 日趋势、分类分布、处理状态、最新文档、模型配置 |
| `GET` | `/api/knowledge-bases` | 登录 | 返回全部知识库及 collection、文档数、片段数统计 |
| `POST` | `/api/knowledge-bases` | 管理员 | 创建知识库并初始化独立 Chroma collection `kb_{id}` |
| `GET` | `/api/documents` | 登录 | 通过 `knowledge_base_id` 选择知识库并分页筛选；普通用户强制只返回 `ready` |
| `GET` | `/api/documents/:id/content` | 登录 | 只读预览正文；普通用户仅可查看已就绪文档，管理员可查看全部状态 |
| `POST` | `/api/documents` | 管理员 | multipart 上传 `file/title/category/knowledge_base_id`，转 Markdown 后写入该库独立 collection |
| `DELETE` | `/api/documents/:id` | 管理员 | 仅从文档所属知识库的 collection 删除向量，并清理 MySQL 元数据、原始文件 |
| `GET` | `/api/chat/conversations` | 登录 | 当前用户的历史会话列表 |
| `GET` | `/api/chat/conversations/:id/messages` | 会话所有者 | 读取完整消息时间线 |
| `DELETE` | `/api/chat/conversations/:id` | 会话所有者 | 删除一条历史会话 |
| `POST` | `/api/chat/ask` | 登录 | 提问；请求体 `{ "question": "...", "knowledge_base_id": 2, "conversation_id": 可选 }`，只检索所选库 |
| `POST` | `/api/chat/ask/stream` | 登录 | SSE 流式问答；依次推送 `sources`、多个 `token`、持久化后的 `done`，异常时推送 `error` |

## 自动化验证

后端测试使用内存 SQLite、临时上传目录与假 RAG 替身验证接口；另有一组测试使用**真实 Chroma 持久化集合与真实 LangChain LCEL**，只把 Ollama 网络模型替换为确定性的本地嵌入器与假聊天模型，因此无需外部服务也能覆盖向量写入、余弦检索、LCEL 调用与删除。

```powershell
$env:PYTHONIOENCODING='utf-8'
.venv\Scripts\python.exe -m pytest server\tests -q
```

本次交付实际结果：

- 后端：`37 passed`，在原有覆盖基础上增加 SSE 事件顺序、逐 token 输出、完成时原子落库、追问历史、输出部分 token 后中断不保存半截回答和流式接口权限校验。
- 前端：`npm run build` 成功，Vue 模板、路由懒加载、ECharts 按需组件与 CSS 均由 Vite 正常编译。
- 页面：使用临时演示数据检查了登录页、管理员工作台、知识库管理、上传弹窗、问答回答与引用展开、普通用户只读知识库和历史会话。
- 数据库：已在本机 `3306` 端口的 MySQL 8.0.36 实际完成多知识库升级，包含五张业务表、`qa_app` 账号、3 个测试用户；旧库数据已归属 `kb_1`，新库「法律法规知识库」使用 `kb_2`。
- 多知识库真机验证：Chroma 实际存在 `kb_1`（4 篇企业制度、5 个片段）与 `kb_2`（《行政处罚法》、19 个片段）；在 `kb_2` 提问行政处罚种类时返回 HTTP `200`，回答正确列出处罚种类，4 个引用来源全部来自 `knowledge_base_id=2`，耗时约 19.8 秒。

本机 Ollama 使用 `qwen3-embedding:4b` 完成企业制度与法律法规两个独立库的真实向量入库，并通过 `qwen3:8b` 完成真实 RAG 问答：上海出差住宿上限回答 600 元并引用《费用报销规范》；行政处罚种类回答引用 `kb_2` 中的《中华人民共和国行政处罚法》。Docker 守护进程在当前环境未运行，`docker-compose.yml` 已通过 `docker compose config` 语法校验，数据库与项目直接运行在本机 MySQL 和 Flask 上。

## 常见问题

**上传或提问返回 503**

确认 `ollama list` 中存在 `qwen3:8b` 与 `qwen3-embedding:4b`，且 `OLLAMA_BASE_URL` 可访问。上传依赖嵌入模型，问答先调用嵌入模型检索、再调用对话模型生成。首次加载模型可能等待数十秒。

**MySQL 启动后表不存在或账号不存在**

`database/init.sql` 只在容器数据卷第一次初始化时执行。查看 `docker compose logs mysql`；如使用已有 MySQL，请手工导入该脚本，并确保业务账号有 `db_enterprise_qa` 的访问权限。

**PDF 上传提示没有提取到文字**

当前使用 pypdf 提取文本层，纯扫描图片型 PDF 或加密 PDF 不支持 OCR。请先转换为可复制文字的 PDF，或上传 TXT / Markdown。

**回答提示没有找到足够相关的信息**

先确认页面顶部选中的知识库是否正确。不同知识库使用独立 collection，不会跨库检索；空知识库需要先上传文档。其次检查问题与当前库文档的相关度是否低于 `MIN_RELEVANCE`，或表述差异是否过大。可先运行 `seed_demo.py`，提问时使用更具体的业务名词；管理员也可以调整切分大小与阈值。

**刷新 `/admin/dashboard` 显示 404**

请通过 Flask（构建前端后）或 Vite 开发服务器访问，不要用任意静态文件服务器直接打开 `dist/index.html`。本项目 Flask 已为 Vue Router 配置 SPA 回退。

## 进一步学习与改进方向

- 为大文件增加后台任务队列与处理进度推送，避免上传请求等待嵌入完成。
- 增加文档版本、重新索引、预览与按部门/角色控制知识可见范围。
- 使用查询改写改善带代词的多轮追问，并增加重排序模型与检索评测集。
- 生产部署改用 gunicorn/waitress、HTTPS、集中式会话、独立 Chroma 服务、审计日志与 Argon2 密码摘要。

