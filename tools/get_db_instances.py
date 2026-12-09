#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""获取数据库实例列表和监控数据"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_exporter.config import SECRET_ID, SECRET_KEY, MARIADB_ENDPOINT, REGION, DB_METRICS
from db_exporter.api import get_mariadb_client, get_db_instances, get_db_metric_data
from datetime import datetime


def main():
    print("=" * 60)
    print("获取数据库实例列表")
    print("=" * 60)

    # 获取实例列表
    instances = get_db_instances(force_refresh=True)
    print(f"\n共找到 {len(instances)} 个数据库实例:\n")

    for idx, instance in enumerate(instances, 1):
        print(f"[{idx}] {instance.get('InstanceName')} ({instance.get('InstanceId')})")
        print(f"    VIP: {instance.get('Vip')}:{instance.get('Vport')}")
        print(f"    状态: {instance.get('StatusDesc')}")
        print(f"    版本: {instance.get('DbVersion')}")
        print(f"    配置: {instance.get('Memory')} MB / {instance.get('Storage')} GB")
        print()

    if instances:
        print("=" * 60)
        print("获取第一个实例的监控数据")
        print("=" * 60)

        instance = instances[0]
        instance_id = instance["InstanceId"]
        print(f"\n实例: {instance.get('InstanceName')} ({instance_id})\n")

        client = get_mariadb_client()

        for metric_info in DB_METRICS:
            metric_name = metric_info["name"]
            metric_desc = metric_info["desc"]

            try:
                data = get_db_metric_data(client, metric_name, instance_id)
                print(f"{metric_desc} ({metric_name}):")

                # 兼容两种响应格式
                if "Response" in data:
                    data_points = data["Response"].get("DataPoints", [])
                else:
                    data_points = data.get("DataPoints", [])

                if data_points:
                    dp = data_points[0]
                    timestamps = dp.get("Timestamps", [])
                    values = dp.get("Values", [])

                    valid_data = []
                    for ts, val in zip(timestamps, values):
                        if val is not None:
                            dt = datetime.fromtimestamp(ts)
                            valid_data.append((dt, val))

                    print(f"  数据点数量: {len(valid_data)}")
                    if valid_data:
                        print("  最新数据点:")
                        for dt, val in valid_data[-3:]:  # 最后3个点
                            print(f"    {dt.strftime('%H:%M:%S')}: {val}")
                else:
                    print("  无数据")

                print()

            except Exception as e:
                print(f"  获取失败: {e}\n")


if __name__ == "__main__":
    main()
