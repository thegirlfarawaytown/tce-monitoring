# -*- coding: utf8 -*-
"""
指标模块 - 生成 Prometheus 格式的指标
"""
import json
from datetime import datetime
from typing import Dict, Any, Optional

from .config import METRICS


# 自监控指标
SELF_METRICS = [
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
        "desc": "Total number of instances being monitored"
    },
    {
        "name": "last_scrape_timestamp_seconds",
        "desc": "Unix timestamp of the last successful scrape"
    }
]


def _get_latest_value(metric_data):
    """
    从指标数据中提取最新值（用于 Prometheus 实时采集模式）

    Args:
        metric_data: 指标数据，可能是列表、字典或纯值

    Returns:
        最新的值，或 None
    """
    if metric_data is None:
        return None

    if isinstance(metric_data, list):
        # 多个数据点的列表，取最后一个有效值
        for point in reversed(metric_data):
            if isinstance(point, dict):
                value = point.get("value")
                if value is not None:
                    return value
            elif point is not None:
                return point
        return None

    elif isinstance(metric_data, dict):
        value = metric_data.get("value")
        return value

    else:
        # 纯值
        return metric_data


def generate_prometheus_metrics(metrics_data: Dict[str, Dict], self_monitor: Optional[Dict[str, Any]] = None,
                                 include_timestamps: bool = False) -> str:
    """
    生成 Prometheus 格式的指标

    默认为实时采集模式：只输出每个指标的最新值，不带时间戳。
    Prometheus 会使用采集时间作为样本时间戳，确保 Grafana 看板正常显示。

    Args:
        metrics_data: 采集的监控数据 - 支持每个指标有多个数据点
        self_monitor: 自监控数据（可选）
        include_timestamps: 是否包含显式时间戳（用于历史数据回填）

    Returns:
        Prometheus 格式的指标字符串
    """
    lines = []

    # 先输出 CVM 指标的 HELP 和 TYPE 行
    for metric_info in METRICS:
        metric_name = metric_info["name"]
        metric_desc = metric_info["desc"]
        lines.append(f"# HELP tce_cvm_{metric_name} {metric_desc}")
        lines.append(f"# TYPE tce_cvm_{metric_name} gauge")

    # 输出自监控指标的 HELP 和 TYPE 行
    for metric_info in SELF_METRICS:
        metric_name = metric_info["name"]
        metric_desc = metric_info["desc"]
        lines.append(f"# HELP cvm_exporter_{metric_name} {metric_desc}")
        if metric_name.endswith("_total"):
            lines.append(f"# TYPE cvm_exporter_{metric_name} counter")
        else:
            lines.append(f"# TYPE cvm_exporter_{metric_name} gauge")

    # 输出 CVM 指标数据
    for instance_id, data in metrics_data.items():
        instance = data.get("instance", {})
        metrics = data.get("metrics", {})
        labels = (
            f"instance_id=\"{instance.get('instance_id', '')}\","
            f"instance_name=\"{instance.get('instance_name', '')}\","
            f"private_ip=\"{instance.get('private_ip', '')}\","
            f"zone=\"{instance.get('zone', '')}\","
            f"instance_state=\"{instance.get('instance_state', '')}\""
        )

        for metric_info in METRICS:
            metric_name = metric_info["name"]
            metric_data = metrics.get(metric_name)

            if metric_data is not None:
                if include_timestamps:
                    # 历史数据模式：输出所有数据点，带时间戳（秒）
                    if isinstance(metric_data, list):
                        for point in metric_data:
                            if isinstance(point, dict):
                                value = point.get("value")
                                timestamp = point.get("timestamp")
                                if value is not None and timestamp is not None:
                                    ts_seconds = int(timestamp) // 1000
                                    lines.append(f"tce_cvm_{metric_name}{{{labels}}} {value} {ts_seconds}")
                    elif isinstance(metric_data, dict):
                        value = metric_data.get("value")
                        timestamp = metric_data.get("timestamp")
                        if value is not None:
                            if timestamp:
                                ts_seconds = int(timestamp) // 1000
                                lines.append(f"tce_cvm_{metric_name}{{{labels}}} {value} {ts_seconds}")
                            else:
                                lines.append(f"tce_cvm_{metric_name}{{{labels}}} {value}")
                    else:
                        lines.append(f"tce_cvm_{metric_name}{{{labels}}} {metric_data}")
                else:
                    # 实时采集模式：只输出最新值，不带时间戳
                    value = _get_latest_value(metric_data)
                    if value is not None:
                        lines.append(f"tce_cvm_{metric_name}{{{labels}}} {value}")

    # 输出生自监控指标
    if self_monitor:
        lines.append(f"cvm_exporter_scrape_success_total {self_monitor.get('scrape_success', 0)}")
        lines.append(f"cvm_exporter_scrape_failures_total {self_monitor.get('scrape_failures', 0)}")
        lines.append(f"cvm_exporter_scrape_duration_seconds {self_monitor.get('scrape_duration', 0)}")
        lines.append(f"cvm_exporter_instances_total {self_monitor.get('instances_count', 0)}")
        lines.append(f"cvm_exporter_last_scrape_timestamp_seconds {self_monitor.get('last_scrape_timestamp', 0)}")

    return "\n".join(lines)


def extract_instances_list(metrics_data: Dict[str, Dict]) -> str:
    """
    从采集数据中提取实例列表 JSON

    Args:
        metrics_data: 采集的监控数据

    Returns:
        实例列表的 JSON 字符串
    """
    instances_info = [v['instance'] for v in metrics_data.values()]
    return json.dumps(instances_info, indent=2, ensure_ascii=False)


def main():
    """单独调用此模块的测试入口"""
    print("指标模块测试")
    print("=" * 50)

    # 测试数据 - 新格式（带时间戳）
    test_data = {
        "ins-test1": {
            "instance": {
                "instance_id": "ins-test1",
                "instance_name": "测试实例1",
                "private_ip": "10.0.0.1",
                "public_ip": None,
                "zone": "test-zone",
                "instance_state": "RUNNING"
            },
            "metrics": {
                "cpu_usage": {
                    "value": 10.5,
                    "timestamp": 1714356300000
                },
                "mem_used": {
                    "value": 512.0,
                    "timestamp": 1714356300000
                }
            }
        }
    }

    metrics_output = generate_prometheus_metrics(test_data)
    print("Prometheus 指标输出:")
    print(metrics_output)


if __name__ == "__main__":
    main()
