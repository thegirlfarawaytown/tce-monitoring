# -*- coding: utf8 -*-
"""
数据库API模块 - 封装对腾讯云 MariaDB/TDSQL API 的调用
"""
import time
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from tcecloud.common import credential
from tcecloud.common.profile.client_profile import ClientProfile
from tcecloud.common.profile.http_profile import HttpProfile

from .config import (
    SECRET_ID,
    SECRET_KEY,
    MARIADB_ENDPOINT,
    REGION,
    DB_METRICS,
    SLOW_SQL_LIMIT
)

# 全局缓存
_instances_cache: List[Dict] = []
_instances_last_refresh: float = 0
_slow_sql_cache: Dict[str, List[Dict]] = {}
_slow_sql_last_refresh: float = 0


def get_mariadb_client():
    """获取 MariaDB 客户端"""
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    httpProfile = HttpProfile()
    httpProfile.endpoint = MARIADB_ENDPOINT
    httpProfile.reqMethod = "POST"
    httpProfile.reqTimeout = 60
    clientProfile = ClientProfile()
    clientProfile.signMethod = "TC3-HMAC-SHA256"
    clientProfile.httpProfile = httpProfile
    from tcecloud.mariadb.v20170312 import mariadb_client
    return mariadb_client.MariadbClient(cred, REGION, clientProfile)


def fetch_all_db_instances() -> List[Dict]:
    """从 API 获取所有数据库实例"""
    try:
        from tcecloud.mariadb.v20170312 import mariadb_client, models as mariadb_models
        client = get_mariadb_client()

        instances = []
        offset = 0
        limit = 100

        while True:
            req = mariadb_models.DescribeDBInstancesRequest()
            params = {
                "Offset": offset,
                "Limit": limit
            }
            req.from_json_string(json.dumps(params))
            resp = client.DescribeDBInstances(req)
            result = json.loads(resp.to_json_string())

            # 兼容两种响应格式：直接返回或包装在 Response 中
            if "Response" in result:
                response = result.get("Response", {})
                total_count = response.get("TotalCount", 0)
                instance_set = response.get("Instances", [])
            else:
                total_count = result.get("TotalCount", 0)
                instance_set = result.get("Instances", [])

            for ins in instance_set:
                instances.append({
                    "instance_id": ins.get("InstanceId"),
                    "instance_name": ins.get("InstanceName", ins.get("InstanceId")),
                    "vip": ins.get("Vip", ""),
                    "vport": ins.get("Vport", 0),
                    "zone": ins.get("Zone", ""),
                    "status": ins.get("Status", ""),
                    "status_desc": ins.get("StatusDesc", ""),
                    "db_version": ins.get("DbVersion", ""),
                    "memory": ins.get("Memory", 0),
                    "storage": ins.get("Storage", 0),
                    "project_id": ins.get("ProjectId", 0),
                    "auto_renew_flag": ins.get("AutoRenewFlag", 0),
                    "isolate_time": ins.get("IsolateTime", ""),
                    "create_time": ins.get("CreateTime", ""),
                    "nodes": ins.get("Nodes", []),
                })

            if offset + len(instance_set) >= total_count:
                break

            offset += limit

        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{dt_str}] 从 API 获取到 {len(instances)} 个数据库实例")
        return instances

    except Exception as e:
        print(f"获取数据库实例列表失败: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_db_instances(force_refresh: bool = False, refresh_interval: int = 7200) -> List[Dict]:
    """获取数据库实例列表（带缓存）"""
    global _instances_cache, _instances_last_refresh

    current_time = time.time()
    need_refresh = force_refresh or not _instances_cache or (current_time - _instances_last_refresh) > refresh_interval

    if need_refresh:
        _instances_cache = fetch_all_db_instances()
        _instances_last_refresh = current_time

    return _instances_cache.copy()


def get_db_metric_data(client, metric_name: str, instance_id: str, period: int = 60) -> Dict:
    """获取数据库单个指标数据"""
    from tcecloud.mariadb.v20170312 import models
    now = datetime.now()
    end_time = now.strftime("%Y-%m-%d")
    start_time = (now - timedelta(days=1)).strftime("%Y-%m-%d")

    try:
        req = models.DescribeDBDetailMetricsRequest()
        params = {
            "InstanceId": instance_id,
            "StartTime": start_time,
            "EndTime": end_time,
            "MetricNames": [metric_name],
            "Period": period
        }
        req.from_json_string(json.dumps(params))
        resp = client.DescribeDBDetailMetrics(req)
        result = json.loads(resp.to_json_string())

        # 兼容两种响应格式
        if "Response" in result:
            data = result["Response"]
        else:
            data = result

        # 数据实际在 MasterDataPoints 中
        data_points = data.get("MasterDataPoints", [])

        return {
            "data_points": data_points,
            "start_time": data.get("StartTime", start_time),
            "end_time": data.get("EndTime", end_time),
            "period": data.get("Period", period)
        }
    except Exception:
        # 指标获取失败时返回空数据
        return {
            "data_points": [],
            "start_time": start_time,
            "end_time": end_time,
            "period": period
        }


def get_latest_db_value(data_points: List) -> Optional[Dict]:
    """
    从数据库数据点中获取最新的有效值及其时间戳

    Args:
        data_points: API返回的数据点 (MasterDataPoints)

    Returns:
        {"value": float, "timestamp": int} 或 None
        timestamp 是毫秒级 Unix 时间戳
    """
    if not data_points:
        return None

    # 查找对应的指标数据
    for dp in data_points:
        points = dp.get("Values", [])
        timestamps = dp.get("Timestamps", [])

        if not points or not timestamps:
            continue

        # 倒序查找第一个非 null 的值
        for i in reversed(range(len(points))):
            p = points[i]
            if p is not None and p != 0:
                return {
                    "value": p,
                    "timestamp": timestamps[i] * 1000
                }
            elif p == 0:
                # 0 也是有效值
                return {
                    "value": p,
                    "timestamp": timestamps[i] * 1000
                }

    return None


def get_db_backup_files(instance_id: str, backup_type: int = 2, client=None) -> Dict[str, Any]:
    """
    获取数据库备份文件列表

    Args:
        instance_id: 数据库实例 ID
        backup_type: 日志/备份类型
            1 - binlog
            2 - 冷备 (默认)
            3 - errlog
            4 - slowlog
        client: 可选，复用已有客户端

    Returns:
        包含 Total、Files、VpcPrefix、NormalPrefix 等字段的字典
    """
    from tcecloud.mariadb.v20170312 import models

    if client is None:
        client = get_mariadb_client()

    req = models.DescribeDBLogFilesRequest()
    params = {
        "Region": REGION,
        "InstanceId": instance_id,
        "Type": backup_type,
    }
    req.from_json_string(json.dumps(params))
    resp = client.DescribeDBLogFiles(req)
    result = json.loads(resp.to_json_string())

    if "Response" in result:
        return result["Response"]
    return result


def collect_all_db_backups(backup_type: int = 2, limit: int = None,
                            print_progress: bool = True) -> Dict[str, Dict]:
    """
    批量获取所有数据库实例的备份文件列表

    Args:
        backup_type: 日志/备份类型 (1=binlog, 2=冷备, 3=errlog, 4=slowlog)
        limit: 限制查询的实例数量
        print_progress: 是否打印进度

    Returns:
        {instance_id: {"instance": {...}, "backup": {Total, Files, ...}}}
    """
    client = get_mariadb_client()
    instances = get_db_instances()

    if limit:
        instances = instances[:limit]

    type_names = {1: "binlog", 2: "冷备", 3: "errlog", 4: "slowlog"}
    type_name = type_names.get(backup_type, f"type={backup_type}")

    if print_progress:
        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{dt_str}] 开始查询 {len(instances)} 个实例的 {type_name} 列表...")

    all_data = {}
    for idx, instance in enumerate(instances, 1):
        instance_id = instance["instance_id"]
        try:
            backup = get_db_backup_files(instance_id, backup_type, client=client)
        except Exception as e:
            if print_progress:
                print(f"  [{idx}/{len(instances)}] {instance_id} 查询失败: {e}")
            backup = {"Total": 0, "Files": [], "Error": str(e)}

        all_data[instance_id] = {
            "instance": instance,
            "backup": backup,
        }

        if print_progress and (idx % 10 == 0 or idx == 1 or idx == len(instances)):
            total = backup.get("Total", 0)
            print(f"  [{idx}/{len(instances)}] {instance['instance_name']}: {total} 个文件")

    return all_data


def get_slow_sql_logs(client, instance_id: str, limit: int = SLOW_SQL_LIMIT) -> List[Dict]:
    """获取慢SQL日志"""
    from tcecloud.mariadb.v20170312 import models
    now = datetime.now()
    end_time = now.strftime("%Y-%m-%d %H:%M:%S")
    start_time = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        req = models.DescribeDBSlowLogsRequest()
        params = {
            "InstanceId": instance_id,
            "StartTime": start_time,
            "EndTime": end_time,
            "Limit": limit,
            "Offset": 0
        }
        req.from_json_string(json.dumps(params))
        resp = client.DescribeDBSlowLogs(req)
        result = json.loads(resp.to_json_string())

        # 兼容两种响应格式
        if "Response" in result:
            data = result["Response"]
        else:
            data = result

        return data.get("SlowLogs", [])

    except Exception as e:
        print(f"获取慢SQL失败 ({instance_id}): {e}")
        return []


def collect_all_db_metrics(limit: int = None, print_progress: bool = True, collect_slow_sql: bool = True) -> Dict[str, Dict]:
    """
    采集所有数据库实例的所有指标

    Args:
        limit: 限制采集的实例数量（用于测试）
        print_progress: 是否打印进度
        collect_slow_sql: 是否采集慢SQL
    """
    dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if print_progress:
        print(f"[{dt_str}] 开始采集数据库监控数据...")

    try:
        client = get_mariadb_client()
        instances = get_db_instances()

        if limit:
            instances = instances[:limit]
            if print_progress:
                print(f"限制采集前 {len(instances)} 个实例")

        all_data = {}
        success_count = 0

        for idx, instance in enumerate(instances, 1):
            instance_id = instance["instance_id"]
            instance_name = instance["instance_name"]

            if print_progress and (idx % 20 == 0 or idx == 1 or idx == len(instances)):
                print(f"[{idx}/{len(instances)}] 采集 {instance_name} ({instance_id})...")

            all_data[instance_id] = {
                "instance": instance,
                "metrics": {},
                "slow_sql": []
            }

            # 采集性能指标
            for metric_info in DB_METRICS:
                metric_name = metric_info["name"]
                try:
                    metric_data = get_db_metric_data(client, metric_name, instance_id)
                    latest_data = get_latest_db_value(metric_data["data_points"])

                    if latest_data:
                        all_data[instance_id]["metrics"][metric_name] = {
                            "value": latest_data["value"],
                            "timestamp": latest_data["timestamp"]
                        }
                    else:
                        all_data[instance_id]["metrics"][metric_name] = None
                except Exception as e:
                    # 静默处理单个指标获取失败
                    all_data[instance_id]["metrics"][metric_name] = None

            # 采集慢SQL
            if collect_slow_sql:
                try:
                    all_data[instance_id]["slow_sql"] = get_slow_sql_logs(client, instance_id)
                except Exception as e:
                    # 静默处理慢SQL获取失败
                    all_data[instance_id]["slow_sql"] = []

            if all_data[instance_id]["metrics"]:
                success_count += 1

        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if print_progress:
            print(f"[{dt_str}] 数据库采集完成: {success_count}/{len(instances)} 个实例有数据")

        return all_data

    except Exception as e:
        print(f"采集数据库数据失败: {e}")
        import traceback
        traceback.print_exc()
        return {}


def main():
    """单独调用此模块的测试入口"""
    print("测试获取数据库实例列表...")
    instances = get_db_instances()
    print(f"共 {len(instances)} 个实例")

    if instances:
        print(f"\n前3个实例:")
        for ins in instances[:3]:
            print(f"  - {ins['instance_name']} ({ins['instance_id']})")

    print("\n测试采集一个实例的监控数据...")
    if instances:
        data = collect_all_db_metrics(limit=1)
        print(f"采集结果: {json.dumps(data, indent=2, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
