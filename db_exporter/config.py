# -*- coding: utf8 -*-
"""MariaDB/TDSQL Exporter 配置模块。

所有运行时配置均来自环境变量，避免在代码中硬编码云平台凭证或域名。
"""
import os


def _strip(value):
    """去掉环境变量里常见的引号和首尾空白。"""
    if value is None:
        return None
    return value.strip().strip('"').strip("'").strip('“').strip('”')


def _env(*names, default=None):
    """返回第一个非空的环境变量值；都没有则返回 default。"""
    for name in names:
        value = _strip(os.getenv(name))
        if value:
            return value
    return default


# 凭证（兼容旧变量名 TCE_OPERATIONS_PRIVATE_CLOUD_MONITOR_API_*）
SECRET_ID = _env("TCE_SECRET_ID", "TCE_OPERATIONS_PRIVATE_CLOUD_MONITOR_API_KEY")
SECRET_KEY = _env("TCE_SECRET_KEY", "TCE_OPERATIONS_PRIVATE_CLOUD_MONITOR_API_SECRECT")

# 云平台 API 端点与地域
MARIADB_ENDPOINT = _env("TCE_MARIADB_ENDPOINT")
REGION = _env("TCE_REGION")

# 采集配置
DEFAULT_SCRAPE_INTERVAL = int(_env("TCE_SCRAPE_INTERVAL", default="60"))
DEFAULT_PORT = int(_env("TCE_DB_EXPORTER_PORT", default="8001"))
INSTANCES_REFRESH_INTERVAL = int(_env("TCE_INSTANCES_REFRESH_INTERVAL", default="7200"))

# 需要采集的性能指标
# 通过腾讯云 DescribeDBDetailMetrics API 获取，namespace 隐式为 mariadb/tdsql
DB_METRICS = [
    {"name": "cpu_usage_rate", "type": "gauge", "desc": "CPU 使用率(%)"},
    {"name": "mem_hit_rate", "type": "gauge", "desc": "缓存命中率(%)"},
    {"name": "mem_available", "type": "gauge", "desc": "可用缓存空间(MB)"},
    {"name": "data_disk_used_rate", "type": "gauge", "desc": "磁盘空间利用率(%)"},
    {"name": "data_disk_available", "type": "gauge", "desc": "可用磁盘空间(GB)"},
    {"name": "binlog_used_disk", "type": "gauge", "desc": "已用日志磁盘空间(MB)"},
    {"name": "conn_active", "type": "gauge", "desc": "总连接数"},
    {"name": "conn_running", "type": "gauge", "desc": "活跃连接数"},
    {"name": "disk_iops", "type": "gauge", "desc": "磁盘 IOPS"},
]

# 慢 SQL 配置
SLOW_SQL_LIMIT = int(_env("TCE_SLOW_SQL_LIMIT", default="100"))
SLOW_SQL_REFRESH_INTERVAL = int(_env("TCE_SLOW_SQL_REFRESH_INTERVAL", default="300"))

_REQUIRED = [
    ("TCE_SECRET_ID", SECRET_ID),
    ("TCE_SECRET_KEY", SECRET_KEY),
    ("TCE_MARIADB_ENDPOINT", MARIADB_ENDPOINT),
    ("TCE_REGION", REGION),
]


def is_configured():
    return all(value for _, value in _REQUIRED)


def ensure_configured():
    """命令行入口调用：缺少必填配置时给出清晰提示并退出。"""
    missing = [name for name, value in _REQUIRED if not value]
    if not missing:
        return
    raise SystemExit(
        "缺少必填配置，请先设置环境变量：" + ", ".join(missing)
        + "。\n可参考仓库根目录的 .env.example。"
    )