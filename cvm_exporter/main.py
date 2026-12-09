#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
CVM Prometheus Exporter 主入口
"""
import argparse
import json

from cvm_exporter import MetricsServer
from cvm_exporter.config import (
    DEFAULT_PORT,
    DEFAULT_SCRAPE_INTERVAL,
    ensure_configured,
)
from cvm_exporter.api import get_cvm_instances, collect_all_metrics


def list_instances(force_refresh: bool = False):
    """列出所有实例"""
    print("获取实例列表...")
    instances = get_cvm_instances(force_refresh=force_refresh)
    print(f"\n共 {len(instances)} 个实例:\n")
    print(json.dumps(instances, indent=2, ensure_ascii=False))


def collect_once(limit: int = None, output_file: str = None):
    """采集一次数据"""
    print(f"开始采集监控数据{' (限制前{limit}个实例)' if limit else ''}...")
    data = collect_all_metrics(limit=limit)
    print(f"\n采集完成，共 {len(data)} 个实例")

    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\n数据已保存到: {output_file}")
    else:
        print("\n数据预览 (前1个实例):")
        if data:
            first_key = next(iter(data.keys()))
            print(json.dumps(data[first_key], indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="CVM Prometheus Exporter")
    subparsers = parser.add_subparsers(title="子命令", dest="command")

    # server 子命令
    server_parser = subparsers.add_parser("server", help="启动 HTTP 服务器")
    server_parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="监听端口")
    server_parser.add_argument("--interval", type=int, default=DEFAULT_SCRAPE_INTERVAL, help="采集间隔（秒）")
    server_parser.add_argument("--test", action="store_true", help="测试模式，只采集前10个实例")

    # list 子命令
    list_parser = subparsers.add_parser("list", help="列出所有实例")
    list_parser.add_argument("--force-refresh", action="store_true", help="强制刷新实例列表")

    # collect 子命令
    collect_parser = subparsers.add_parser("collect", help="采集一次监控数据")
    collect_parser.add_argument("--limit", type=int, help="限制采集的实例数量")
    collect_parser.add_argument("--output", "-o", help="输出到 JSON 文件")

    args = parser.parse_args()

    if args.command:
        ensure_configured()

    if args.command == "server":
        initial_limit = 10 if args.test else None
        server = MetricsServer(port=args.port, scrape_interval=args.interval, initial_limit=initial_limit)
        server.start()

    elif args.command == "list":
        list_instances(force_refresh=args.force_refresh)

    elif args.command == "collect":
        collect_once(limit=args.limit, output_file=args.output)

    else:
        # 默认启动服务器
        print("未指定命令，默认启动服务器\n")
        parser.print_help()
        print("\n\n使用示例:")
        print("  python -m cvm_exporter.main server        # 启动服务器")
        print("  python -m cvm_exporter.main server --test # 测试模式")
        print("  python -m cvm_exporter.main list          # 列出实例")
        print("  python -m cvm_exporter.main collect       # 采集一次数据")


if __name__ == "__main__":
    main()