#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
导出历史数据为 OpenMetrics 格式，用于 promtool 生成 TSDB 块
"""
import os
import sys
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

# 从未安装的仓库根目录导入 cvm_exporter / tcecloud
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cvm_exporter.config import (
    SECRET_ID,
    SECRET_KEY,
    CVM_ENDPOINT,
    MONITOR_ENDPOINT,
    REGION,
    METRICS,
)

from tcecloud.common import credential
from tcecloud.common.profile.client_profile import ClientProfile
from tcecloud.common.profile.http_profile import HttpProfile


def get_monitor_client():
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    http_profile = HttpProfile()
    http_profile.endpoint = MONITOR_ENDPOINT
    client_profile = ClientProfile()
    client_profile.httpProfile = http_profile
    from tcecloud.monitor.v20170312 import monitor_client
    return monitor_client.MonitorClient(cred, REGION, client_profile)


def get_cvm_client():
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    http_profile = HttpProfile()
    http_profile.endpoint = CVM_ENDPOINT
    client_profile = ClientProfile()
    client_profile.httpProfile = http_profile
    from tcecloud.cvm.v20170312 import cvm_client
    return cvm_client.CvmClient(cred, REGION, client_profile)


def list_all_instances():
    try:
        from tcecloud.cvm.v20170312 import cvm_client, models as cvm_models
        client = get_cvm_client()
        instances = []
        offset = 0
        limit = 100
        while True:
            req = cvm_models.DescribeInstancesRequest()
            params = {
                "Offset": offset,
                "Limit": limit
            }
            req.from_json_string(json.dumps(params))
            resp = client.DescribeInstances(req)
            result = json.loads(resp.to_json_string())
            if "Response" in result:
                response = result["Response"]
                total_count = response.get("TotalCount", 0)
                instance_set = response.get("InstanceSet", [])
            else:
                total_count = result.get("TotalCount", 0)
                instance_set = result.get("InstanceSet", [])
            for ins in instance_set:
                private_ip_list = ins.get("PrivateIpAddresses", [])
                private_ip = private_ip_list[0] if private_ip_list else ""
                public_ip_list = ins.get("PublicIpAddresses", [])
                public_ip = public_ip_list[0] if public_ip_list else ""
                placement = ins.get("Placement", {})
                zone = placement.get("Zone", "") if placement else ""
                instances.append({
                    "instance_id": ins.get("InstanceId"),
                    "instance_name": ins.get("InstanceName", ins.get("InstanceId")),
                    "private_ip": private_ip,
                    "public_ip": public_ip,
                    "zone": zone,
                    "instance_state": ins.get("InstanceState", ""),
                })
            if offset + len(instance_set) >= total_count:
                break
            offset += limit
        return instances
    except Exception as e:
        print(f"获取实例列表失败: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return []


def get_metric_data_range(client, metric_name, instance_id, start_time, end_time, period=300):
    all_points = []
    chunk_hours = 24
    current_start = start_time
    while current_start < end_time:
        current_end = min(current_start + timedelta(hours=chunk_hours), end_time)
        start_str = current_start.strftime("%Y-%m-%dT%H:%M:%S+08:00")
        end_str = current_end.strftime("%Y-%m-%dT%H:%M:%S+08:00")
        try:
            from tcecloud.monitor.v20170312 import models
            params = {
                "Namespace": "qce/cvm",
                "MetricName": metric_name,
                "StartTime": start_str,
                "EndTime": end_str,
                "Period": period,
                "Dimensions": [{"unInstanceId": instance_id}],
                "Version": "2017-03-12"
            }
            req = models.GetMonitorDataRequest()
            req.from_json_string(json.dumps(params))
            resp = client.GetMonitorData(req)
            result = json.loads(resp.to_json_string())
            if "Response" in result:
                data = result["Response"]
            else:
                data = result
            data_points = data.get("DataPoints", [])
            if data_points:
                dp = data_points[0]
                points = dp.get("Points", [])
                api_start_str = data.get("StartTime", start_str)
                try:
                    if '+' in api_start_str:
                        api_start_str = api_start_str.split('+')[0]
                    dt = datetime.fromisoformat(api_start_str.replace('T', ' '))
                    start_ts = int(dt.timestamp())
                except Exception:
                    start_ts = int(current_start.timestamp())
                for i, val in enumerate(points):
                    if val is not None:
                        point_ts = start_ts + i * period
                        all_points.append((point_ts, val))
        except Exception as e:
            print(f"查询指标 {metric_name} 失败: {e}", file=sys.stderr)
        current_start = current_end
    return all_points


def escape_label_value(s):
    if s is None:
        return ""
    s = str(s)
    result = []
    for c in s:
        if c == '\\':
            result.append('\\\\')
        elif c == '"':
            result.append('\\"')
        elif c == '\n':
            result.append('\\n')
        else:
            result.append(c)
    return ''.join(result)


def format_labels(labels: Dict[str, str]) -> str:
    if not labels:
        return ""
    parts = []
    for k, v in sorted(labels.items()):
        parts.append(f'{k}="{escape_label_value(v)}"')
    return "{" + ",".join(parts) + "}"


def get_single_instance_info(instance_id):
    try:
        from tcecloud.cvm.v20170312 import cvm_client, models as cvm_models
        client = get_cvm_client()
        req = cvm_models.DescribeInstancesRequest()
        params = {"InstanceIds": [instance_id]}
        req.from_json_string(json.dumps(params))
        resp = client.DescribeInstances(req)
        result = json.loads(resp.to_json_string())
        if "Response" in result:
            result = result["Response"]
        instance_set = result.get("InstanceSet", [])
        if not instance_set:
            return None
        ins = instance_set[0]
        private_ip_list = ins.get("PrivateIpAddresses", [])
        private_ip = private_ip_list[0] if private_ip_list else ""
        public_ip_list = ins.get("PublicIpAddresses", [])
        public_ip = public_ip_list[0] if public_ip_list else ""
        placement = ins.get("Placement", {})
        zone = placement.get("Zone", "") if placement else ""
        return {
            "instance_id": ins.get("InstanceId"),
            "instance_name": ins.get("InstanceName", ins.get("InstanceId")),
            "private_ip": private_ip,
            "public_ip": public_ip,
            "zone": zone,
            "instance_state": ins.get("InstanceState", ""),
        }
    except Exception as e:
        print(f"获取实例信息失败: {e}", file=sys.stderr)
        return None


def main():
    import argparse
    parser = argparse.ArgumentParser(description="导出历史数据为 OpenMetrics 格式")
    parser.add_argument("--instance", help="实例ID (不指定则处理所有实例)")
    parser.add_argument("--hours", type=int, default=48, help="过去多少小时的数据")
    parser.add_argument("--period", type=int, default=300, help="数据周期(秒)")
    parser.add_argument("--output", help="输出文件路径 (默认stdout)")
    args = parser.parse_args()

    end_time = datetime.now()
    start_time = end_time - timedelta(hours=args.hours)

    print(f"时间范围: {start_time} 至 {end_time}", file=sys.stderr)

    instances = []
    instance_info_cache = {}

    if args.instance:
        instances = [args.instance]
        info = get_single_instance_info(args.instance)
        if info:
            instance_info_cache[args.instance] = info
    else:
        all_instances = list_all_instances()
        instances = [i["instance_id"] for i in all_instances]
        for ins in all_instances:
            instance_info_cache[ins["instance_id"]] = ins
        print(f"找到 {len(instances)} 个实例", file=sys.stderr)

    client = get_monitor_client()
    output_file = open(args.output, 'w', encoding='utf-8') if args.output else sys.stdout

    try:
        for metric_info in METRICS:
            metric_name = metric_info["name"]
            metric_desc = metric_info.get("description", metric_info.get("desc", ""))
            output_file.write(f"# HELP tce_cvm_{metric_name} {metric_desc}\n")
            output_file.write(f"# TYPE tce_cvm_{metric_name} gauge\n")

        for instance_id in instances:
            print(f"处理实例: {instance_id}", file=sys.stderr)

            if instance_id in instance_info_cache:
                instance_info = instance_info_cache[instance_id]
            else:
                instance_info = {
                    "instance_id": instance_id,
                    "instance_name": instance_id,
                    "private_ip": "",
                    "zone": "",
                    "instance_state": ""
                }

            for metric_info in METRICS:
                metric_name = metric_info["name"]
                print(f"  指标: {metric_name}", file=sys.stderr)

                points = get_metric_data_range(
                    client,
                    metric_name,
                    instance_id,
                    start_time,
                    end_time,
                    args.period
                )

                if metric_name == "mem_used":
                    points = [(ts, val * 1024 * 1024) for ts, val in points]

                labels = {
                    "instance_id": instance_info["instance_id"],
                    "instance_name": instance_info["instance_name"],
                    "private_ip": instance_info["private_ip"],
                    "zone": instance_info["zone"],
                    "instance_state": instance_info["instance_state"],
                    "job": "tce_cvm"
                }

                labels_str = format_labels(labels)
                for ts, val in points:
                    output_file.write(f"tce_cvm_{metric_name}{labels_str} {val} {ts}\n")

        output_file.write("# EOF\n")
        print("# EOF written to file", file=sys.stderr)

    finally:
        if args.output:
            output_file.close()


if __name__ == "__main__":
    main()
