# 旧版双碳学习平台 → Carbon Hub 内容迁移分析报告

> 版本：v1.1 ｜ 生成时间：2026-11-27 ｜ 状态：**已确认并于 2026-11-28 执行完成（26/26 校验通过）**。
> 执行结果见 `07-migration-report.md`。执行的落点决策：题库采用方案 B（存入笔记，零改表）；不新增轻量表；localStorage 无导出文件故未迁移；二级分类按需补建 15 个。
> 分析对象：旧版交接包 `carbon-platform-ai-handoff/ALL_CODE.md`（15672 行 / 821 KB / 20 个代码块）+ `source/` + `assets/`
> 分析目标：把旧版知识内容迁入新版 Carbon Hub，保留现有架构，不重新开发平台。

---

## 〇、结论摘要（先看这里）

1. **旧版内容可迁移性很高**： ALL_CODE.md 是结构化源码，几乎全部知识内容以 JS 数据对象内联，可程序化精确提取。已解析出 **14 个学习模块、62 个知识点、28 条术语、9 个案例、111 道题、85 条政策、5 类数据文件、50 个导图节点 + 85 条关系**。
2. **新版无需改表即可承接 90% 内容**：现有 24 张业务表 + 12 张关联表的字段足以容纳上述内容。仅有 **3 处字段缺口**（原始内容 ID、来源文件、原有顺序）需要轻量扩展，建议用一张通用"来源追溯表"解决，不重构数据库。
3. **两个关键缺口必须单独处理**：
   - **用户笔记在浏览器 localStorage（key=`carbon_platform_v2`）**，不在 ALL_CODE.md 里，**默认无数据可迁**，需从旧浏览器手动导出。
   - **题库与情景题无处安放**：新版 `learning_tasks` 表没有"题目/选项/答案/解析"字段，知识图谱也没有独立节点表。需要按本报告建议方案映射（笔记类型 / 任务 outcome / 新增轻量表），确认后再定。
4. **新版当前没有任何批量导入接口**：所有模块只有单条 CRUD API。批量迁移建议写一个**一次性离线导入脚本**（直连数据库 + 调现有 service 层），不改动平台运行时代码，幂等去重，失败留痕。
5. **本次仅输出分析与方案，未执行任何导入**。请确认第五节的分批计划后再进入实际迁移。

---

## 一、新版平台现有结构分析（任务1）

### 1.1 技术栈与模块导航

- 后端：FastAPI 0.165 + SQLAlchemy 2.1 + SQLite（FTS5 全文索引）；前端：React 18 + Vite + Tailwind。
- 导航 9 项：首页 / 专业领域 / 文件中心 / 笔记中心 / 学习中心 / 案例研究 / 术语词典 / 知识图谱 / 系统设置（另有全局搜索页）。
- 数据库文件：`data/kb.db`；真实文件存 `data/uploads/YYYYMM/`；文件与元数据分离。

### 1.2 数据表清单（24 张业务表 + 12 张关联表 + 1 张 FTS 虚表）

| 业务实体 | 表名 | 关键字段（节选） | 关联表 / 外键 |
|---|---|---|---|
| 专业领域 | `domains` | id, parent_id(自关联多级), name, icon, description, sort_order | 通过 4 张表关联 files/notes/cases/tasks |
| 文件 | `files` | title, original_name, storage_path, file_type, file_no, issuer, publish_date, version, source_url, region, validity, importance, read_status, uploaded_at, updated_at | `file_domains`, `note_files`, `case_files`; 正文存 `file_extracts` |
| 文件正文 | `file_extracts` | file_id(唯一), extracted_text, extractor, page_count | 1:1 归属 files |
| 笔记 | `notes` | title, content_md, note_type, keywords, understanding, review_date, created_at, updated_at | `note_domains`/`note_files`/`note_terms`/`note_cases`/`note_links`; `review_logs` |
| 案例 | `cases` | title, objective, industry, standards_used, data_sources, calculation, results | `case_domains`/`case_files`/`case_terms`, `attachments` |
| 术语 | `terms` | term_zh, term_en, abbreviation, category, definition, formula, unit, domain_id | `note_terms`/`case_terms`/`term_relations` |
| 学习路线 | `learning_paths` | title, description, status | 1:N `learning_stages` |
| 学习阶段 | `learning_stages` | path_id, title, sort_order | 1:N `learning_tasks` |
| 学习任务 | `learning_tasks` | stage_id, title, planned_start/end, actual_end, est_hours, actual_hours, progress, mastery, outcome | `task_domains`/`task_notes` |
| 附件/复习/设置 | `attachments`/`review_logs`/`settings` | — | 键值表便于扩展 |
| 全文索引 | `search_index`(FTS5) | title, body, extra, ref_type, ref_id | 与业务表通过 ref_type+ref_id 逻辑关联 |

注：`ref_type/ref_id` 是逻辑关联（非物理外键），索引由 service 层在增删改时同步维护。

### 1.3 每个模块支持的数据类型与导入方式

| 模块 | 支持的数据类型 | 当前导入方式 | 批量导入能力 |
|---|---|---|---|
| 专业领域 | 多级分类(自关联)、图标、说明 | `POST /api/domains` 单条 | ❌ 无 |
| 文件中心 | PDF/PPT/PPTX/Word/Excel/图片等，含 14 项元数据 + 正文提取 | `POST /api/files/upload`（multipart 真实落盘） | ❌ 无（仅单文件上传） |
| 笔记中心 | Markdown 正文、类型、关键词、理解程度、复习日期、双向链接 + 5 类关联 | `POST /api/notes` 单条 | ❌ 无 |
| 学习中心 | 路线→阶段→任务三级；任务含计划/实际时间、学时、进度、掌握度、成果 | `POST /api/paths`/`stages`/`tasks` 单条 | ❌ 无 |
| 案例研究 | 目标、行业、标准、数据来源、计算过程、结果 + 关联 | `POST /api/cases` 单条 | ❌ 无 |
| 术语词典 | 中英文、缩写、定义、公式、单位、分类、关联术语 | `POST /api/terms` 单条 | ❌ 无 |
| 知识图谱 | `/api/graph` 由上述实体关联表**实时计算**生成（非独立存储） | 无独立写入接口 | ❌ 依赖关联数据 |
| 全局搜索 | FTS5，覆盖文件正文/笔记/术语/案例/标准编号 | 写操作自动同步索引 | ✅ `POST /api/system/reindex` 可全量重建 |
| 系统设置 | 键值表 | `PUT /api/settings/{key}` | — |

**重要**：知识图谱没有自己的节点/边表，它把 files/notes/cases/terms/domains/tasks 及其关联表渲染成图。这意味着旧版思维导图的"板块→细分→关系"**没有直接对应的存储位置**，需要转换（见 4.3）。

---

## 二、旧版内容资产清单（任务2）

### 2.1 源文件盘点（ALL_CODE.md 20 个代码块）

| # | 文件 | 性质 | 可迁移内容 | 处理方式 |
|---|---|---|---|---|
| 1 | `index.html.html`（4452 行） | 主平台 | DATA 数据对象（全部知识点/术语/案例/题目/政策/题目解析）+ 内置排放因子 + 政策库 | **核心提取源**，程序化解析 |
| 2 | `carbon-mindmap.html`（785 行） | 思维导图 | 10 板块 + 40 细分节点 + 85 条关系（RELS 23 / RELS_SUB 39 / RELS_CROSS 23） | 转图谱，见 4.3 |
| 3 | `ccer-market-analysis.html`（289 行） | 行情分析页 | 数据展示逻辑 + 解读文字 | 解读可提为笔记，逻辑不迁 |
| 4-13 | `_build_ccer_data.js` 等 10 个 JS/SH 脚本 | 数据抓取/部署/测试脚本 | 数据口径与来源说明 | **不迁为知识内容**，仅作数据溯源文档 |
| 14 | `ccer-market-data.json`（2303 行） | CCER 行情 | meta(8) + records(380 个交易日) | 专业数据，见 2.4 |
| 15 | `ccer-daily-data.json`（4489 行） | CCER 日报 | 380 条 daily（date/volume/turnover/avgPrice/byIndustry） | 专业数据 |
| 16 | `ccer-annual.json`（59 行） | CCER 年度汇总 | 3 个年度汇总（由 daily 派生） | 专业数据 |
| 17/18 | `carbon-price-data.json` ×2（内容相同） | 全国 CEA+CCER+试点碳价 | sources13 / annual11 / monthly14 / pilot8 / pilotMonthly8 / snapshot4 / gaps7 + 完整口径说明 | 专业数据（去重留一份） |
| 19 | `emission-factors.json`（178 行） | 排放因子 | 22 条（cat/name/unit/factor/source/year） | 专业数据 |
| 20 | `ccer-daily-table.csv`（380 行） | 行情 CSV | 与 14/15 同源 | 专业数据（同源去重） |
| — | `assets/` | 二进制资产 | 2 张思维导图 PNG + 1 个碳价 XLSX | 作为文件入文件中心 |

### 2.2 知识内容清单（从 DATA 对象精确提取）

**14 个模块 / 62 个知识点 / 28 条模块术语 / 9 个案例：**

| 旧模块 ID | 模块名 | 知识点 | 术语 | 案例 | 题 | 特有内容 |
|---|---|---|---|---|---|---|
| m00 | 基础认知 | 4 | 8 | 1 | 8 | 智能问答工具 |
| m01 | 双碳政策 | 8 | 0 | 0 | 12 | — |
| m02 | 碳排放核算与标准 | 6 | 0 | 1 | 9 | standards(7类/10行对比/3层导图)、3 个计算器工具 |
| m03 | CCER 方法学 | 9 | 0 | 2 | 8 | methods(18 项正式+2 项征求意见方法学) |
| m04 | 碳交易市场 | 2 | 0 | 0 | 6 | priceData、减排决策工具 |
| m05 | ESG 报告标准与指南 | 5 | 0 | 0 | 14 | flow(6步)、esgList(11项)、esgCmp(5维对比)、esgCase(腾讯2024 ESG) |
| m07 | 国际碳机制与CBAM | 4 | 0 | 1 | 6 | flow(合规流程) |
| m08 | 零碳园区 | 3 | 0 | 1 | 6 | flow(6步闭环) |
| m31 | 能源绿色低碳转型 | 4 | 4 | 0 | 4 | — |
| m41 | 工业与产业绿色升级 | 4 | 4 | 0 | 4 | — |
| m51 | 低碳技术与科技创新 | 3 | 4 | 0 | 3 | — |
| m61 | 生态碳汇与NbS | 3 | 4 | 0 | 3 | — |
| m71 | 绿色金融与投资 | 3 | 4 | 0 | 4 | — |
| m09 | 碳普惠 | 4 | 0 | 3 | 4 | 智能问答工具 |
| **合计** | | **62** | **28** | **9** | **91** | |

> 说明：`m00` 的 8 条术语与 m31/m41/m51/m61/m71 各 4 条术语合计 28 条；旧版 NEW 术语与新版预置 11 条术语有部分重叠（如 CCUS/MRV），迁移时需去重。

### 2.3 题库与互动内容清单

| 类型 | 数量 | 位置 | 字段完整性 |
|---|---|---|---|
| 随堂测验题 | 91 | `DATA.modules[].quiz`（id/type/q/options/answer/explain） | 完整，含正确答案(answer 索引)与解析(explain) |
| 综合考核题 | 20 | `DATA.assess.comprehensive`（阶段一10 + 阶段二10） | 完整 |
| 政策智能问答 QA | 10 | `DATA.policy.qa` | 完整（q/a） |
| 核算情景题 | 2 | `DATA.scenarios.accounting`（acc1 制造业/acc2 数据中心） | 完整（intro/inputs/reflect） |
| 决策情景题 | 3 | `DATA.scenarios.decision`（纺织企业/园区供热/更多） | 完整（scene/options/emission/result/reflect） |
| 碳市场可视化因子 | 5 类因子 + 6 条行业基准 | `DATA.visual` | 完整 |
| 内置排放因子 | 22 | `EMISSION_FACTORS` | 含 source/year |

### 2.4 专业数据清单

| 数据集 | 记录数 | 时间范围 | 单位 | 来源/口径 | 迁移注意 |
|---|---|---|---|---|---|
| CCER 日行情 (`ccer-market-data`) | 380 交易日 | 2024-01-22 ~ 2026-09 | 吨/元/元每吨 | ccer.com.cn 官方，meta 有字段格式说明 | 与 daily/csv 同源，择一权威源 |
| CCER 日报 (`ccer-daily-data`) | 380 条 | 同上 | 同上 | 同上 | 含 byIndustry 分项，可与上者互补 |
| CCER 年度汇总 | 3 年 | 2024-2026 | 同上 | **派生值**（meta.derived=true），由日数据累加 | 标注"派生/非官方" |
| 全国 CEA + 试点碳价 | sources13/annual11/monthly14/pilot8/pilotMonthly8/snapshot4/gaps7 | 2021-07 ~ 2026-09 | 元/吨 | 多来源，meta.caliber 有 5 类口径说明（加权均价/算术平均/推算值） | **口径必须随数据迁移**，"推算值"须标注 |
| 排放因子 JSON | 22 条 | 年份字段 | kgCO₂/kWh 等 | 有 source/year | — |
| 碳价 XLSX | 1 文件 | — | — | assets 内 | 作为原始文件入文件中心 |

### 2.5 政策库与思维导图

- **政策库 85 条**：国家顶层 15 + 生态环境部 8 + 地方 62（含 2026-09 新增 29 项地方碳市场专项政策，试点区域已标注）。字段：region/province/title/org/docNo/date/url/summary。
- **思维导图**：10 个板块（顶层政策/核算标准/CCER/碳交易/碳普惠/ESG披露/国际CBAM/零碳园区/能源技术/绿色金融）+ 每板块 4 个细分（共 40 个）+ 三类关系：板块间 23、细分间 39、跨层 23，共 85 条。关系带类型（policy/data/market/finance/tech/cap/sink）与文字说明。

### 2.6 浏览器 localStorage（用户特别要求核实的项）

- 键名 `carbon_platform_v2`，存储结构：`{currentModule, viewed, wrong, scores, notes, userPolicies}`。
- **结论：ALL_CODE.md 中只有读写逻辑，没有任何真实笔记数据。** 代码注释明确写"笔记保存在本机浏览器（localStorage），不会随数据导出"。
- 因此：`notes`（用户手写笔记）、`userPolicies`（用户补充政策）、`wrong`（错题）、`scores`（答题成绩）、`viewed`（学习进度）**全部无法从交接包迁移**，必须从旧版浏览器另行导出（见第六节）。

---

## 三、新旧内容迁移映射表（任务3）

### 3.1 总映射原则

- 一个旧知识点 → 一条**笔记**（note_type=知识点），按主题映射到 10 个领域之一 + 二级分类。
- 一个旧案例 → 一条**案例研究**（cases 表），字段按 objective/standards/data_sources/calculation/results 拆分填充。
- 一条旧术语 → 一条**术语**（terms 表），优先与预置 11 条去重。
- 一道题 → 一条**笔记**（note_type=测验题/考核题），题目正文入 content_md，答案与解析用结构化 Markdown 保留；或按 4.2 新增轻量题库表（待确认）。
- 政策库条目 → **文件中心**（有 url 的建元数据记录）+ 部分入笔记；标准编号填 file_no。
- 数据 JSON → 作为**原始文件**入文件中心 + 关键统计入带"专业数据"标记的笔记；不混入普通知识点。
- 思维导图节点/关系 → 转**领域层级 + 笔记双向链接 + 关联表**（见 4.3）。

### 3.2 旧模块 → 新版领域/二级分类映射（14 模块）

| 旧模块 | → 新版一级领域 | → 二级分类（现有 27 个中选取） | 内容去向 |
|---|---|---|---|
| m00 基础认知 | 双碳基础知识 | 术语与概念 / 碳达峰碳中和政策 / 温室气体核算基础 | 4 知识点→笔记；8 术语→术语；1 案例→案例；8 题→题库 |
| m01 双碳政策 | 双碳基础知识 | 碳达峰碳中和政策 | 8 知识点→笔记/文件；12 题→题库 |
| m02 核算与标准 | 双碳基础知识 + LCA + 企业碳管理 | 温室气体核算基础 / ISO 14040/14044 / 碳盘查 | 6 知识点→笔记；standards 表→笔记或文件；1 案例→案例；9 题→题库 |
| m03 CCER 方法学 | 碳市场与碳信用 + 林业碳汇 | CCER / CCER 造林碳汇 / 监测与MRV | 9 知识点→笔记；18+2 方法学→文件/术语；2 案例→案例；8 题→题库 |
| m04 碳交易市场 | 碳市场与碳信用 | 全国碳市场 CEA | 2 知识点→笔记；priceData→专业数据；6 题→题库 |
| m05 ESG 标准与指南 | ESG 与可持续发展 | 披露标准 / 评级与指数 | 5 知识点→笔记；11 项 ESG 清单→文件/笔记；腾讯案例→案例；flow/esgCmp→笔记；14 题→题库 |
| m07 国际碳机制CBAM | 国际政策与绿色贸易 | 欧盟 CBAM / 碳边境与关税 / 国际气候协议 | 4 知识点→笔记；1 案例→案例；flow→笔记；6 题→题库 |
| m08 零碳园区 | 行业技术与专题研究 | 能源与电力 / 交通与建筑 | 3 知识点→笔记；1 案例→案例；flow→笔记；6 题→题库 |
| m31 能源转型 | 行业技术与专题研究 | 能源与电力 | 4 知识点→笔记；4 术语→术语；4 题→题库 |
| m41 工业升级 | 行业技术与专题研究 | 工业过程 | 4 知识点→笔记；4 术语→术语；4 题→题库 |
| m51 低碳技术 | 行业技术与专题研究 | 能源与电力 / 工业过程 | 3 知识点→笔记；4 术语→术语；3 题→题库 |
| m61 生态碳汇 | 林业碳汇与自然碳汇 | CCER 造林碳汇 / 红树林湿地碳汇 / 监测与MRV | 3 知识点→笔记；4 术语→术语；3 题→题库 |
| m71 绿色金融 | ESG 与可持续发展 | 绿色金融 | 3 知识点→笔记；4 术语→术语；4 题→题库 |
| m09 碳普惠 | 碳市场与碳信用 | CCER | 4 知识点→笔记；3 案例→案例；4 题→题库 |

### 3.3 数据资产 → 模块映射

| 旧数据 | → 新版位置 | 领域/分类 | 具体字段落点 |
|---|---|---|---|
| CCER 行情/日报/年度（380 日） | 文件中心（原始 JSON/CSV 落盘）+「专业数据」笔记 | 碳市场与碳信用/CCER | files.title=数据名, file_no=数据集版本, publish_date=数据截止日, source_url=官方源；笔记标注口径 |
| 全国 CEA/试点碳价 | 同上 | 碳市场与碳信用/全国碳市场 CEA | 保留 meta.caliber 5 类口径说明；"推算值"标注待核实 |
| 排放因子 JSON ×2 + 内置 22 条 | 文件中心 +「专业数据」笔记 | 双碳基础知识/温室气体核算基础 | 每项因子可入 terms（分类=排放因子，unit/factor 入 formula/unit 字段） |
| 政策库 85 条 | 文件中心（建元数据记录，url 填 source_url）+ 笔记 | 按政策主题分领域 | files.file_no=docNo, issuer=org, publish_date=date, title=title |
| 思维导图 PNG ×2 | 文件中心（真实文件） | 自定义领域/或各领域 | 作为图谱的可视化附件 |
| 碳价 XLSX | 文件中心（真实文件） | 碳市场与碳信用/CCER | 原始数据留档 |

### 3.4 思维导图节点 → 新版结构映射

| 旧导图元素 | → 新版承接 | 说明 |
|---|---|---|
| 10 个板块 | 10 个一级领域（已存在，名称基本对应） | "顶层政策→双碳基础/政策""CCER→碳市场与碳信用"等，个别需合并 |
| 40 个细分节点 | 二级分类（现有 27 个）+ 缺口部分新建二级分类 | 如"新型储能""氢能产业链""转型金融"等现有分类未覆盖，需新增（改动 domains 表数据，不改结构） |
| 板块间 23 关系 | 领域间关联（通过跨领域笔记/案例的 domain_ids 多对多体现）+ 图谱边 | 用"关系笔记"记录：笔记 A 关联领域1和领域2，note_domains 产生图边 |
| 细分间 39 + 跨层 23 关系 | 笔记双向链接 `note_links` + 术语 `term_relations` | 每个细分节点一条笔记，关系用 linked_note_ids 写入；关系说明文字入笔记正文 |
| 关系类型 7 类 | 笔记 keywords 标签 | policy/data/market/finance/tech/cap/sink |

---

## 四、数据结构适配建议（不重构，仅轻量扩展）

### 4.1 三个字段缺口与建议

| 缺口 | 旧版有、新版无 | 建议方案（推荐 A） | 备选方案 |
|---|---|---|---|
| 原始内容 ID | 每个知识点/题有 id（如 m00q1、ca1） | 新建 `content_sources` 表：`ref_type, ref_id, legacy_id, source_file, source_order, source_updated_at`，统一追溯 | 塞进笔记 keywords（如 `legacy:m00q1`），不改表但检索不便 |
| 来源文件 | 每条内容来自哪个文件 | 同上表 source_file 字段 | 笔记末尾加"来源：xxx"文字 |
| 原有顺序 | 模块内顺序 / 题号 | 同上表 source_order 字段 | 用 created_at 排序近似 |

> 建议新增一张通用追溯表（约 7 个字段），一次建表长期受益，完全不触碰现有 24 张表。导入失败记录也可放这张表（`import_status='failed', error_msg=...`）。

### 4.2 题库的三种落点（需你决策）

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| **A（推荐）新增题库表** | 新建 `quiz_questions` 表：id/stem/type/options(JSON)/answer/explain/domain_ids/legacy_id | 答案、解析、选项结构化可检索、可复习；学习中心可扩展刷题视图 | 新增 1 张表 + 少量 API |
| B 存入笔记 | note_type=测验题，正文用 Markdown 写题目+选项+答案+解析（加折叠） | 零改表 | 答案不可结构化查询，错题本/刷题体验弱 |
| C 存入学习任务 | 一题一 task，outcome 字段放答案解析 | 无需新表 | task 语义不符（题目不是"任务"），污染学习统计 |

### 4.3 知识图谱的适配

- 新版没有独立图谱数据表，图谱 = 实体 + 关联表的实时渲染。
- 建议：导入时把旧导图每个"细分节点"建成一条**笔记**，10 个板块对齐一级领域（缺的二级分类补建），39+23 条细分关系写入 `note_links`，23 条板块关系通过跨领域内容的 `domain_ids` 多对多自然产生。
- 关系类型与说明写入笔记 keywords 与正文，图谱即可展示结构与文字说明。

### 4.4 去重策略（避免重复导入）

- 术语：按 `term_zh` 唯一去重（现有 11 条 + 旧版 28 条，预计重叠 5-8 条）。
- 领域/二级分类：按 `name + parent_id` 去重。
- 笔记/案例/题：按 `content_sources.legacy_id + source_file` 唯一；导入脚本先查后插，重复执行不产生新记录。
- 数据文件：按 `storage_path` 的 SHA256 去重（carbon-price-data.json 两份内容相同）。

---

## 五、内容迁移优先级及实施步骤（任务5）

> 原则：先易后难、先结构后内容、每批可独立验收、全部由一次性离线脚本执行（不嵌入运行时代码）。

### 批次 0：准备（不写库）
- 全量备份交接包（已有 SHA256 MANIFEST，校验通过）与新库 `carbon_hub.db`。
- 编写解析模块：把 ALL_CODE.md 的 DATA/政策库/JSON 解析为中间 JSON（本分析已验证可解析）。
- **验收**：中间 JSON 记录数与本报告清单一致（62/28/9/111/85/380 等）。

### 批次 1：结构与术语（低风险）
- 内容：补建缺失二级分类（预计 8-12 个）；导入旧版 28 条术语（去重后约 20-23 条）；导入 22 条排放因子为术语或专业数据笔记。
- 数量：约 30-35 条记录。方式：脚本 + `POST /api/domains` `/api/terms`。
- **验收**：领域树完整、术语中英文检索可命中、重复执行记录数不变。

### 批次 2：知识点笔记（核心知识）
- 内容：62 个知识点 → 62 条笔记，按 3.2 映射领域与二级分类，关联术语。
- 数量：62 条。方式：脚本 + `POST /api/notes`，note_type=知识点。
- **验收**：笔记中心可见、领域筛选正确、全文检索命中关键词、关联术语可点击。

### 批次 3：案例与政策（结构化内容）
- 内容：9 个案例 → cases 表；85 条政策 → 文件中心元数据（有 url）+ 笔记；m02 standards 表、m05 esgList 11 项 → 文件/笔记。
- 数量：约 100 条。方式：脚本 + `POST /api/cases` `/api/files`（无文件时用 metadata-only 记录）。
- **验收**：案例字段拆分正确、政策按地区/层级可筛、标准编号进 file_no 可被检索。

### 批次 4：题库（依赖 4.2 决策）
- 内容：91 随堂 + 20 考核 + 10 政策QA = 121 题（+5 情景题）。
- 数量：约 121-126 条。方式：若选方案 A，脚本写 `quiz_questions` 表；若选 B，写笔记。
- **验收**：题目、选项、正确答案、解析完整保留；按领域可分组；抽样 10 题与原文逐字一致。

### 批次 5：专业数据（独立、带口径）
- 内容：CCER 380 日行情 + 年度 3 条 + CEA/试点碳价 4 组 + 排放因子 JSON + XLSX。
- 数量：5-6 个数据文件 + 约 5 条"专业数据"笔记（含口径说明）。
- 方式：原始 JSON/CSV/XLSX 真实落盘进文件中心；派生统计入笔记并标注"派生/待核实"。
- **验收**：文件可下载、bytes 与源文件一致；笔记含数据日期/单位/来源/统计口径；"推算值"有标记。

### 批次 6：知识图谱关系
- 内容：50 个导图节点 + 85 条关系 → 领域层级补齐 + note_links 关联 + 关键词标签。
- 数量：约 50 条笔记 + 85 条关系。方式：脚本 + 批量写关联表。
- **验收**：图谱页节点/连线数量与旧版一致；点击节点能看到关系说明。

### 批次 7：收尾与校验
- 全量 `reindex` 重建 FTS；统计核对；失败清单输出；交付迁移报告（成功/失败/跳过明细）。
- **验收**：新版 Dashboard 各计数 = 预期（笔记约 112-117、案例 9、术语约 35、文件约 100+、任务待定）；重复跑批次 0-6 不产生重复。

### 总预估量

| 目标模块 | 预计新增记录 |
|---|---|
| 二级分类 | 8-12（补建） |
| 术语 | 20-23（去重后） |
| 笔记（知识点+题+数据+政策解读+图谱节点） | 约 200-230 |
| 案例 | 9-12 |
| 文件 | 约 100（政策 85 + 数据文件 6 + 资产 3 + 标准清单） |
| 题库（若建表） | 121-126 |
| 关系（note_links 等） | 85+ |

---

## 六、目前无法迁移 / 需补充的内容清单（任务4）

| # | 内容 | 状态 | 原因 | 需要的动作 |
|---|---|---|---|---|
| 1 | 用户手写笔记（localStorage.notes） | ❌ 无法从交接包迁移 | 数据在旧浏览器 localStorage，ALL_CODE.md 只有读写代码无真实数据 | 在旧浏览器控制台执行导出（见下方），或手动复制 |
| 2 | 用户补充政策（userPolicies） | ❌ 同上 | 同上 | 同上 |
| 3 | 学习进度（viewed/scores/wrong） | ❌ 同上 | 同上 | 同上；建议放弃迁移，新版重新开始记录 |
| 4 | 思维导图 PNG / 碳价 XLSX | ⚠️ 需从 assets/ 取原始文件 | 未内联在 ALL_CODE.md | 从 `carbon-platform-ai-handoff/assets/` 复制后按文件中心流程上传 |
| 5 | 题库答案/解析的落点 | ⚠️ 需你决策 | 新版无题库表（见 4.2） | 确认方案 A（建表）/ B（入笔记） |
| 6 | 知识图谱节点/关系 | ⚠️ 需转换 | 新版无独立图谱表（见 4.3） | 确认按"节点→笔记、关系→note_links"转换 |
| 7 | 排放因子的双份来源 | ⚠️ 需去重 | 内置 22 条与 JSON 22 条内容一致 | 择一权威源，另一作附件留档 |
| 8 | CCER 三份同源数据 | ⚠️ 需去重 | market-data / daily-data / csv 同源 | 以 market-data（有完整 meta）为主，其余留档 |
| 9 | 推算值/缺省值数据 | ⚠️ 标记待核实 | carbon-price 中部分为"推算"，annual 为派生 | 迁移时打"待核实"标签，不当官方口径展示 |
| 10 | 部署/抓取脚本（10 个 JS/SH） | ⛔ 不作为知识迁移 | 属工具代码，非知识内容 | 仅作为数据来源说明留档，不导入任何模块 |
| 11 | 图片型 PDF（如有） | ⚠️ 限制 | 新版无 OCR | 可上传预览，正文提取为空（已知限制） |

### 旧浏览器 localStorage 导出方法（供你操作）

在旧版平台页面打开浏览器开发者工具（F12）→ Console，执行：

```javascript
copy(JSON.stringify(JSON.parse(localStorage.getItem('carbon_platform_v2')), null, 2))
```

粘贴保存为 `legacy_localstorage.json`，交给迁移脚本解析 `notes`/`userPolicies`/`scores`/`wrong` 字段即可。若未打开过旧版页面或已清理浏览器数据，则无数据可迁，属正常情况。

---

## 七、待你确认的决策点

1. **题库落点**：方案 A（新建 quiz_questions 表，推荐）/ 方案 B（存入笔记）。
2. **是否允许新增 1-2 张轻量表**（`content_sources` 追溯表 + 可选题库表）——不改动现有 24 张表。
3. **旧版 localStorage 是否需要迁移**：若需要，请先按第六节方法导出；若不需要，学习进度从零开始。
4. **分批执行 vs 一次性执行**：建议按批次 0→7 逐批验收；也可以一次性全量导入后统一验收。
5. **领域对齐**：新版 10 个领域与旧版 10 板块基本对应，个别二级分类需新增（如"新型储能""氢能产业链""转型金融"），是否同意补建。

> **本报告不构成任何代码或数据变更。** 请确认后再进入实际迁移阶段。
