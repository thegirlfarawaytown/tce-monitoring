# -*- coding: utf8 -*-
"""
数据库指标模块 - 生成 Prometheus 格式的指标
"""
import json
from datetime import datetime
from typing import Dict, Any, Optional

from .config import DB_METRICS


# 自监控指标
DB_SELF_METRICS = [
    {
        "name": "scrape_success_total",
        "desc": "Total number of successful scrapes"
    },
    {
        "name": "scrape_failures_total",
        "desc": "Total number of failed scrapes"
    },
    {
        "name": "scrape_duration_seconds",
        "desc": "Time spent scraping metrics in seconds"
    },
    {
        "name": "instances_total",
        "desc": "Total number of database instances being monitored"
    },
    {
        "name": "last_scrape_timestamp_seconds",
        "desc": "Unix timestamp of the last successful scrape"
    }
]


def generate_prometheus_metrics(metrics_data: Dict[str, Dict], self_monitor: Optional[Dict[str, Any]] = None) -> str:
    """
    生成 Prometheus 格式的指标

    Args:
        metrics_data: 采集的监控数据
        self_monitor: 自监控数据（可选）

    Returns:
        Prometheus 格式的指标字符串
    """
    lines = []

    # 先输出 DB 指标的 HELP 和 TYPE 行
    for metric_info in DB_METRICS:
        metric_name = metric_info["name"]
        metric_desc = metric_info["desc"]
        lines.append(f"# HELP tce_db_{metric_name} {metric_desc}")
        lines.append(f"# TYPE tce_db_{metric_name} gauge")

    # 输出自监控指标的 HELP 和 TYPE 行
    for metric_info in DB_SELF_METRICS:
        metric_name = metric_info["name"]
        metric_desc = metric_info["desc"]
        lines.append(f"# HELP db_exporter_{metric_name} {metric_desc}")
        if metric_name.endswith("_total"):
            lines.append(f"# TYPE db_exporter_{metric_name} counter")
        else:
            lines.append(f"# TYPE db_exporter_{metric_name} gauge")

    # 输出 DB 指标数据
    for instance_id, data in metrics_data.items():
        instance = data.get("instance", {})
        metrics = data.get("metrics", {})

        for metric_info in DB_METRICS:
            metric_name = metric_info["name"]
            metric_data = metrics.get(metric_name)

            if metric_data is not None:
                # 兼容旧格式（只有值）和新格式（有value和timestamp）
                if isinstance(metric_data, dict):
                    value = metric_data.get("value")
                    timestamp = metric_data.get("timestamp")
                else:
                    value = metric_data
                    timestamp = None

                if value is not None:
                    # 指标行格式：metric_name{labels} value [timestamp]
                    if timestamp:
                        lines.append(
                            f"tce_db_{metric_name}"
                            f"{{instance_id=\"{instance.get('instance_id', '')}\","
                            f"instance_name=\"{instance.get('instance_name', '')}\","
                            f"vip=\"{instance.get('vip', '')}\","
                            f"vport=\"{instance.get('vport', '')}\","
                            f"zone=\"{instance.get('zone', '')}\","
                            f"status=\"{instance.get('status', '')}\","
                            f"db_version=\"{instance.get('db_version', '')}\"}} {value} {timestamp}"
                        )
                    else:
                        # 没有时间戳时回退到旧格式
                        lines.append(
                            f"tce_db_{metric_name}"
                            f"{{instance_id=\"{instance.get('instance_id', '')}\","
                            f"instance_name=\"{instance.get('instance_name', '')}\","
                            f"vip=\"{instance.get('vip', '')}\","
                            f"vport=\"{instance.get('vport', '')}\","
                            f"zone=\"{instance.get('zone', '')}\","
                            f"status=\"{instance.get('status', '')}\","
                            f"db_version=\"{instance.get('db_version', '')}\"}} {value}"
                        )

    # 输出生自监控指标
    if self_monitor:
        lines.append(f"db_exporter_scrape_success_total {self_monitor.get('scrape_success', 0)}")
        lines.append(f"db_exporter_scrape_failures_total {self_monitor.get('scrape_failures', 0)}")
        lines.append(f"db_exporter_scrape_duration_seconds {self_monitor.get('scrape_duration', 0)}")
        lines.append(f"db_exporter_instances_total {self_monitor.get('instances_count', 0)}")
        lines.append(f"db_exporter_last_scrape_timestamp_seconds {self_monitor.get('last_scrape_timestamp', 0)}")

    return "\n".join(lines)


def generate_slow_sql_json(metrics_data: Dict[str, Dict]) -> str:
    """
    生成慢SQL的JSON数据

    Args:
        metrics_data: 采集的监控数据

    Returns:
        慢SQL的JSON字符串
    """
    slow_sql_data = []
    for instance_id, data in metrics_data.items():
        instance = data.get("instance", {})
        slow_sql_list = data.get("slow_sql", [])

        if slow_sql_list:
            for sql in slow_sql_list:
                slow_sql_data.append({
                    "instance_id": instance_id,
                    "instance_name": instance.get("instance_name", ""),
                    "vip": instance.get("vip", ""),
                    "vport": instance.get("vport", ""),
                    "zone": instance.get("zone", ""),
                    "check_sum": sql.get("CheckSum", ""),
                    "db_name": sql.get("DbName", ""),
                    "sql_text": sql.get("SqlText", ""),
                    "user_host": sql.get("UserHost", ""),
                    "query_time": sql.get("QueryTime", 0),
                    "lock_time": sql.get("LockTime", 0),
                    "rows_sent": sql.get("RowsSent", 0),
                    "rows_examined": sql.get("RowsExamined", 0),
                    "timestamp": sql.get("Timestamp", 0),
                })

    return json.dumps(slow_sql_data, indent=2, ensure_ascii=False)


def extract_db_instances_list(metrics_data: Dict[str, Dict]) -> str:
    """
    从采集数据中提取数据库实例列表 JSON

    Args:
        metrics_data: 采集的监控数据

    Returns:
        实例列表的 JSON 字符串
    """
    instances_info = [v['instance'] for v in metrics_data.values()]
    return json.dumps(instances_info, indent=2, ensure_ascii=False)


def main():
    """单独调用此模块的测试入口"""
    print("数据库指标模块测试")
    print("=" * 50)

    # 测试数据 - 新格式（带时间戳）
    test_data = {
        "tdsql-test1": {
            "instance": {
                "instance_id": "tdsql-test1",
                "instance_name": "测试数据库1",
                "vip": "10.0.0.100",
                "vport": 3306,
                "zone": "test-zone",
                "status": "running",
                "db_version": "10.1.9"
            },
            "metrics": {
                "cpu_usage_rate": {
                    "value": 35.5,
                    "timestamp": 1714356300000
                },
                "memory_usage_rate": {
                    "value": 62.3,
                    "timestamp": 1714356300000
                }
            },
            "slow_sql": []
        }
    }

    metrics_output = generate_prometheus_metrics(test_data)
    print("Prometheus 指标输出:")
    print(metrics_output)


if __name__ == "__main__":
    main()
