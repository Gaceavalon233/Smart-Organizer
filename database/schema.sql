-- Smart-Organizer 数据库结构（成员 D）
--
-- 四张表：rules / history / history_item / duplicate
--
-- 约定（对应团队文档的数据库设计）：
--   1. 历史记录只保存正式执行结果，模拟预览不写入；
--   2. 删除规则不连带删除历史：history.rule_id 外键 ON DELETE SET NULL，
--      同时 history.rule_name 保存规则名快照，规则删了历史页照样能显示；
--   3. 所有时间统一存 ISO 8601 文本（datetime.isoformat()）。

-- 整理规则（成员 C 的规则管理器写入 / 读取）
CREATE TABLE IF NOT EXISTS rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,             -- 规则名称
    config_yaml TEXT    NOT NULL,             -- 规则 YAML 原文
    enabled     INTEGER NOT NULL DEFAULT 1,   -- 1=启用 0=停用
    created_at  TEXT    NOT NULL,             -- 创建时间（ISO 文本）
    updated_at  TEXT    NOT NULL              -- 最后修改时间（ISO 文本）
);

-- 执行历史（一次 execute_run 一行）
CREATE TABLE IF NOT EXISTS history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id       TEXT    NOT NULL UNIQUE,    -- ExecutionResult.task_id
    rule_id       INTEGER,                    -- 关联规则，可空；规则删除后自动置 NULL
    rule_name     TEXT,                       -- 规则名快照（规则删除后仍可显示）
    started_at    TEXT    NOT NULL,
    finished_at   TEXT,
    total         INTEGER NOT NULL DEFAULT 0, -- 总操作数
    success_count INTEGER NOT NULL DEFAULT 0, -- 成功数
    failed_count  INTEGER NOT NULL DEFAULT 0, -- 失败数
    log           TEXT    NOT NULL DEFAULT '',-- 完整日志文本
    FOREIGN KEY (rule_id) REFERENCES rules(id) ON DELETE SET NULL
);

-- 操作明细（一次执行里的每一条文件操作，来自 ExecutionResult.actions）
CREATE TABLE IF NOT EXISTS history_item (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    history_id       INTEGER NOT NULL,
    source_path      TEXT    NOT NULL,        -- 源文件路径
    destination_path TEXT,                    -- 目标路径；删除操作为 NULL
    action           TEXT    NOT NULL,        -- move / copy / delete
    status           TEXT    NOT NULL,        -- pending / success / failed / skipped
    message          TEXT    NOT NULL DEFAULT '', -- 冲突 / 失败原因
    FOREIGN KEY (history_id) REFERENCES history(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_history_item_history ON history_item(history_id);

-- 重复文件扫描结果（一次完整扫描的留存记录，sha256 相同的属于同一组）
CREATE TABLE IF NOT EXISTS duplicate (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256      TEXT NOT NULL,                -- 组标识：内容哈希
    file_path   TEXT NOT NULL,                -- 文件路径
    file_size   INTEGER NOT NULL,             -- 字节大小
    detected_at TEXT NOT NULL,                -- 本次扫描时间（ISO 文本）
    UNIQUE (sha256, file_path)
);
CREATE INDEX IF NOT EXISTS idx_duplicate_sha256 ON duplicate(sha256);
