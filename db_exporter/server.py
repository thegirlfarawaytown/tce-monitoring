# -*- coding: utf8 -*-
"""
数据库HTTP服务器模块 - 提供监控端点
"""
import json
import time
import threading
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse
from typing import Dict, Any

from .config import DEFAULT_PORT, DEFAULT_SCRAPE_INTERVAL, INSTANCES_REFRESH_INTERVAL
from .api import get_db_instances, collect_all_db_metrics
from .metrics import generate_prometheus_metrics, extract_db_instances_list, generate_slow_sql_json


class DBMetricsHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器"""
    metrics_data = ""
    instances_data = "[]"
    slow_sql_data = "[]"

    def do_GET(self):
        """处理 GET 请求"""
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path

        try:
            if path == '/metrics':
                self.send_response(200)
                self.send_header('Content-type', 'text/plain; charset=utf-8')
                self.end_headers()
                self.wfile.write(self.metrics_data.encode('utf-8'))

            elif path == '/health':
                self.send_response(200)
                self.send_header('Content-type', 'text/plain')
                self.end_headers()
                self.wfile.write(b'OK')

            elif path == '/instances':
                self.send_response(200)
                self.send_header('Content-type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(self.instances_data.encode('utf-8'))

            elif path == '/slow_sql':
                self.send_response(200)
                self.send_header('Content-type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(self.slow_sql_data.encode('utf-8'))

            elif path == '/refresh':
                # 手动触发实例列表刷新
                instances = get_db_instances(force_refresh=True)
                self.send_response(200)
                self.send_header('Content-type', 'application/json; charset=utf-8')
                self.end_headers()
                resp = json.dumps({
                    "success": True,
                    "message": "数据库实例列表已刷新",
                    "instance_count": len(instances)
                }, indent=2, ensure_ascii=False)
                self.wfile.write(resp.encode('utf-8'))

            elif path == '/':
                self.send_response(200)
                self.send_header('Content-type', 'text/html; charset=utf-8')
                self.end_headers()
                html = """
                <html>
                <head><title>MariaDB/TDSQL Exporter</title></head>
                <body>
                    <h1>MariaDB/TDSQL Prometheus Exporter</h1>
                    <ul>
                        <li><a href="/metrics">/metrics</a> - Prometheus 指标</li>
                        <li><a href="/instances">/instances</a> - 数据库实例列表(JSON)</li>
                        <li><a href="/slow_sql">/slow_sql</a> - 慢SQL日志(JSON)</li>
                        <li><a href="/refresh">/refresh</a> - 手动刷新实例列表</li>
                        <li><a href="/health">/health</a> - 健康检查</li>
                    </ul>
                </body>
                </html>
                """
                self.wfile.write(html.encode('utf-8'))

            else:
                self.send_response(404)
                self.end_headers()

        except BrokenPipeError:
            # 客户端提前断开连接，忽略
            pass

    def log_message(self, format, *args):
        """日志记录"""
        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{dt_str}] {format % args}")


class DBMetricsServer:
    """数据库指标服务器"""

    def __init__(self, port: int = DEFAULT_PORT, scrape_interval: int = DEFAULT_SCRAPE_INTERVAL,
                 initial_limit: int = None):
        """
        初始化服务器

        Args:
            port: 监听端口
            scrape_interval: 采集间隔（秒）
            initial_limit: 初始采集的实例数量（用于测试）
        """
        self.port = port
        self.scrape_interval = scrape_interval
        self.initial_limit = initial_limit
        self.metrics_data = ""
        self.instances_data = "[]"
        self.slow_sql_data = "[]"
        self.server = None
        # 自监控数据
        self.self_monitor = {
            "scrape_success": 0,
            "scrape_failures": 0,
            "scrape_duration": 0,
            "instances_count": 0,
            "last_scrape_timestamp": 0
        }

    def update_metrics(self, data: Dict[str, Dict]):
        """更新指标数据"""
        self.metrics_data = generate_prometheus_metrics(data, self.self_monitor)
        self.instances_data = extract_db_instances_list(data)
        self.slow_sql_data = generate_slow_sql_json(data)

    def start(self):
        """启动服务器"""
        print("=" * 60)
        print("MariaDB/TDSQL Prometheus Exporter")
        print("=" * 60)
        print("开始获取数据库实例列表...")

        # 先获取实例列表
        instances = get_db_instances()
        print(f"获取到 {len(instances)} 个数据库实例")

        # 初始化实例数据
        initial_data = {}
        for instance in instances:
            instance_id = instance["instance_id"]
            initial_data[instance_id] = {
                "instance": instance,
                "metrics": {},
                "slow_sql": []
            }

        # 更新实例数据
        self.instances_data = extract_db_instances_list(initial_data)
        DBMetricsHandler.instances_data = self.instances_data

        self.server = HTTPServer(('0.0.0.0', self.port), DBMetricsHandler)
        DBMetricsHandler.metrics_data = self.metrics_data
        DBMetricsHandler.slow_sql_data = self.slow_sql_data

        # 定期更新指标的线程
        def update_loop():
            # 第一次先采集监控数据
            print("\n开始第一次数据库监控数据采集...")
            try:
                start_time = time.time()
                data = collect_all_db_metrics(limit=self.initial_limit, collect_slow_sql=False)
                duration = time.time() - start_time

                # 更新自监控数据
                self.self_monitor["scrape_success"] += 1
                self.self_monitor["scrape_duration"] = duration
                self.self_monitor["instances_count"] = len(data)
                self.self_monitor["last_scrape_timestamp"] = int(time.time())

                self.update_metrics(data)
                DBMetricsHandler.metrics_data = self.metrics_data
                DBMetricsHandler.instances_data = self.instances_data
                DBMetricsHandler.slow_sql_data = self.slow_sql_data
                print(f"第一次数据库监控采集完成，共 {len(data)} 个实例，耗时 {duration:.2f}秒")
            except Exception as e:
                self.self_monitor["scrape_failures"] += 1
                print(f"第一次数据库监控采集失败: {e}")
                import traceback
                traceback.print_exc()

            while True:
                try:
                    start_time = time.time()
                    data = collect_all_db_metrics(limit=self.initial_limit, collect_slow_sql=False)
                    duration = time.time() - start_time

                    # 更新自监控数据
                    self.self_monitor["scrape_success"] += 1
                    self.self_monitor["scrape_duration"] = duration
                    self.self_monitor["instances_count"] = len(data)
                    self.self_monitor["last_scrape_timestamp"] = int(time.time())

                    self.update_metrics(data)
                    DBMetricsHandler.metrics_data = self.metrics_data
                    DBMetricsHandler.instances_data = self.instances_data
                    DBMetricsHandler.slow_sql_data = self.slow_sql_data
                except Exception as e:
                    self.self_monitor["scrape_failures"] += 1
                    print(f"采集数据库数据失败: {e}")

                time.sleep(self.scrape_interval)

        thread = threading.Thread(target=update_loop, daemon=True)
        thread.start()

        print(f"\n服务器启动在 http://0.0.0.0:{self.port}")
        print(f"指标端点: http://localhost:{self.port}/metrics")
        print(f"实例列表: http://localhost:{self.port}/instances")
        print(f"慢SQL日志: http://localhost:{self.port}/slow_sql")
        print(f"手动刷新: http://localhost:{self.port}/refresh")
        print(f"健康检查: http://localhost:{self.port}/health")
        print(f"实例列表刷新间隔: {INSTANCES_REFRESH_INTERVAL} 秒 ({INSTANCES_REFRESH_INTERVAL/3600} 小时)")
        print(f"采集间隔: {self.scrape_interval} 秒")
        print("=" * 60)
        print("数据库实例列表已就绪！监控数据正在后台采集中...")
        print("=" * 60)

        try:
            self.server.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器停止")
            self.server.shutdown()


def main():
    """单独调用此模块的测试入口"""
    import argparse
    parser = argparse.ArgumentParser(description="MariaDB/TDSQL Exporter Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="监听端口")
    parser.add_argument("--interval", type=int, default=DEFAULT_SCRAPE_INTERVAL, help="采集间隔")
    parser.add_argument("--test", action="store_true", help="测试模式，只采集前10个实例")
    args = parser.parse_args()

    initial_limit = 10 if args.test else None
    server = DBMetricsServer(port=args.port, scrape_interval=args.interval, initial_limit=initial_limit)
    server.start()


if __name__ == "__main__":
    main()
