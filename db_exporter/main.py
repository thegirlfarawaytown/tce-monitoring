#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
MariaDB/TDSQL Prometheus Exporter 主入口
"""
import argparse
import json

from db_exporter import DBMetricsServer
from db_exporter.config import (
    DEFAULT_PORT,
    DEFAULT_SCRAPE_INTERVAL,
    ensure_configured,
)
from db_exporter.api import (
    get_db_instances,
    collect_all_db_metrics,
    get_db_backup_files,
    collect_all_db_backups,
)


def list_instances(force_refresh: bool = False):
    """列出所有数据库实例"""
    print("获取数据库实例列表...")
    instances = get_db_instances(force_refresh=force_refresh)
    print(f"\n共 {len(instances)} 个数据库实例:\n")
    print(json.dumps(instances, indent=2, ensure_ascii=False))


def collect_once(limit: int = None, output_file: str = None):
    """采集一次数据库数据"""
    print(f"开始采集数据库监控数据{' (限制前{limit}个实例)' if limit else ''}...")
    data = collect_all_db_metrics(limit=limit)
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


def query_backup(instance_id: str = None, backup_type: int = 2,
                 limit: int = None, output_file: str = None):
    """查询数据库备份文件列表"""
    type_names = {1: "binlog", 2: "冷备", 3: "errlog", 4: "slowlog"}
    type_name = type_names.get(backup_type, f"type={backup_type}")

    if instance_id:
        print(f"查询实例 {instance_id} 的 {type_name} 列表...\n")
        data = get_db_backup_files(instance_id, backup_type)
        print(json.dumps(data, indent=2, ensure_ascii=False))
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"\n数据已保存到: {output_file}")
    else:
        data = collect_all_db_backups(backup_type=backup_type, limit=limit)
        total_files = sum(v["backup"].get("Total", 0) for v in data.values())
        print(f"\n查询完成: 共 {len(data)} 个实例, 累计 {total_files} 个 {type_name} 文件")
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"\n数据已保存到: {output_file}")


def main():
    parser = argparse.ArgumentParser(description="MariaDB/TDSQL Prometheus Exporter")
    subparsers = parser.add_subparsers(title="子命令", dest="command")

    # server 子命令
    server_parser = subparsers.add_parser("server", help="启动 HTTP 服务器")
    server_parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="监听端口 (默认: 8001)")
    server_parser.add_argument("--interval", type=int, default=DEFAULT_SCRAPE_INTERVAL, help="采集间隔（秒）")
    server_parser.add_argument("--test", action="store_true", help="测试模式，只采集前10个实例")

    # list 子命令
    list_parser = subparsers.add_parser("list", help="列出所有数据库实例")
    list_parser.add_argument("--force-refresh", action="store_true", help="强制刷新实例列表")

    # collect 子命令
    collect_parser = subparsers.add_parser("collect", help="采集一次数据库监控数据")
    collect_parser.add_argument("--limit", type=int, help="限制采集的实例数量")
    collect_parser.add_argument("--output", "-o", help="输出到 JSON 文件")

    # backup 子命令
    backup_parser = subparsers.add_parser("backup", help="查询数据库备份/日志文件列表")
    backup_parser.add_argument("--instance", "-i", help="实例ID (不指定则查询所有实例)")
    backup_parser.add_argument("--type", "-t", type=int, default=2,
                               choices=[1, 2, 3, 4],
                               help="类型: 1=binlog, 2=冷备(默认), 3=errlog, 4=slowlog")
    backup_parser.add_argument("--limit", type=int, help="限制查询的实例数量 (仅批量模式)")
    backup_parser.add_argument("--output", "-o", help="输出到 JSON 文件")

    args = parser.parse_args()

    if args.command:
        ensure_configured()

    if args.command == "server":
        initial_limit = 10 if args.test else None
        server = DBMetricsServer(port=args.port, scrape_interval=args.interval, initial_limit=initial_limit)
        server.start()

    elif args.command == "list":
        list_instances(force_refresh=args.force_refresh)

    elif args.command == "collect":
        collect_once(limit=args.limit, output_file=args.output)

    elif args.command == "backup":
        query_backup(instance_id=args.instance, backup_type=args.type,
                     limit=args.limit, output_file=args.output)

    else:
        # 默认启动服务器
        print("未指定命令，默认启动服务器\n")
        parser.print_help()
        print("\n\n使用示例:")
        print("  python -m db_exporter.main server        # 启动服务器")
        print("  python -m db_exporter.main server --test # 测试模式")
        print("  python -m db_exporter.main list          # 列出实例")
        print("  python -m db_exporter.main collect       # 采集一次数据")
        print("  python -m db_exporter.main backup -i tdsql-xxx       # 查询单实例冷备")
        print("  python -m db_exporter.main backup -i tdsql-xxx -t 1  # 查询单实例 binlog")
        print("  python -m db_exporter.main backup --limit 5          # 批量查询前5个实例的冷备")


if __name__ == "__main__":
    main()