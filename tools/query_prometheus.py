#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""从 Prometheus 查询实例监控数据"""
import argparse
import requests
import json
from datetime import datetime, timedelta

PROMETHEUS_URL = "http://localhost:9090"


def query_prometheus(query):
    """执行 PromQL 查询"""
    url = f"{PROMETHEUS_URL}/api/v1/query"
    params = {"query": query}
    try:
        resp = requests.get(url, params=params, timeout=10)
        return resp.json()
    except Exception as e:
        return {"status": "error", "error": str(e)}


def query_range_prometheus(query, start, end, step=60):
    """执行范围查询"""
    url = f"{PROMETHEUS_URL}/api/v1/query_range"
    params = {
        "query": query,
        "start": start,
        "end": end,
        "step": step
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        return resp.json()
    except Exception as e:
        return {"status": "error", "error": str(e)}


def main(instance_id: str):
    print("=" * 70)
    print(f"分析实例: {instance_id}")
    print("=" * 70)

    # 1. 查找该实例的所有指标
    print("\n[1/5] 查找实例可用指标...")
    result = query_prometheus(f'{{instance_id="{instance_id}"}}')

    if result.get("status") != "success":
        print(f"查询失败: {result}")
        return

    series = result.get("data", {}).get("result", [])
    if not series:
        print(f"Prometheus 中没有找到实例 {instance_id} 的数据")
        print("可能原因：")
        print("  - Prometheus 刚启动，还没采集到数据")
        print("  - Exporter 没在运行")
        print("  - 实例标签名不匹配")

        # 尝试查找所有 tce_cvm 指标
        print("\n尝试查找所有 tce_cvm 指标...")
        all_result = query_prometheus('{__name__=~"tce_cvm_.*"}')
        if all_result.get("status") == "success":
            all_series = all_result.get("data", {}).get("result", [])
            print(f"找到 {len(all_series)} 个 tce_cvm 指标序列")
            if all_series:
                print("\n前5个序列的标签:")
                for s in all_series[:5]:
                    print(f"  {s.get('metric', {})}")
        return

    print(f"找到 {len(series)} 个指标序列")

    # 2. 提取实例基本信息
    print("\n[2/5] 提取实例信息...")
    metric_labels = series[0].get("metric", {})
    print("\n实例信息:")
    print(f"  实例ID: {metric_labels.get('instance_id')}")
    print(f"  实例名: {metric_labels.get('instance_name')}")
    print(f"  私网IP: {metric_labels.get('private_ip')}")
    print(f"  可用区: {metric_labels.get('zone')}")
    print(f"  状态: {metric_labels.get('instance_state')}")

    # 3. 获取当前监控值
    print("\n[3/5] 获取当前监控值...")
    metrics = [
        ("tce_cvm_cpu_usage", "CPU 使用率", "%"),
        ("tce_cvm_mem_used", "内存使用量", "bytes"),
        ("tce_cvm_mem_usage", "内存使用率", "%"),
        ("tce_cvm_lan_outtraffic", "内网出带宽", ""),
        ("tce_cvm_wan_outtraffic", "外网出带宽", ""),
        ("tce_cvm_cpu_loadavg", "CPU 负载", ""),
        ("tce_cvm_base_cpu_usage", "基础 CPU 使用率", "%"),
    ]

    current_values = {}

    print("\n当前监控值:")
    for metric_name, desc, unit in metrics:
        result = query_prometheus(f'{metric_name}{{instance_id="{instance_id}"}}')
        if result.get("status") == "success":
            data = result.get("data", {}).get("result", [])
            if data:
                value = data[0].get("value", [])
                if len(value) >= 2:
                    ts = datetime.fromtimestamp(value[0])
                    val = float(value[1])
                    current_values[metric_name] = (ts, val)

                    # 格式化显示
                    if metric_name == "tce_cvm_mem_used":
                        # bytes 转 MB/GB
                        if val >= 1024*1024*1024:
                            display_val = f"{val/(1024*1024*1024):.2f} GB"
                        elif val >= 1024*1024:
                            display_val = f"{val/(1024*1024):.2f} MB"
                        else:
                            display_val = f"{val:.0f} bytes"
                    elif unit == "%":
                        display_val = f"{val:.2f}%"
                    else:
                        display_val = f"{val:.2f}"

                    print(f"  {desc}: {display_val} (at {ts.strftime('%H:%M:%S')})")
                else:
                    print(f"  {desc}: --")
            else:
                print(f"  {desc}: --")

    # 4. 获取历史趋势数据
    print("\n[4/5] 获取历史趋势数据（最近48小时）...")
    end = datetime.now().timestamp()
    start = end - 48 * 3600  # 48小时前

    print("\n历史趋势（最近20个数据点）:")
    for metric_name, desc, unit in metrics:
        result = query_range_prometheus(
            f'{metric_name}{{instance_id="{instance_id}"}}',
            start, end, step=300
        )
        if result.get("status") == "success":
            data = result.get("data", {}).get("result", [])
            if data:
                values = data[0].get("values", [])
                if values:
                    print(f"\n  {desc}:")
                    print(f"  总数据点: {len(values)}")
                    print(f"  时间范围: {datetime.fromtimestamp(values[0][0])} 至 {datetime.fromtimestamp(values[-1][0])}")
                    print(f"\n  前10个点:")
                    # 显示前10个点
                    for ts, val in values[:10]:
                        dt = datetime.fromtimestamp(ts)
                        val = float(val)

                        if metric_name == "tce_cvm_mem_used":
                            if val >= 1024*1024*1024:
                                display_val = f"{val/(1024*1024*1024):.2f} GB"
                            elif val >= 1024*1024:
                                display_val = f"{val/(1024*1024):.2f} MB"
                            else:
                                display_val = f"{val:.0f} bytes"
                        elif unit == "%":
                            display_val = f"{val:.2f}%"
                        else:
                            display_val = f"{val:.2f}"

                        print(f"    {dt.strftime('%H:%M:%S')}: {display_val}")

    # 5. 总结
    print("\n[5/5] 分析完成")
    print("\n" + "=" * 70)
    print("提示: 可以在 Grafana 中查看更直观的图表")
    print(f"Grafana: http://localhost:9091/d/cvm-monitoring/")
    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从 Prometheus 查询指定 CVM 实例的监控数据")
    parser.add_argument("--instance", "-i", required=True, help="实例 ID，例如 ins-xxxxxxxx")
    args = parser.parse_args()
    main(args.instance)
