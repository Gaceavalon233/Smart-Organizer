"""数据库层：SQLite 持久化（成员 D）。

供 C（规则存储）和 E（历史查询）通过 core/history_service 等上层服务调用，
业务规则（预览不入库、删除规则不删历史等）由上层保证。
"""

from database.db_manager import DbManager, default_db_path, get_db

__all__ = ["DbManager", "default_db_path", "get_db"]
