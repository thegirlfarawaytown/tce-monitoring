# -*- coding: utf8 -*-
"""CVM Exporter 配置模块。

所有运行时配置均来自环境变量，避免在代码中硬编码云平台凭证或域名。
变量名分两套：新的通用名（TCE_*）与旧名（TCE_OPERATIONS_*），新名优先。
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
CVM_ENDPOINT = _env("TCE_CVM_ENDPOINT")
MONITOR_ENDPOINT = _env("TCE_MONITOR_ENDPOINT")
REGION = _env("TCE_REGION")

# 采集配置
DEFAULT_SCRAPE_INTERVAL = int(_env("TCE_SCRAPE_INTERVAL", default="60"))
DEFAULT_PORT = int(_env("TCE_CVM_EXPORTER_PORT", default="8000"))
INSTANCES_REFRESH_INTERVAL = int(_env("TCE_INSTANCES_REFRESH_INTERVAL", default="7200"))

# 需要采集的指标
METRICS = [
    {"name": "cpu_usage", "type": "gauge", "desc": "CPU 使用率"},
    {"name": "mem_used", "type": "gauge", "desc": "内存使用量"},
    {"name": "mem_usage", "type": "gauge", "desc": "内存使用率"},
    {"name": "lan_outtraffic", "type": "gauge", "desc": "内网出带宽"},
    {"name": "wan_outtraffic", "type": "gauge", "desc": "外网出带宽"},
    {"name": "cpu_loadavg", "type": "gauge", "desc": "CPU 负载"},
    {"name": "base_cpu_usage", "type": "gauge", "desc": "基础 CPU 使用率"},
]

_REQUIRED = [
    ("TCE_SECRET_ID", SECRET_ID),
    ("TCE_SECRET_KEY", SECRET_KEY),
    ("TCE_CVM_ENDPOINT", CVM_ENDPOINT),
    ("TCE_MONITOR_ENDPOINT", MONITOR_ENDPOINT),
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