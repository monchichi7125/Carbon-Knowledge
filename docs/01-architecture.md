# Carbon Knowledge Hub — 技术架构与数据库 ER 设计

> 阶段 1 交付物 | 版本 v1.0 | 2026-11-27

---

## 1. 需求要点与技术取舍

| 需求 | 本方案决策 | 理由 |
|---|---|---|
| 独立运行、不依赖第三方知识平台 | 自建 FastAPI + React SPA，数据全部落在本地磁盘 | 无外部 SaaS 依赖 |
| 前端 React / Next.js | **React 18 + Vite 5**（不用 Next.js） | 个人本地工具无需 SSR；Vite 产物为静态文件，可由后端单端口托管，实现一键启动 |
| UI Tailwind CSS | Tailwind CSS 3 | 主题切换、响应式、紧凑后台风格实现成本低 |
| 后端 FastAPI | FastAPI + Pydantic v2 | 自动生成 API 文档、数据校验强、异步支持 |
| PostgreSQL / SQLite | **SQLite（本地）→ PostgreSQL（云端）** | 本地零配置；SQLAlchemy 抽象层保证仅改连接串即可迁移 |
| 文件存储 | 本地磁盘 `data/uploads/`，数据库只存相对路径和元数据 | 结构化数据与文件分离，符合需求 |
| 文件全文检索 | SQLite FTS5（trigram tokenizer） | 内建、零依赖、支持中文子串匹配；PostgreSQL 阶段改用 `pg_trgm`/tsvector |
| 富文本笔记 | Markdown 编辑 + 预览（marked + DOMPurify + KaTeX） | 支持标题/列表/表格/图片/代码/公式，数据为纯文本易迁移 |
| 知识图谱 | 后端返回关系数据，前端 SVG 力导向布局自绘 | 关系来自数据库关联表，非文字模拟；无重型图库依赖 |
| AI 检索接口 | 预留 `/api/ai/search` 接口桩（返回 501） | 第一阶段不调用付费 API，后续可接入向量库 |

## 2. 系统架构

```
┌───────────────────────────────────────────────────────────┐
│  浏览器  React 18 SPA (Vite 构建产物 dist/)                 │
│  左侧固定导航 │ 顶部全局搜索 │ 主内容区 │ 浅色/深色主题      │
└──────────────────────────┬────────────────────────────────┘
                           │ HTTP/JSON (同源，单端口 8765)
┌──────────────────────────▼────────────────────────────────┐
│  FastAPI 应用                                             │
│  ├─ /api/domains    领域管理（多级分类）                    │
│  ├─ /api/files      文件 CRUD / 上传下载 / PDF 预览         │
│  ├─ /api/notes      笔记 CRUD / Markdown / 互链            │
│  ├─ /api/learning   路线 / 阶段 / 任务 / 进度               │
│  ├─ /api/cases      案例研究                              │
│  ├─ /api/terms      术语 / 指标 / 公式 / 单位              │
│  ├─ /api/search     跨库检索（FTS5）                       │
│  ├─ /api/graph      知识关联图谱数据                       │
│  ├─ /api/system     备份 / 恢复 / 导出 / 设置              │
│  └─ /api/ai         预留 AI 检索接口桩                     │
│  ├─ 静态文件托管：dist/ (前端) + data/uploads/ (文件)       │
└───────┬──────────────────────────┬────────────────────────┘
        │ SQLAlchemy 2.0 ORM        │ 文件解析服务
┌───────▼────────────┐   ┌─────────▼──────────────────────┐
│ SQLite data/kb.db  │   │ pypdf / python-docx /           │
│ ├─ 业务表 (规范化的) │   │ python-pptx / openpyxl          │
│ └─ FTS5 虚表(索引)  │   │ → 提取正文写入 FTS5             │
└───────┬────────────┘   └────────────────────────────────┘
        │
┌───────▼──────────────────────────────────────────────────┐
│ 本地磁盘                                                 │
│  data/uploads/<year>/<uuid>.<ext>   原始文件（真实落盘）   │
│  data/backups/backup_YYYYMMDD.zip   数据库+文件备份包      │
└──────────────────────────────────────────────────────────┘
```

**迁移到云端**：改 `DATABASE_URL` 为 PostgreSQL DSN，`STORAGE_BACKEND` 改为对象存储适配器（接口预留），其余业务代码不变。

## 3. 数据库 ER 关系图

```mermaid
erDiagram
    DOMAINS ||--o{ DOMAINS : "parent_id 自关联多级分类"
    DOMAINS ||--o{ FILE_DOMAINS : ""
    DOMAINS ||--o{ NOTE_DOMAINS : ""
    DOMAINS ||--o{ CASE_DOMAINS : ""
    DOMAINS ||--o{ TASK_DOMAINS : ""
    DOMAINS ||--o{ TERMS : ""

    FILES ||--o{ FILE_DOMAINS : ""
    FILES ||--o{ NOTE_FILES : ""
    FILES ||--o{ CASE_FILES : ""
    FILES ||--o{ ATTACHMENTS : ""
    FILES ||--o| FILE_EXTRACTS : "全文提取结果"

    NOTES ||--o{ NOTE_DOMAINS : ""
    NOTES ||--o{ NOTE_FILES : ""
    NOTES ||--o{ NOTE_TERMS : ""
    NOTES ||--o{ NOTE_CASES : ""
    NOTES ||--o{ NOTE_LINKS : "source_note_id"
    NOTES ||--o{ NOTE_LINKS : "target_note_id"
    NOTES ||--o{ TASK_NOTES : ""
    NOTES ||--o{ REVIEW_LOGS : ""

    CASES ||--o{ CASE_DOMAINS : ""
    CASES ||--o{ CASE_FILES : ""
    CASES ||--o{ NOTE_CASES : ""
    CASES ||--o{ CASE_TERMS : ""
    CASES ||--o{ ATTACHMENTS : ""

    LEARNING_PATHS ||--|{ LEARNING_STAGES : ""
    LEARNING_STAGES ||--|{ LEARNING_TASKS : ""
    LEARNING_TASKS ||--o{ TASK_DOMAINS : ""
    LEARNING_TASKS ||--o{ TASK_NOTES : ""

    TERMS ||--o{ NOTE_TERMS : ""
    TERMS ||--o{ CASE_TERMS : ""
    TERMS |o--o{ TERMS : "related_term_id 自关联相关术语"

    FILES {
        int id PK
        string title
        string file_no
        string storage_path "相对路径，真实文件落盘"
        string file_type
        string mime_type
        int size_bytes
        string issuer
        date publish_date
        string version
        string source_url
        string region
        string validity
        string importance
        string read_status
        datetime uploaded_at
        datetime updated_at
    }
    NOTES {
        int id PK
        string title
        text content_md
        string note_type
        text keywords
        string understanding
        date review_date
        datetime created_at
        datetime updated_at
    }
    DOMAINS {
        int id PK
        int parent_id FK
        string name
        string icon
        string description
        int sort_order
    }
    CASES {
        int id PK
        string title
        text objective
        string industry
        text standards_used
        text data_sources
        text calculation
        text results
    }
    TERMS {
        int id PK
        string term_zh
        string term_en
        string abbreviation
        string category
        text definition
        text formula
        string unit
    }
    LEARNING_PATHS {
        int id PK
        string title
        string description
        string status
    }
    LEARNING_STAGES {
        int id PK
        int path_id FK
        string title
        int sort_order
    }
    LEARNING_TASKS {
        int id PK
        int stage_id FK
        string title
        date planned_start
        date planned_end
        date actual_end
        float est_hours
        float actual_hours
        int progress
        string mastery
    }
    FILE_EXTRACTS {
        int id PK
        int file_id FK
        text extracted_text
        string extractor
        datetime extracted_at
    }
    SETTINGS {
        string key PK
        text value
    }
```

### 关联表清单（全部为真实外键，非文字模拟）

| 关联表 | 含义 | 唯一约束 |
|---|---|---|
| `file_domains` | 文件 ↔ 多领域（多对多） | (file_id, domain_id) |
| `note_domains` | 笔记 ↔ 多领域 | (note_id, domain_id) |
| `case_domains` | 案例 ↔ 多领域 | (case_id, domain_id) |
| `task_domains` | 学习任务 ↔ 多领域 | (task_id, domain_id) |
| `note_files` | 笔记 ↔ 引用文件 | (note_id, file_id) |
| `note_terms` | 笔记 ↔ 术语 | (note_id, term_id) |
| `note_cases` | 笔记 ↔ 案例 | (note_id, case_id) |
| `note_links` | 笔记 ↔ 笔记（有向互链） | (source_id, target_id) |
| `case_files` | 案例 ↔ 文件 | (case_id, file_id) |
| `case_terms` | 案例 ↔ 术语 | (case_id, term_id) |
| `task_notes` | 任务 ↔ 笔记 | (task_id, note_id) |
| `attachments` | 成果附件（ polymorphic: file/case ） | (owner_type, owner_id, file_id) |

## 4. 全文检索设计

`search_index` 为 FTS5 虚表，字段：`title, body, extra, ref_type, ref_id`。写入时由各实体服务同步维护：

- 文件：标题 + 文件名 + 提取正文（PDF/Word/PPT/Excel）
- 笔记：标题 + Markdown 正文（去 Markdown 标记）
- 术语：中文名 + 英文名 + 缩写 + 定义 + 公式
- 案例：标题 + 目标 + 计算过程 + 结果

检索时按 `ref_type/ref_id` 回表取最新数据，保证跳转准确。

## 5. 目录结构

```
carbon-knowledge-hub/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI 入口 + 静态托管
│   │   ├── config.py          # 配置（环境变量）
│   │   ├── database.py        # 引擎 / Session / FTS 初始化
│   │   ├── models.py          # 全部 ORM 模型
│   │   ├── schemas.py         # Pydantic 校验模型
│   │   ├── routers/           # 8 个模块路由
│   │   └── services/          # 文件解析、备份、搜索、关联
│   ├── init_db.py             # 数据库初始化脚本
│   └── requirements.txt
├── frontend/
│   ├── src/                   # React 页面与组件
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── data/                      # 运行时数据（DB + 上传文件 + 备份）
├── docs/                      # 交付文档
├── tests/                     # API 集成测试
├── start.bat / start.sh       # 一键启动
└── README.md
```

## 6. 阶段 1 自检

| 检查项 | 结果 |
|---|---|
| 技术栈匹配用户需求（React/Tailwind/FastAPI/SQLite/本地文件） | ✅ |
| 分类不写死，全部由数据库管理 | ✅ 领域表支持 parent_id 多级 |
| 多对多关联由数据库关系实现 | ✅ 12 张关联表 |
| 文件与结构化数据分离 | ✅ storage_path 相对路径 + upload 目录 |
| 预留 AI 接口，不调用付费 API | ✅ |
| 本地→云端迁移路径明确 | ✅ 仅切换 DATABASE_URL / 存储适配器 |
