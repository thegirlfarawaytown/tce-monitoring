# -*- coding: utf8 -*-
"""
API 模块 - 封装对腾讯云 API 的调用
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
    CVM_ENDPOINT,
    MONITOR_ENDPOINT,
    REGION,
    METRICS
)

# 全局缓存
_instances_cache: List[Dict] = []
_instances_last_refresh: float = 0
_instances_cache_lock = None  # 需要时再初始化
# 缓存每个实例的每个指标的所有数据点
# 结构: {instance_id: {metric_name: {timestamp_ms: value}}}
_metrics_cache: Dict[str, Dict[str, Dict[int, Any]]] = {}
# 记录已见过的时间戳，避免重复



def get_cvm_client():
    """获取 CVM 客户端"""
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    httpProfile = HttpProfile()
    httpProfile.endpoint = CVM_ENDPOINT
    clientProfile = ClientProfile()
    clientProfile.httpProfile = httpProfile
    from tcecloud.cvm.v20170312 import cvm_client
    return cvm_client.CvmClient(cred, REGION, clientProfile)


def get_monitor_client():
    """获取监控客户端"""
    cred = credential.Credential(SECRET_ID, SECRET_KEY)
    httpProfile = HttpProfile()
    httpProfile.endpoint = MONITOR_ENDPOINT
    clientProfile = ClientProfile()
    clientProfile.httpProfile = httpProfile
    from tcecloud.monitor.v20170312 import monitor_client
    return monitor_client.MonitorClient(cred, REGION, clientProfile)


def fetch_all_instances() -> List[Dict]:
    """从 API 获取所有 CVM 实例"""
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

            # 兼容两种响应格式：直接返回或包装在 Response 中
            if "Response" in result:
                response = result.get("Response", {})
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

        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{dt_str}] 从 API 获取到 {len(instances)} 个实例")
        return instances

    except Exception as e:
        print(f"获取实例列表失败: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_cvm_instances(force_refresh: bool = False, refresh_interval: int = 7200) -> List[Dict]:
    """获取 CVM 实例列表（带缓存）"""
    global _instances_cache, _instances_last_refresh

    current_time = time.time()
    need_refresh = force_refresh or not _instances_cache or (current_time - _instances_last_refresh) > refresh_interval

    if need_refresh:
        _instances_cache = fetch_all_instances()
        _instances_last_refresh = current_time

    return _instances_cache.copy()


def get_metric_data(client, metric_name: str, instance_id: str, period: int = 300) -> Dict:
    """获取单个指标数据 - 查询更长时间窗口以确保不丢失数据点"""
    from tcecloud.monitor.v20170312 import models
    now = datetime.now()
    end_time = now.strftime("%Y-%m-%dT%H:%M:%S+08:00")
    # 查询最近30分钟的数据，而不是仅5分钟，确保能拿到所有可用数据点
    start_time = (now - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S+08:00")

    req = models.GetMonitorDataRequest()
    params = {
        "Namespace": "qce/cvm",
        "MetricName": metric_name,
        "StartTime": start_time,
        "EndTime": end_time,
        "Period": period,
        "Dimensions": [{"unInstanceId": instance_id}],
        "Version": "2017-03-12"
    }
    req.from_json_string(json.dumps(params))
    resp = client.GetMonitorData(req)
    result = json.loads(resp.to_json_string())

    # 兼容两种响应格式
    if "Response" in result:
        data = result["Response"]
    else:
        data = result

    return {
        "data_points": data.get("DataPoints", []),
        "start_time": data.get("StartTime", start_time),
        "period": data.get("Period", period)
    }


def get_all_values(data_points: List, start_time: str, period: int) -> List[Dict]:
    """
    从数据点中获取所有有效值及其时间戳

    Args:
        data_points: API返回的数据点
        start_time: API返回的StartTime (ISO格式)
        period: 统计周期(秒)

    Returns:
        [{"value": float, "timestamp": int}, ...]
        timestamp 是毫秒级 Unix 时间戳
    """
    if not data_points:
        return []

    points = data_points[0].get("Points", [])
    if not points:
        return []

    # 解析 start_time
    try:
        if '+' in start_time:
            start_time = start_time.split('+')[0]
        dt = datetime.fromisoformat(start_time.replace('T', ' '))
        start_timestamp = int(dt.timestamp())
    except Exception:
        start_timestamp = int(datetime.now().timestamp())

    result = []
    for i, p in enumerate(points):
        if p is not None:
            point_timestamp = start_timestamp + i * period
            result.append({
                "value": p,
                "timestamp": point_timestamp * 1000
            })
    return result


def get_latest_value(data_points: List, start_time: str, period: int) -> Optional[Dict]:
    """
    从数据点中获取最新的有效值及其时间戳

    Args:
        data_points: API返回的数据点
        start_time: API返回的StartTime (ISO格式)
        period: 统计周期(秒)

    Returns:
        {"value": float, "timestamp": int} 或 None
        timestamp 是毫秒级 Unix 时间戳
    """
    all_vals = get_all_values(data_points, start_time, period)
    if all_vals:
        return all_vals[-1]
    return None


def collect_all_metrics(limit: int = None, print_progress: bool = True) -> Dict[str, Dict]:
    """
    采集所有实例的所有指标 - 查询更长的时间窗口确保不丢失5分钟数据点

    Args:
        limit: 限制采集的实例数量（用于测试）
        print_progress: 是否打印进度
    """
    dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if print_progress:
        print(f"[{dt_str}] 开始采集监控数据...")

    try:
        client = get_monitor_client()
        instances = get_cvm_instances()

        if limit:
            instances = instances[:limit]
            if print_progress:
                print(f"限制采集前 {len(instances)} 个实例")

        all_data = {}
        success_count = 0

        for idx, instance in enumerate(instances, 1):
            instance_id = instance["instance_id"]
            instance_name = instance["instance_name"]

            if print_progress and (idx % 50 == 0 or idx == 1 or idx == len(instances)):
                print(f"[{idx}/{len(instances)}] 采集 {instance_name} ({instance_id})...")

            # 初始化实例的缓存结构 - 缓存最近看到的数据点
            if instance_id not in _metrics_cache:
                _metrics_cache[instance_id] = {}

            all_data[instance_id] = {
                "instance": instance,
                "metrics": {}
            }

            for metric_info in METRICS:
                metric_name = metric_info["name"]

                try:
                    metric_data = get_metric_data(client, metric_name, instance_id)
                    all_values = get_all_values(
                        metric_data["data_points"],
                        metric_data["start_time"],
                        metric_data["period"]
                    )

                    # 更新缓存 - 存储所有获取到的数据点
                    metric_cache = _metrics_cache[instance_id].setdefault(metric_name, {})
                    for val in all_values:
                        ts = val["timestamp"]
                        if ts not in metric_cache:
                            value = val["value"]
                            if metric_name == "mem_used" and value is not None:
                                value = value * 1024 * 1024
                            metric_cache[ts] = value

                    # 返回所有缓存的数据点给 Prometheus，确保连续性
                    if metric_cache:
                        sorted_ts = sorted(metric_cache.keys())
                        all_points = []
                        for ts in sorted_ts:
                            all_points.append({
                                "value": metric_cache[ts],
                                "timestamp": ts
                            })
                        all_data[instance_id]["metrics"][metric_name] = all_points
                    else:
                        all_data[instance_id]["metrics"][metric_name] = None
                except Exception as e:
                    # 如果出错，返回所有缓存的数据点
                    metric_cache = _metrics_cache[instance_id].get(metric_name, {})
                    if metric_cache:
                        sorted_ts = sorted(metric_cache.keys())
                        all_points = []
                        for ts in sorted_ts:
                            all_points.append({
                                "value": metric_cache[ts],
                                "timestamp": ts
                            })
                        all_data[instance_id]["metrics"][metric_name] = all_points
                    else:
                        all_data[instance_id]["metrics"][metric_name] = None

            if all_data[instance_id]["metrics"]:
                success_count += 1

        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if print_progress:
            print(f"[{dt_str}] 采集完成: {success_count}/{len(instances)} 个实例有数据")

        return all_data

    except Exception as e:
        print(f"采集数据失败: {e}")
        import traceback
        traceback.print_exc()
        return {}


def main():
    """单独调用此模块的测试入口"""
    print("测试获取实例列表...")
    instances = get_cvm_instances()
    print(f"共 {len(instances)} 个实例")

    if instances:
        print(f"\n前3个实例:")
        for ins in instances[:3]:
            print(f"  - {ins['instance_name']} ({ins['instance_id']})")

    print("\n测试采集一个实例的监控数据...")
    if instances:
        data = collect_all_metrics(limit=1)
        print(f"采集结果: {json.dumps(data, indent=2, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
