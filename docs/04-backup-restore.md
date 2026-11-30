# 数据备份与恢复说明

## 1. 备份包内容

备份由「系统设置 → 立即创建备份」生成，保存在 `data/backups/backup_YYYYMMDD_HHMMSS.zip`，包含：

```
kb.db          # SQLite 在线一致性快照（WAL 模式下安全复制）
uploads/...    # 全部原始上传文件，保持目录结构
manifest.txt   # 备份说明
```

## 2. 创建备份

**方式 A（推荐）**：应用 → 系统设置 → 备份与恢复 → 立即创建备份。

**方式 B（命令行）**：

```bash
cd backend
python -c "
from app.database import SessionLocal
from app.services.backup import create_backup
db = SessionLocal(); print(create_backup(db)); db.close()
"
```

**方式 C（手动冷备份）**：先停止应用，再复制整个 `data/` 目录。这是最简单的整库备份方式。

建议频率：每周一次，或每次批量导入重要文件后手动备份。备份包可复制到其他磁盘或网盘保存。

## 3. 恢复备份

**应用内**：系统设置 → 备份列表 → 点击「恢复」→ 二次确认。

恢复过程：

1. 校验备份包格式（必须包含 `kb.db`）
2. 关闭数据库引擎连接
3. 当前数据库重命名为 `kb.db.before_restore` 保留
4. 当前 `uploads/` 重命名为 `uploads_old_时间戳` 保留
5. 解压备份中的数据库和文件到 `data/`

恢复后刷新页面即可看到备份时的数据。

**命令行恢复**：

```bash
cd backend
python -c "
from pathlib import Path
from app.services.backup import restore_backup
print(restore_backup(Path('../data/backups/backup_20261127_120000.zip')))
"
```

## 4. 回滚

若恢复后发现问题：

1. 停止应用
2. 将 `data/kb.db.before_restore` 改回 `data/kb.db`
3. 将 `data/uploads_old_时间戳` 改回 `data/uploads/`
4. 重启应用

## 5. 批量导出文件

系统设置 → 批量导出文件 → 勾选文件 → 导出所选，生成 `export_*.zip`，内容为原始文件（不是链接或元数据）。也可调用 `POST /api/system/export`：

```json
{"file_ids": [1, 2, 3]}
```

## 6. 迁移到新电脑

1. 复制整个项目目录到新电脑（含 `data/`）
2. 双击 `start.bat`（首次会安装依赖）
3. 数据、文件、索引全部保留，无需重新导入

若只迁移数据：复制 `data/` 目录覆盖新环境的 `data/`，然后运行 `python backend/init_db.py`（幂等）。

## 7. 自检记录

| 操作 | 验证结果 |
|---|---|
| 创建备份 | ✅ 生成 zip 包，含 kb.db 与 uploads |
| 备份列表 | ✅ 可列出并展示大小、时间 |
| 恢复备份 | ✅ 数据库与文件还原成功，返回还原文件数 |
| 批量导出 | ✅ 返回有效 ZIP（PK 文件头） |
| 旧数据保留 | ✅ kb.db.before_restore 与 uploads_old_* |
