# 数据库表结构说明（阶段 2）

> 数据库：SQLite（`data/kb.db`，WAL 模式）+ FTS5 虚表 `search_index`
> 共 24 张业务表（含 12 张关联表）+ 5 张 FTS5 影子表

## 1. 核心业务表

### domains（专业领域，支持多级）
| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| id | INTEGER | PK, AUTO | 主键 |
| parent_id | INTEGER | FK → domains.id ON DELETE SET NULL | 父领域，NULL 为顶级 |
| name | TEXT | NOT NULL | 领域名称 |
| icon | TEXT | | 图标 emoji |
| description | TEXT | | 领域说明 |
| sort_order | INTEGER | | 排序 |
| created_at | DATETIME | | 创建时间 |

### files（文件元数据）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER PK | 主键 |
| title / original_name | TEXT | 文件名称 / 原始文件名 |
| storage_path | TEXT UNIQUE | 相对 `data/` 的真实磁盘路径 |
| file_type / mime_type / size_bytes | TEXT/TEXT/INT | 类型、MIME、大小 |
| file_no | TEXT | 文件编号 / 标准编号（索引） |
| issuer / publish_date / version | TEXT/DATE/TEXT | 发布机构、日期、版本 |
| source_url / region | TEXT | 来源链接、适用地区 |
| validity / importance / read_status | TEXT | 有效性、重要程度、阅读状态 |
| uploaded_at / updated_at | DATETIME | 上传与修改时间（自动维护） |

> 同一标准不同版本：`file_no` 相同、`version` 不同即为多版本记录。

### file_extracts（文件正文提取结果）
`id PK`、`file_id FK→files UNIQUE`、`extracted_text TEXT`、`extractor TEXT`、`page_count INT`、`extracted_at DATETIME`

### notes（笔记）
`id PK`、`title`、`content_md TEXT`、`note_type`、`keywords`、`understanding`、`review_date`、`created_at`、`updated_at`

### terms（术语与指标）
`id PK`、`term_zh`、`term_en`、`abbreviation`、`category`、`definition`、`formula`、`unit`、`domain_id FK→domains`、`created_at`

### cases（案例研究）
`id PK`、`title`、`objective`、`industry`、`standards_used`、`data_sources`、`calculation`、`results`、`created_at`、`updated_at`

### learning_paths / learning_stages / learning_tasks（学习三级结构）
- `learning_paths`: id, title, description, status, created_at
- `learning_stages`: id, `path_id FK`, title, sort_order
- `learning_tasks`: id, `stage_id FK`, title, planned_start, planned_end, actual_end, est_hours, actual_hours, progress(0-100), mastery, outcome, created_at

### attachments（成果附件）
`id PK`、`case_id FK→cases`、`file_id FK→files`、`label`、`created_at`

### review_logs（复习记录）
`id PK`、`note_id FK→notes`、`reviewed_at`、`result`、`next_review_date`

### settings（系统设置）
`key PK`、`value TEXT`、`updated_at`

## 2. 关联表（全部为数据库真实外键，非文字模拟）

| 表名 | 外键组合 | 唯一约束 | 含义 |
|---|---|---|---|
| file_domains | file_id, domain_id | 双主键 | 文件 ↔ 多领域 |
| note_domains | note_id, domain_id | 双主键 | 笔记 ↔ 多领域 |
| case_domains | case_id, domain_id | 双主键 | 案例 ↔ 多领域 |
| task_domains | task_id, domain_id | 双主键 | 任务 ↔ 多领域 |
| note_files | note_id, file_id | 双主键 | 笔记 ↔ 引用文件 |
| note_terms | note_id, term_id | 双主键 | 笔记 ↔ 术语 |
| note_cases | note_id, case_id | 双主键 | 笔记 ↔ 案例 |
| note_links | source_id, target_id | 双主键 | 笔记 ↔ 笔记（有向） |
| case_files | case_id, file_id | 双主键 | 案例 ↔ 文件 |
| case_terms | case_id, term_id | 双主键 | 案例 ↔ 术语 |
| task_notes | task_id, note_id | 双主键 | 任务 ↔ 笔记 |
| term_relations | term_id, related_id | 双主键 | 术语 ↔ 术语（相关） |

所有关联表均设置 `ON DELETE CASCADE`，删除实体时自动清理关联。

## 3. 全文索引表

`search_index` 为 FTS5 虚表（优先 trigram tokenizer，中文子串匹配）：

| 字段 | 索引 | 来源 |
|---|---|---|
| title | 是 | 文件标题、笔记标题、术语中英名、案例标题 |
| body | 是 | 文件正文提取结果、笔记 Markdown 正文、术语定义、案例内容 |
| extra | 是 | 编号、关键词、缩写、行业等 |
| ref_type | UNINDEXED | file / note / term / case |
| ref_id | UNINDEXED | 对应实体主键 |

索引由服务层 `app/services/search.py` 在实体增改删时同步维护，支持 `POST /api/system/reindex` 全量重建。

## 4. 初始化脚本

`backend/init_db.py`：

1. `Base.metadata.create_all()` 建全部表
2. `init_fts()` 创建 FTS5 虚表
3. 幂等插入 10 个一级领域 + 27 个二级分类、11 条核心术语、4 项默认设置
4. `reindex_all()` 重建全文索引

可重复运行，不会重复插入数据。

## 5. 自检结果

| 检查项 | 结果 |
|---|---|
| 主键/外键/关联表齐全 | ✅ 24 张业务表 + 12 张关联表 |
| 分类由数据库管理，非硬编码 | ✅ domains 表 + parent_id 自关联 |
| 一个文件/笔记/案例可关联多领域 | ✅ 4 张领域关联多对多表 |
| 文件与结构化数据分离 | ✅ storage_path 相对路径 + uploads 目录 |
| 同标准多版本 | ✅ file_no + version 双字段 |
| 索引可重建 | ✅ reindex_all |
