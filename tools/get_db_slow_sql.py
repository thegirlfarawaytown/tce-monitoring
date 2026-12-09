#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""获取数据库慢 SQL 日志"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_exporter.config import SECRET_ID, SECRET_KEY, MARIADB_ENDPOINT, REGION
from db_exporter.api import get_mariadb_client, get_db_instances, get_slow_sql_logs
from datetime import datetime


def main():
    print("=" * 60)
    print("获取数据库实例列表")
    print("=" * 60)

    # 获取实例列表
    instances = get_db_instances(force_refresh=True)
    print(f"\n共找到 {len(instances)} 个数据库实例\n")

    if instances:
        instance = instances[0]
        instance_id = instance["InstanceId"]
        instance_name = instance.get("InstanceName")

        print("=" * 60)
        print(f"获取慢 SQL: {instance_name} ({instance_id})")
        print("=" * 60)

        client = get_mariadb_client()

        try:
            slow_sql = get_slow_sql_logs(client, instance_id)
            print(f"\n共获取到 {len(slow_sql)} 条慢 SQL 记录\n")

            if slow_sql:
                for idx, sql in enumerate(slow_sql[:10], 1):  # 只显示前10条
                    print("-" * 60)
                    print(f"[{idx}] 时间: {datetime.fromtimestamp(sql.get('Timestamp', 0))}")
                    print(f"      数据库: {sql.get('DbName')}")
                    print(f"      用户主机: {sql.get('UserHost')}")
                    print(f"      执行时间: {sql.get('QueryTime')}s")
                    print(f"      锁等待: {sql.get('LockTime')}s")
                    print(f"      扫描行数: {sql.get('RowsExamined')}")
                    print(f"      返回行数: {sql.get('RowsSent')}")
                    print(f"\nSQL 文本:\n{sql.get('SqlText')[:200]}...")
                    print()

        except Exception as e:
            print(f"获取慢 SQL 失败: {e}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    main()
