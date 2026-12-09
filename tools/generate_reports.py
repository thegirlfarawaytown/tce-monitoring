#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""生成CVM实例分析报告"""
import requests
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional

EXPORTER_URL = "http://localhost:8000"
REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance_reports")

METRICS_INFO = [
    ("cpu_usage", "CPU使用率", "%"),
    ("mem_used", "内存使用量", "bytes"),
    ("mem_usage", "内存使用率", "%"),
    ("lan_outtraffic", "内网出带宽", ""),
    ("wan_outtraffic", "外网出带宽", ""),
    ("cpu_loadavg", "CPU负载", ""),
    ("base_cpu_usage", "基础CPU使用率", "%"),
]


def get_instances() -> List[Dict]:
    """从exporter获取实例列表"""
    resp = requests.get(f"{EXPORTER_URL}/instances", timeout=10)
    return resp.json()


def get_metrics_data() -> Dict[str, Any]:
    """从exporter获取原始metrics数据并解析"""
    resp = requests.get(f"{EXPORTER_URL}/metrics", timeout=10)
    content = resp.text

    instance_metrics = {}

    for line in content.split("\n"):
        if line.startswith("#") or not line.strip():
            continue

        if line.startswith("tce_cvm_"):
            try:
                # 格式: metric_name{labels} value timestamp
                brace_pos = line.find("}")
                if brace_pos == -1:
                    continue

                metric_and_labels_part = line[:brace_pos + 1]
                rest_part = line[brace_pos + 1:].strip()

                metric_name = metric_and_labels_part.split("{")[0][len("tce_cvm_"):]
                labels_str = "{" + metric_and_labels_part.split("{", 1)[1]

                parts = rest_part.split()
                value = float(parts[0])

                labels = {}
                label_content = labels_str[1:-1]
                i = 0
                while i < len(label_content):
                    eq_pos = label_content.find('="', i)
                    if eq_pos == -1:
                        break
                    key = label_content[i:eq_pos].strip()
                    value_start = eq_pos + 2
                    quote_end = label_content.find('"', value_start)
                    if quote_end == -1:
                        break
                    val = label_content[value_start:quote_end]
                    labels[key] = val
                    i = quote_end + 2
                    if i < len(label_content) and label_content[i] == ',':
                        i += 1

                instance_id = labels.get("instance_id")
                if instance_id:
                    if instance_id not in instance_metrics:
                        instance_metrics[instance_id] = {
                            "instance_name": labels.get("instance_name", ""),
                            "private_ip": labels.get("private_ip", ""),
                            "zone": labels.get("zone", ""),
                            "instance_state": labels.get("instance_state", ""),
                            "metrics": {}
                        }
                    instance_metrics[instance_id]["metrics"][metric_name] = value
            except Exception as e:
                continue

    return instance_metrics


def format_bytes(value: float) -> str:
    """格式化字节数"""
    if value >= 1024 * 1024 * 1024:
        return f"{value / (1024 * 1024 * 1024):.2f} GB"
    elif value >= 1024 * 1024:
        return f"{value / (1024 * 1024):.2f} MB"
    elif value >= 1024:
        return f"{value / 1024:.2f} KB"
    return f"{value:.0f} Bytes"


def get_status_level(value: float, metric_name: str) -> tuple:
    """根据值获取状态级别"""
    if metric_name in ["cpu_usage", "mem_usage"]:
        if value > 90:
            return "🔴", "严重"
        elif value > 75:
            return "🟠", "偏高"
        elif value > 50:
            return "🟡", "正常"
        elif value > 20:
            return "🟢", "良好"
        else:
            return "🟢", "偏低"
    elif metric_name == "cpu_loadavg":
        if value > 10:
            return "🔴", "严重过载"
        elif value > 5:
            return "🟠", "偏高"
        elif value > 2:
            return "🟡", "正常"
        else:
            return "🟢", "良好"
    return "🟢", "正常"

def analyze_instance(instance_data: Dict, metrics: Optional[Dict] = None) -> str:
    """生成单个实例的分析报告"""
    instance_id = instance_data["instance_id"]
    instance_name = instance_data["instance_name"]
    private_ip = instance_data.get("private_ip", "")
    zone = instance_data.get("zone", "")
    state = instance_data.get("instance_state", "")

    if metrics is None:
        metrics = {}

    status_icon = "🟢" if state == "RUNNING" else "🟡" if state == "STOPPED" else "⚪"

    critical_issues = []
    warnings = []
    info_items = []
    recommendations = []
    notes = []

    has_metrics = any(v is not None for v in metrics.values())

    if not has_metrics:
        if state == "STOPPED":
            notes.append("实例已关机，无监控数据")
        else:
            notes.append("暂无监控数据，可能是API暂未返回或数据采集进行中")

    cpu_usage = metrics.get("cpu_usage")
    mem_usage = metrics.get("mem_usage")
    mem_used = metrics.get("mem_used")
    cpu_loadavg = metrics.get("cpu_loadavg")
    lan_outtraffic = metrics.get("lan_outtraffic")
    wan_outtraffic = metrics.get("wan_outtraffic")
    base_cpu_usage = metrics.get("base_cpu_usage")

    # CPU 分析
    if cpu_usage is not None:
        cpu_level, cpu_label = get_status_level(cpu_usage, "cpu_usage")
        if cpu_level == "🔴":
            critical_issues.append(f"CPU使用率严重过高: {cpu_usage:.1f}%")
        elif cpu_level == "🟠":
            warnings.append(f"CPU使用率偏高: {cpu_usage:.1f}%")
        elif cpu_usage < 10:
            info_items.append(f"CPU使用率较低: {cpu_usage:.1f}%，资源可能闲置")

    # 内存分析
    if mem_usage is not None:
        mem_level, mem_label = get_status_level(mem_usage, "mem_usage")
        if mem_level == "🔴":
            critical_issues.append(f"内存使用率严重过高: {mem_usage:.1f}%")
        elif mem_level == "🟠":
            warnings.append(f"内存使用率偏高: {mem_usage:.1f}%")
        elif mem_usage < 10:
            info_items.append(f"内存使用率较低: {mem_usage:.1f}%，资源可能闲置")

    # CPU 负载分析
    if cpu_loadavg is not None:
        load_level, load_label = get_status_level(cpu_loadavg, "cpu_loadavg")
        if load_level == "🔴":
            critical_issues.append(f"CPU负载严重过高: {cpu_loadavg:.2f}")
        elif load_level == "🟠":
            warnings.append(f"CPU负载偏高: {cpu_loadavg:.2f}")

    # 生成建议
    if cpu_usage is not None and cpu_usage > 75:
        recommendations.append("检查CPU密集型进程，考虑优化代码或扩容")
    elif cpu_usage is not None and cpu_usage < 10:
        recommendations.append("评估业务负载，考虑与其他低负载实例合并")

    if mem_usage is not None and mem_usage > 75:
        recommendations.append("检查内存泄漏，考虑优化内存使用或增加内存")
    elif mem_usage is not None and mem_usage < 10:
        recommendations.append("评估内存配置，考虑调整为更小规格")

    if lan_outtraffic is not None and lan_outtraffic > 100:
        recommendations.append("内网流量较高，关注网络带宽瓶颈")

    if wan_outtraffic is not None and wan_outtraffic > 50:
        recommendations.append("外网流量较高，评估是否需要CDN加速")

    report_lines = []
    report_lines.append(f"# {instance_name} 监控分析报告")
    report_lines.append(f"\n**实例ID**: {instance_id}")
    report_lines.append(f"**私网IP**: {private_ip}")
    report_lines.append(f"**可用区**: {zone}")
    report_lines.append(f"**分析时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # 执行摘要
    report_lines.append(f"\n---")
    report_lines.append(f"\n## 1. 执行摘要")

    if critical_issues or warnings:
        report_lines.append(f"\n本实例存在以下需要关注的问题：")
        report_lines.append(f"\n| 问题 | 严重程度 | 状态 |")
        report_lines.append(f"|------|----------|------|")
        for issue in critical_issues:
            report_lines.append(f"| {issue} | 🔴 严重 | 需要立即关注 |")
        for warning in warnings:
            report_lines.append(f"| {warning} | 🟠 警告 | 建议关注 |")
        for info in info_items:
            report_lines.append(f"| {info} | 🟢 信息 | - |")
    elif has_metrics:
        report_lines.append(f"\n✅ **实例运行状态良好，未发现严重问题**")

    if notes:
        for note in notes:
            report_lines.append(f"\n📝 {note}")

    if state == "RUNNING":
        report_lines.append(f"\n---")
        report_lines.append(f"\n## 2. 性能指标详情")

        # CPU 分析
        report_lines.append(f"\n### 2.1 CPU 性能")
        report_lines.append(f"\n| 指标 | 当前值 | 评价 |")
        report_lines.append(f"|------|--------|------|")

        if cpu_usage is not None:
            cpu_level, cpu_label = get_status_level(cpu_usage, "cpu_usage")
            report_lines.append(f"| CPU使用率 | {cpu_usage:.1f}% | {cpu_level} {cpu_label} |")
        else:
            report_lines.append(f"| CPU使用率 | - | ❓ 无数据 |")

        if base_cpu_usage is not None:
            report_lines.append(f"| 基础CPU使用率 | {base_cpu_usage:.1f}% | 🟢 |")

        if cpu_loadavg is not None:
            load_level, load_label = get_status_level(cpu_loadavg, "cpu_loadavg")
            report_lines.append(f"| CPU负载 | {cpu_loadavg:.2f} | {load_level} {load_label} |")

        if cpu_usage is not None:
            report_lines.append(f"\n**CPU分析**:")
            if cpu_usage > 90:
                report_lines.append(f"\n🔴 严重过载，建议立即检查进程或扩容")
            elif cpu_usage > 75:
                report_lines.append(f"\n🟠 负载较高，建议关注进程情况")
            elif cpu_usage > 50:
                report_lines.append(f"\n🟢 负载正常，运行状态良好")
            elif cpu_usage > 20:
                report_lines.append(f"\n🟢 负载偏低，资源充足")
            else:
                report_lines.append(f"\n🟢 负载很低，考虑资源整合")

        # 内存分析
        report_lines.append(f"\n### 2.2 内存性能")
        report_lines.append(f"\n| 指标 | 当前值 | 评价 |")
        report_lines.append(f"|------|--------|------|")

        if mem_used is not None:
            report_lines.append(f"| 内存使用量 | {format_bytes(mem_used)} | 🟢 |")
        if mem_usage is not None:
            mem_level, mem_label = get_status_level(mem_usage, "mem_usage")
            report_lines.append(f"| 内存使用率 | {mem_usage:.1f}% | {mem_level} {mem_label} |")

        if mem_usage is not None:
            report_lines.append(f"\n**内存分析**:")
            if mem_usage > 90:
                report_lines.append(f"\n🔴 内存严重不足，存在OOM风险，建议立即处理")
            elif mem_usage > 75:
                report_lines.append(f"\n🟠 内存紧张，建议关注增长趋势")
            elif mem_usage > 50:
                report_lines.append(f"\n🟢 内存使用正常")
            elif mem_usage > 20:
                report_lines.append(f"\n🟢 内存充足")
            else:
                report_lines.append(f"\n🟢 内存使用率很低，考虑调整配置")

        # 网络分析
        report_lines.append(f"\n### 2.3 网络性能")
        report_lines.append(f"\n| 指标 | 当前值 | 说明 |")
        report_lines.append(f"|------|--------|------|")

        if lan_outtraffic is not None:
            report_lines.append(f"| 内网出带宽 | {lan_outtraffic:.2f} | 内网数据流出 |")
        if wan_outtraffic is not None:
            report_lines.append(f"| 外网出带宽 | {wan_outtraffic:.2f} | 公网数据流出 |")

    # 建议方案
    if recommendations:
        report_lines.append(f"\n---")
        report_lines.append(f"\n## 3. 优化建议")

        urgent_recs = [r for r in recommendations if "扩容" in r or "泄漏" in r]
        normal_recs = [r for r in recommendations if r not in urgent_recs]

        if urgent_recs:
            report_lines.append(f"\n### 3.1 高优先级建议")
            for rec in urgent_recs:
                report_lines.append(f"\n1. {rec}")

        if normal_recs:
            report_lines.append(f"\n### 3.2 一般建议")
            for rec in normal_recs:
                report_lines.append(f"\n1. {rec}")

    # 总结
    report_lines.append(f"\n---")
    report_lines.append(f"\n## 4. 总结")

    if state == "STOPPED":
        report_lines.append(f"\n🟡 实例当前处于关机状态")
    elif not has_metrics:
        report_lines.append(f"\n⏳ 等待监控数据采集")
    elif critical_issues:
        report_lines.append(f"\n🔴 **实例存在严重问题，建议立即处理**")
    elif warnings:
        report_lines.append(f"\n🟡 **实例运行基本正常，但有警告项需要关注**")
    else:
        report_lines.append(f"\n🟢 **实例运行状态良好，各项指标正常**")

    report_lines.append(f"\n---")
    report_lines.append(f"\n*此报告由CVM监控系统自动生成，数据基于当前监控状态*")

    return "\n".join(report_lines)


def safe_filename(name: str) -> str:
    """生成安全的文件名"""
    replace_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|', ' ']
    result = name
    for char in replace_chars:
        result = result.replace(char, '_')
    return result


def main():
    print("=" * 60)
    print("CVM 实例报告生成器")
    print("=" * 60)

    if not os.path.exists(REPORTS_DIR):
        os.makedirs(REPORTS_DIR)

    print(f"\n报告目录: {REPORTS_DIR}")

    print(f"\n正在获取实例列表...")
    instances = get_instances()
    print(f"共 {len(instances)} 个实例")

    print(f"\n正在获取监控数据...")
    metrics_data = get_metrics_data()
    print(f"获取到 {len(metrics_data)} 个实例的监控数据")

    print(f"\n开始生成报告...")

    # 统计数据
    running_count = 0
    stopped_count = 0
    with_metrics_count = 0
    high_cpu_count = 0
    high_mem_count = 0
    low_usage_count = 0

    generated_count = 0

    for instance in instances:
        instance_id = instance["instance_id"]
        instance_name = instance["instance_name"]
        state = instance.get("instance_state", "")

        if state == "RUNNING":
            running_count += 1
        elif state == "STOPPED":
            stopped_count += 1

        metrics = metrics_data.get(instance_id, {}).get("metrics") if instance_id in metrics_data else None

        if metrics and any(v is not None for v in metrics.values()):
            with_metrics_count += 1

            # 统计高负载实例
            cpu_usage = metrics.get("cpu_usage")
            mem_usage = metrics.get("mem_usage")

            if cpu_usage is not None and cpu_usage > 75:
                high_cpu_count += 1
            if mem_usage is not None and mem_usage > 75:
                high_mem_count += 1
            if cpu_usage is not None and mem_usage is not None and cpu_usage < 10 and mem_usage < 10:
                low_usage_count += 1

        report = analyze_instance(instance, metrics)

        filename = safe_filename(f"{instance_id}_{instance_name}.md")
        filepath = os.path.join(REPORTS_DIR, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(report)

        generated_count += 1
        if generated_count % 10 == 0 or generated_count == len(instances):
            print(f"已生成 {generated_count}/{len(instances)} 份报告")

    print(f"\n生成汇总文件...")

    summary_lines = []
    summary_lines.append("# CVM 实例监控汇总报告")
    summary_lines.append(f"\n**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    summary_lines.append(f"**实例总数**: {len(instances)} 台")
    summary_lines.append(f"**有监控数据**: {with_metrics_count} 台")

    summary_lines.append(f"\n---")
    summary_lines.append(f"\n## 1. 总体统计")

    summary_lines.append(f"\n### 1.1 实例状态")
    summary_lines.append(f"\n| 状态 | 数量 | 占比 |")
    summary_lines.append(f"|------|------|------|")
    summary_lines.append(f"| 🟢 运行中 | {running_count} | {running_count/len(instances)*100:.1f}% |")
    summary_lines.append(f"| 🟡 已停止 | {stopped_count} | {stopped_count/len(instances)*100:.1f}% |")
    summary_lines.append(f"| ⚪ 其他状态 | {len(instances)-running_count-stopped_count} | {(len(instances)-running_count-stopped_count)/len(instances)*100:.1f}% |")

    summary_lines.append(f"\n### 1.2 负载分布")
    summary_lines.append(f"\n| 类别 | 数量 | 说明 |")
    summary_lines.append(f"|------|------|------|")
    summary_lines.append(f"| 🔴 CPU 高负载 | {high_cpu_count} | CPU使用率 > 75% |")
    summary_lines.append(f"| 🔴 内存高负载 | {high_mem_count} | 内存使用率 > 75% |")
    summary_lines.append(f"| 🟢 低负载实例 | {low_usage_count} | CPU和内存使用率 < 10% |")

    summary_lines.append(f"\n---")
    summary_lines.append(f"\n## 2. 需要关注的实例")

    if high_cpu_count > 0 or high_mem_count > 0:
        if high_cpu_count > 0:
            summary_lines.append(f"\n### 2.1 高 CPU 负载实例 (CPU > 75%)")
            summary_lines.append(f"\n| 实例名称 | CPU使用率 | 链接 |")
            summary_lines.append(f"|----------|-----------|------|")
            for instance in instances:
                instance_id = instance["instance_id"]
                metrics = metrics_data.get(instance_id, {}).get("metrics") if instance_id in metrics_data else None
                if metrics:
                    cpu_usage = metrics.get("cpu_usage")
                    if cpu_usage is not None and cpu_usage > 75:
                        filename = safe_filename(f"{instance_id}_{instance['instance_name']}.md")
                        summary_lines.append(f"| {instance['instance_name']} | {cpu_usage:.1f}% | [查看报告]({filename}) |")

        if high_mem_count > 0:
            summary_lines.append(f"\n### 2.2 高内存负载实例 (内存 > 75%)")
            summary_lines.append(f"\n| 实例名称 | 内存使用率 | 链接 |")
            summary_lines.append(f"|----------|-----------|------|")
            for instance in instances:
                instance_id = instance["instance_id"]
                metrics = metrics_data.get(instance_id, {}).get("metrics") if instance_id in metrics_data else None
                if metrics:
                    mem_usage = metrics.get("mem_usage")
                    if mem_usage is not None and mem_usage > 75:
                        filename = safe_filename(f"{instance_id}_{instance['instance_name']}.md")
                        summary_lines.append(f"| {instance['instance_name']} | {mem_usage:.1f}% | [查看报告]({filename}) |")

    if low_usage_count > 0:
        summary_lines.append(f"\n### 2.3 资源利用率较低实例 (CPU和内存 < 10%)")
        summary_lines.append(f"\n| 实例名称 | CPU使用率 | 内存使用率 | 链接 |")
        summary_lines.append(f"|----------|-----------|-----------|------|")
        for instance in instances:
            instance_id = instance["instance_id"]
            metrics = metrics_data.get(instance_id, {}).get("metrics") if instance_id in metrics_data else None
            if metrics:
                cpu_usage = metrics.get("cpu_usage")
                mem_usage = metrics.get("mem_usage")
                if cpu_usage is not None and mem_usage is not None and cpu_usage < 10 and mem_usage < 10:
                    filename = safe_filename(f"{instance_id}_{instance['instance_name']}.md")
                    summary_lines.append(f"| {instance['instance_name']} | {cpu_usage:.1f}% | {mem_usage:.1f}% | [查看报告]({filename}) |")

    if high_cpu_count == 0 and high_mem_count == 0 and low_usage_count == 0:
        summary_lines.append(f"\n✅ **未发现需要特别关注的实例**")

    summary_lines.append(f"\n---")
    summary_lines.append(f"\n## 3. 完整实例列表")
    summary_lines.append(f"\n| 状态 | 实例名称 | 私网IP | 链接 |")
    summary_lines.append(f"|------|----------|--------|------|")

    for instance in instances:
        state = instance.get("instance_state", "")
        status_icon = "🟢" if state == "RUNNING" else "🟡" if state == "STOPPED" else "⚪"

        instance_id = instance["instance_id"]
        filename = safe_filename(f"{instance_id}_{instance['instance_name']}.md")
        summary_lines.append(f"| {status_icon} | {instance['instance_name']} | {instance.get('private_ip','')} | [查看报告]({filename}) |")

    summary_lines.append(f"\n---")
    summary_lines.append(f"\n## 4. 建议")

    if high_cpu_count > 0 or high_mem_count > 0:
        summary_lines.append(f"\n### 4.1 立即关注")
        if high_cpu_count > 0:
            summary_lines.append(f"\n- 🔴 优先处理 CPU 高负载实例，避免性能问题")
        if high_mem_count > 0:
            summary_lines.append(f"\n- 🔴 关注内存高负载实例，防止 OOM")

    if low_usage_count > 0:
        summary_lines.append(f"\n### 4.2 成本优化")
        summary_lines.append(f"\n- 🟢 评估低负载实例，考虑是否可以合并或降配")
        summary_lines.append(f"\n- 🟢 定期审查实例规格，避免资源浪费")

    summary_lines.append(f"\n### 4.3 监控建议")
    summary_lines.append(f"\n- 配置告警规则：CPU > 80%, 内存 > 85%")
    summary_lines.append(f"\n- 定期查看 Grafana 监控面板，了解趋势")
    summary_lines.append(f"\n- 建立实例巡检制度，及时发现异常")

    summary_lines.append(f"\n---")
    summary_lines.append(f"\n*汇总报告生成完毕，详情请查看各实例报告*")

    summary_file = os.path.join(REPORTS_DIR, "SUMMARY.md")
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write("\n".join(summary_lines))

    print(f"\n完成! 共生成 {generated_count} 份报告")
    print(f"汇总报告: file://{summary_file}")


if __name__ == "__main__":
    main()
