#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""向已有 Grafana 实例批量创建 Prometheus 数据源并导入仪表盘。

默认连接 http://localhost:9091，凭据 admin/admin，可用环境变量覆盖：
  GRAFANA_URL / GRAFANA_USER / GRAFANA_PASSWORD / GRAFANA_DASHBOARDS_DIR / GRAFANA_PROMETHEUS_URL
"""
import os
import json

import requests

GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:9091").rstrip("/")
GRAFANA_USER = os.getenv("GRAFANA_USER", "admin")
GRAFANA_PASSWORD = os.getenv("GRAFANA_PASSWORD", "admin")
DASHBOARDS_DIR = os.getenv(
    "GRAFANA_DASHBOARDS_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboards"),
)

DASHBOARDS = [
    ("cvm.json", "CVM 监控"),
    ("mariadb.json", "MariaDB 监控"),
    ("mariadb-slow-sql.json", "MariaDB 慢 SQL 监控"),
]

AUTH = (GRAFANA_USER, GRAFANA_PASSWORD)
PROMETHEUS_URL = os.getenv("GRAFANA_PROMETHEUS_URL", "http://prometheus:9090")


def create_prometheus_datasource(timeout=5):
    """创建（或复用）名为 Prometheus 的默认数据源。"""
    datasource = {
        "name": "Prometheus",
        "type": "prometheus",
        "url": PROMETHEUS_URL,
        "access": "proxy",
        "isDefault": True,
        "editable": True,
    }
    api = f"{GRAFANA_URL}/api/datasources"
    try:
        resp = requests.post(api, auth=AUTH, json=datasource, timeout=timeout)
    except requests.RequestException as exc:
        print(f"  无法连接 Grafana: {exc}")
        return None

    if resp.status_code in (200, 201):
        data = resp.json()
        return (data.get("datasource") or data).get("uid")

    if resp.status_code == 409:
        try:
            for item in requests.get(api, auth=AUTH, timeout=timeout).json():
                if item.get("type") == "prometheus" and item.get("name") == "Prometheus":
                    return item.get("uid")
        except Exception:
            pass

    print(f"  创建数据源失败: HTTP {resp.status_code} {resp.text[:200]}")
    return None


def import_dashboard(path):
    """导入单个仪表盘 JSON，覆盖同名仪表盘。"""
    with open(path, "r", encoding="utf-8") as f:
        dashboard = json.load(f)

    payload = {"dashboard": dashboard, "overwrite": True, "folderId": 0}
    resp = requests.post(
        f"{GRAFANA_URL}/api/dashboards/db", auth=AUTH, json=payload, timeout=15
    )
    if resp.status_code in (200, 201):
        return resp.json().get("uid") or resp.json().get("slug")
    print(f"  导入失败 {os.path.basename(path)}: HTTP {resp.status_code} {resp.text[:200]}")
    return None


def main():
    print(f"Grafana: {GRAFANA_URL}")
    print(f"Prometheus 数据源指向: {PROMETHEUS_URL}")
    print("创建数据源 ...")
    uid = create_prometheus_datasource()
    print(f"数据源 uid: {uid}")
    print(f"导入仪表盘 (目录: {DASHBOARDS_DIR}) ...")
    for fname, label in DASHBOARDS:
        path = os.path.join(DASHBOARDS_DIR, fname)
        if not os.path.exists(path):
            print(f"  - 跳过 {label}: 文件不存在")
            continue
        result = import_dashboard(path)
        print(f"  - {label}: {result}")


if __name__ == "__main__":
    main()