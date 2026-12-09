#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""获取指定实例的监控数据"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cvm_exporter.config import SECRET_ID, SECRET_KEY, MONITOR_ENDPOINT, REGION, METRICS
from cvm_exporter.api import get_cvm_client, get_monitor_client
from datetime import datetime, timedelta
from tcecloud.monitor.v20170312 import models


def get_instance_by_id(instance_id):
    """通过实例ID查找实例信息"""
    client = get_cvm_client()
    from tcecloud.cvm.v20170312 import cvm_models

    req = cvm_models.DescribeInstancesRequest()
    params = {
        "InstanceIds": [instance_id]
    }
    req.from_json_string(json.dumps(params))
    resp = client.DescribeInstances(req)
    result = json.loads(resp.to_json_string())

    if "Response" in result:
        instances = result["Response"].get("InstanceSet", [])
    else:
        instances = result.get("InstanceSet", [])

    return instances[0] if instances else None


def get_metric_data_detail(client, metric_name, instance_id):
    """获取单个指标的详细数据（含时间戳）"""
    now = datetime.now()
    end_time = now.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    start_time = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S+08:00")

    req = models.GetMonitorDataRequest()
    params = {
        "Namespace": "qce/cvm",
        "MetricName": metric_name,
        "StartTime": start_time,
        "EndTime": end_time,
        "Period": 300,
        "Dimensions": [{"unInstanceId": instance_id}],
        "Version": "2017-03-12"
    }
    req.from_json_string(json.dumps(params))
    resp = client.GetMonitorData(req)
    return json.loads(resp.to_json_string())


def main():
    instance_id = "ins-le9lj6tt"

    print("=" * 60)
    print(f"获取实例信息: {instance_id}")
    print("=" * 60)

    # 获取实例基本信息
    instance = get_instance_by_id(instance_id)
    if instance:
        print("\n实例基本信息:")
        print(f"  实例ID: {instance.get('InstanceId')}")
        print(f"  实例名: {instance.get('InstanceName')}")
        print(f"  私网IP: {instance.get('PrivateIp')}")
        print(f"  公网IP: {instance.get('PublicIp')}")
        print(f"  状态: {instance.get('InstanceState')}")
        print(f"  CPU: {instance.get('CPU')} 核")
        print(f"  内存: {instance.get('Memory')} MB")
        print(f"  可用区: {instance.get('Placement', {}).get('Zone')}")
        print(f"  创建时间: {instance.get('CreatedTime')}")
    else:
        print(f"未找到实例: {instance_id}")
        return

    print("\n" + "=" * 60)
    print("获取监控数据（最近1小时）")
    print("=" * 60)

    client = get_monitor_client()

    for metric_info in METRICS:
        metric_name = metric_info["name"]
        metric_desc = metric_info["desc"]

        try:
            data = get_metric_data_detail(client, metric_name, instance_id)
            print(f"\n{metric_desc} ({metric_name}):")

            # 兼容两种响应格式
            if "Response" in data:
                data_points = data["Response"].get("DataPoints", [])
            else:
                data_points = data.get("DataPoints", [])

            if data_points:
                dp = data_points[0]
                timestamps = dp.get("Timestamps", [])
                points = dp.get("Points", [])

                print(f"  数据点数量: {len([p for p in points if p is not None])}")

                # 打印所有非空数据点
                valid_data = []
                for ts, val in zip(timestamps, points):
                    if val is not None:
                        dt = datetime.fromtimestamp(ts)
                        valid_data.append((dt, val))

                if valid_data:
                    print("  最新数据点:")
                    for dt, val in valid_data[-3:]:  # 最后3个点
                        print(f"    {dt.strftime('%H:%M:%S')}: {val}")
            else:
                print("  无数据")

        except Exception as e:
            print(f"  获取失败: {e}")


if __name__ == "__main__":
    main()
