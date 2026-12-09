# -*- coding: utf8 -*-
"""
MariaDB/TDSQL Prometheus Exporter
数据库监控导出器
"""
from .config import (
    SECRET_ID,
    SECRET_KEY,
    MARIADB_ENDPOINT,
    REGION,
    DEFAULT_SCRAPE_INTERVAL,
    DEFAULT_PORT,
    DB_METRICS
)
from .api import (
    get_mariadb_client,
    get_db_instances,
    collect_all_db_metrics
)
from .metrics import (
    generate_prometheus_metrics,
    extract_db_instances_list
)
from .server import DBMetricsServer

__version__ = "1.0.0"
__all__ = [
    "SECRET_ID",
    "SECRET_KEY",
    "MARIADB_ENDPOINT",
    "REGION",
    "DEFAULT_SCRAPE_INTERVAL",
    "DEFAULT_PORT",
    "DB_METRICS",
    "get_mariadb_client",
    "get_db_instances",
    "collect_all_db_metrics",
    "generate_prometheus_metrics",
    "extract_db_instances_list",
    "DBMetricsServer"
]
