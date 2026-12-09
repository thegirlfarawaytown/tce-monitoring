#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prometheus 远程写入工具 - 完整实现
支持:
- 指定实例
- 指定时间范围
- 批量写入历史数据
"""
import os
import sys
import time
import json
import struct
import snappy
import requests
import argparse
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


def encode_varint(value):
    buf = b""
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            buf += bytes([byte | 0x80])
        else:
            buf += bytes([byte])
            break
    return buf


def encode_string(s):
    s_bytes = s.encode("utf-8")
    return encode_varint(len(s_bytes)) + s_bytes


def encode_label(name, value):
    buf = b""
    buf += bytes([(1 << 3) | 2])
    buf += encode_string(name)
    buf += bytes([(2 << 3) | 2])
    buf += encode_string(value)
    return buf


def encode_sample(ts_ms, value):
    buf = b""
    buf += bytes([(1 << 3) | 1])
    buf += struct.pack("<d", value)
    buf += bytes([(2 << 3) | 0])
    buf += encode_varint(ts_ms & 0xFFFFFFFFFFFFFFFF)
    return buf


def encode_time_series(labels_bytes_list, samples_bytes_list):
    buf = b""
    for labels_bytes in labels_bytes_list:
        buf += bytes([(1 << 3) | 2])
        buf += encode_varint(len(labels_bytes))
        buf += labels_bytes
    for sample_bytes in samples_bytes_list:
        buf += bytes([(2 << 3) | 2])
        buf += encode_varint(len(sample_bytes))
        buf += sample_bytes
    return buf


def encode_write_request(series_bytes_list):
    buf = b""
    for series_bytes in series_bytes_list:
        buf += bytes([(1 << 3) | 2])
        buf += encode_varint(len(series_bytes))
        buf += series_bytes
    return buf


def get_monitor_client():
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    httpProfile = HttpProfile()
    httpProfile.endpoint = MONITOR_ENDPOINT
    clientProfile = ClientProfile()
    clientProfile.httpProfile = httpProfile
    from tcecloud.monitor.v20170312 import monitor_client
    return monitor_client.MonitorClient(cred, REGION, clientProfile)


def get_cvm_client():
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    httpProfile = HttpProfile()
    httpProfile.endpoint = CVM_ENDPOINT
    clientProfile = ClientProfile()
    clientProfile.httpProfile = httpProfile
    from tcecloud.cvm.v20170312 import cvm_client
    return cvm_client.CvmClient(cred, REGION, clientProfile)


def list_all_instances():
    try:
        from tcecloud.cvm.v20170312 import cvm_client, models as cvm_models
        client = get_cvm_client()
        req = cvm_models.DescribeInstancesRequest()
        params = {}
        req.from_json_string(json.dumps(params))
        resp = client.DescribeInstances(req)
        result = json.loads(resp.to_json_string())
        if "Response" in result:
            result = result["Response"]
        instances = []
        for ins in result.get("InstanceSet", []):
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
        return instances
    except Exception as e:
        print(f"获取实例列表失败: {e}")
        return []


def get_instance_info(instance_id):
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
        print(f"获取实例信息失败: {e}")
        return None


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
                points_list = dp.get("Points", [])
                api_start_str = data.get("StartTime", start_str)
                try:
                    if '+' in api_start_str:
                        api_start_str = api_start_str.split('+')[0]
                    dt = datetime.fromisoformat(api_start_str.replace('T', ' '))
                    start_ts = int(dt.timestamp())
                except Exception:
                    start_ts = int(current_start.timestamp())
                for i, val in enumerate(points_list):
                    if val is not None:
                        point_ts = start_ts + i * period
                        all_points.append((point_ts * 1000, val))
        except Exception as e:
            print(f"查询指标 {metric_name} 失败: {e}")
        current_start = current_end
    return all_points


def load_history_data(instance_id, start_time, end_time, period=300):
    print(f"加载实例 {instance_id} 的历史数据...")
    print(f"时间范围: {start_time} 至 {end_time}")
    instance = get_instance_info(instance_id)
    if not instance:
        print("未找到实例")
        return None, []
    client = get_monitor_client()
    metric_samples = {}
    for metric_info in METRICS:
        metric_name = metric_info["name"]
        print(f"加载指标: {metric_name}...", end=" ", flush=True)
        points = get_metric_data_range(client, metric_name, instance_id, start_time, end_time, period)
        if metric_name == "mem_used":
            points = [(ts, val * 1024 * 1024) for ts, val in points]
        print(f"{len(points)} 个点")
        if points:
            metric_samples[metric_name] = points
    print(f"\n加载完成: {len(metric_samples)} 个指标")
    return instance, metric_samples


def create_payload_for_time_window(instance, metric_samples, start_ts_ms, end_ts_ms):
    all_series_bytes = []

    for metric_name, samples in metric_samples.items():
        batch_samples = [(ts, val) for ts, val in samples if start_ts_ms <= ts <= end_ts_ms]
        if not batch_samples:
            continue

        labels = [
            ("__name__", f"tce_cvm_{metric_name}"),
            ("instance_id", instance["instance_id"]),
            ("instance_name", instance["instance_name"]),
            ("private_ip", instance["private_ip"]),
            ("zone", instance["zone"]),
            ("instance_state", instance["instance_state"]),
            ("job", "tce_cvm"),
        ]
        labels_bytes = [encode_label(name, value) for name, value in labels]
        samples_bytes = [encode_sample(ts, val) for ts, val in batch_samples]
        series_bytes = encode_time_series(labels_bytes, samples_bytes)
        all_series_bytes.append(series_bytes)

    if not all_series_bytes:
        return None

    request_bytes = encode_write_request(all_series_bytes)
    return snappy.compress(request_bytes)


def write_to_prometheus_for_instance(instance, metric_samples, prometheus_url="http://localhost:9090"):
    print(f"\n写入实例 {instance['instance_id']} 的数据到 Prometheus...")
    test_url = f"{prometheus_url}/api/v1/query"
    try:
        resp = requests.get(test_url, params={"query": "up"}, timeout=5)
        print(f"Prometheus 连接正常: {resp.status_code}")
    except Exception as e:
        print(f"无法连接到 Prometheus: {e}")
        return False

    all_timestamps = set()
    for samples in metric_samples.values():
        for ts, _ in samples:
            all_timestamps.add(ts)
    if not all_timestamps:
        print("没有数据可写入")
        return False

    all_timestamps = sorted(list(all_timestamps))
    min_ts = all_timestamps[0]
    max_ts = all_timestamps[-1]
    total_samples = sum(len(v) for v in metric_samples.values())
    print(f"处理 {len(metric_samples)} 个指标，共 {total_samples} 个样本")
    print(f"时间范围: {datetime.fromtimestamp(min_ts//1000)} 至 {datetime.fromtimestamp(max_ts//1000)}")

    window_hours = 1
    window_ms = window_hours * 3600 * 1000

    success_count = 0
    fail_count = 0
    skip_count = 0

    headers = {
        "Content-Type": "application/x-protobuf",
        "Content-Encoding": "snappy",
        "X-Prometheus-Remote-Write-Version": "0.1.0",
        "User-Agent": "cvm-exporter-backfill/1.0",
    }
    write_url = f"{prometheus_url}/api/v1/write"

    current_start_ts = min_ts
    window_idx = 0

    while current_start_ts <= max_ts:
        current_end_ts = min(current_start_ts + window_ms, max_ts)
        window_idx += 1

        start_dt = datetime.fromtimestamp(current_start_ts // 1000)
        end_dt = datetime.fromtimestamp(current_end_ts // 1000)
        print(f"\n时间窗口 {window_idx}: {start_dt} 至 {end_dt}")

        payload = create_payload_for_time_window(instance, metric_samples, current_start_ts, current_end_ts)
        if not payload:
            print(f"  没有数据，跳过")
            current_start_ts = current_end_ts + 1
            continue

        try:
            resp = requests.post(write_url, data=payload, headers=headers, timeout=30)
            if resp.status_code in [200, 202, 204]:
                batch_count = sum(
                    len([(ts, val) for ts, val in samples if current_start_ts <= ts <= current_end_ts])
                    for samples in metric_samples.values()
                )
                success_count += batch_count
                print(f"  成功写入 {batch_count} 个样本")
            elif resp.status_code == 400 and "out of bounds" in resp.text:
                print(f"  跳过 (out of bounds)")
                skip_count += 1
            else:
                print(f"  失败 {resp.status_code}: {resp.text}")
                fail_count += 1
        except Exception as e:
            print(f"  异常: {e}")
            fail_count += 1

        current_start_ts = current_end_ts + 1

    print(f"\n{'='*60}")
    print(f"完成: 成功 {success_count}, 跳过 {skip_count}, 失败 {fail_count}")
    print(f"{'='*60}")
    return fail_count == 0


def main():
    parser = argparse.ArgumentParser(
        description="Prometheus 历史数据写入工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
前置要求:
  1. Prometheus 需要启用 Remote Write Receiver:
     --web.enable-remote-write-receiver
  2. 建议先停止 Prometheus 的 scrape job，避免数据写入完成后再恢复
示例:
  python prom_remote_write.py --instance ins-xxx --hours 48
  python prom_remote_write.py --all-instances --days 10
        """
    )
    parser.add_argument("--instance", help="实例 ID")
    parser.add_argument("--all-instances", action="store_true", help="处理所有实例")
    parser.add_argument("--hours", type=int, default=48, help="最近 N 小时")
    parser.add_argument("--days", type=int, help="最近 N 天")
    parser.add_argument("--start", help="开始时间")
    parser.add_argument("--end", help="结束时间")
    parser.add_argument("--period", type=int, default=300, help="数据周期")
    parser.add_argument("--prometheus", default="http://localhost:9090", help="Prometheus URL")
    args = parser.parse_args()
    if not args.instance and not args.all_instances:
        print("错误: 必须指定 --instance 或 --all-instances")
        parser.print_help()
        sys.exit(1)
    end_time = datetime.now()
    if args.end:
        end_time = datetime.strptime(args.end, "%Y-%m-%d %H:%M:%S")
    if args.start:
        start_time = datetime.strptime(args.start, "%Y-%m-%d %H:%M:%S")
    else:
        if args.days:
            start_time = end_time - timedelta(days=args.days)
        else:
            start_time = end_time - timedelta(hours=args.hours)
    instances = []
    if args.all_instances:
        print("获取所有实例列表...")
        instances = list_all_instances()
        print(f"找到 {len(instances)} 个实例")
        for i, ins in enumerate(instances):
            print(f"  {i+1}. {ins['instance_id']} ({ins['instance_name']})")
    else:
        instance = get_instance_info(args.instance)
        if instance:
            instances = [instance]
        else:
            print(f"未找到实例: {args.instance}")
            sys.exit(1)
    if not instances:
        print("没有实例可处理")
        sys.exit(1)
    print(f"\n{'='*60}")
    print(f"开始处理 {len(instances)} 个实例")
    print(f"时间范围: {start_time} 至 {end_time}")
    print(f"{'='*60}")
    success_instances = 0
    fail_instances = 0
    for idx, instance in enumerate(instances):
        print(f"\n{'='*60}")
        print(f"实例 {idx+1}/{len(instances)}: {instance['instance_id']}")
        print(f"{'='*60}")
        try:
            instance_info, metric_samples = load_history_data(
                instance["instance_id"],
                start_time,
                end_time,
                args.period
            )
            if not metric_samples:
                print(f"实例 {instance['instance_id']} 没有获取到数据，跳过")
                fail_instances += 1
                continue
            ok = write_to_prometheus_for_instance(
                instance_info,
                metric_samples,
                prometheus_url=args.prometheus
            )
            if ok:
                success_instances += 1
            else:
                fail_instances += 1
        except Exception as e:
            print(f"处理实例 {instance['instance_id']} 时出错: {e}")
            import traceback
            traceback.print_exc()
            fail_instances += 1
    print(f"\n{'='*60}")
    print("全部完成")
    print(f"  成功: {success_instances}")
    print(f"  失败: {fail_instances}")
    print(f"{'='*60}")
    if fail_instances > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
