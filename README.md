# tce-monitoring

腾讯云专有云（TCE）**CVM 云主机** 与 **MariaDB/TDSQL 数据库** 的监控方案：两个轻量级 [Prometheus](https://prometheus.io) Exporter，配套 [Grafana](https://grafana.com) 仪表盘与告警规则，`docker compose up -d` 一键拉起全栈。

- 纯 Python、核心 exporter **零第三方依赖**（仅标准库）
- 配置全部走环境变量，不硬编码任何云平台域名或凭证
- 内置精简版 `tcecloud` SDK（原始 SDK 的 `common/cvm/monitor/mariadb` 四个模块，Apache-2.0）

## 架构

```
腾讯云 CVM / Monitor API ──► cvm_exporter :8000 ──┐
                                                    ├─► Prometheus :9090 ──► Grafana :9091
腾讯云 MariaDB API ────────► db_exporter :8001 ────┘
```

## 目录结构

```
tce-monitoring/
├── cvm_exporter/        # CVM 指标 Prometheus Exporter
├── db_exporter/         # MariaDB/TDSQL 指标 Prometheus Exporter
├── tcecloud/            # 内置精简版腾讯云专有云 SDK（Apache-2.0）
├── tools/               # 查询/报告/回填等辅助脚本
├── dashboards/          # Grafana 仪表盘（cvm / mariadb / slow-sql）
├── prometheus/          # Prometheus 配置与告警规则
├── grafana/             # Grafana 数据源与仪表盘自动装载配置
├── docs/                # 指标命名规范 / 历史数据回填指南
├── docker-compose.yml   # 一键起全栈
├── Dockerfile           # exporter 镜像
└── .env.example         # 环境变量模板
```

## 快速开始

### 方式一：Docker Compose（推荐）

```bash
cd tce-monitoring
cp .env.example .env          # 编辑 .env，填入凭证与云平台端点
docker compose up -d
```

启动后：

| 组件 | 地址 |
|---|---|
| Prometheus | http://localhost:9090 |
| Grafana（默认 admin / 密码见 .env） | http://localhost:9091 |
| CVM Exporter | http://localhost:8000/metrics |
| DB Exporter | http://localhost:8001/metrics |

Grafana 会通过 `grafana/provisioning` 自动创建名为 **Prometheus** 的数据源，并加载 `dashboards/` 里的三块仪表盘到 **TCE** 文件夹。

### 方式二：本地运行（不依赖 Docker）

```bash
cd tce-monitoring
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .               # 安装 tce-cvm-exporter / tce-db-exporter 命令

export TCE_SECRET_ID="..." TCE_SECRET_KEY="..."
export TCE_CVM_ENDPOINT="cvm.api3.example.com"
export TCE_MONITOR_ENDPOINT="monitor.api3.example.com"
export TCE_MARIADB_ENDPOINT="mariadb.api3.example.com"
export TCE_REGION="sh"

./scripts/start-exporters.sh   # 或分别手动启动两个 exporter
```

然后用官方 [Prometheus](https://prometheus.io/download/) 加载 `prometheus/prometheus.yml`。

## 配置

所有配置从环境变量读取；旧变量名 `TCE_OPERATIONS_PRIVATE_CLOUD_MONITOR_API_KEY` / `TCE_OPERATIONS_PRIVATE_CLOUD_MONITOR_API_SECRECT` 仍兼容。

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `TCE_SECRET_ID` | ✅ | — | 云平台 SecretId |
| `TCE_SECRET_KEY` | ✅ | — | 云平台 SecretKey |
| `TCE_CVM_ENDPOINT` | ✅ | — | CVM API 端点 |
| `TCE_MONITOR_ENDPOINT` | ✅ | — | Monitor API 端点 |
| `TCE_MARIADB_ENDPOINT` | ✅ | — | MariaDB API 端点 |
| `TCE_REGION` | ✅ | — | 地域（如 `sh`） |
| `TCE_SCRAPE_INTERVAL` | — | `60` | 采集间隔（秒） |
| `TCE_INSTANCES_REFRESH_INTERVAL` | — | `7200` | 实例列表刷新间隔（秒） |
| `TCE_CVM_EXPORTER_PORT` | — | `8000` | CVM exporter 端口 |
| `TCE_DB_EXPORTER_PORT` | — | `8001` | DB exporter 端口 |
| `TCE_SLOW_SQL_LIMIT` | — | `100` | 每次获取慢 SQL 数量 |
| `TCE_SLOW_SQL_REFRESH_INTERVAL` | — | `300` | 慢 SQL 刷新间隔（秒） |

> 端点命名通常为 `${模块}.api3.${域}` 的形式，请以你的 TCE 环境实际提供的地址为准。

## 使用方法

### Exporter 命令行

```bash
tce-cvm-exporter list                # 列出所有 CVM 实例
tce-cvm-exporter collect -o out.json # 采集一次并保存
tce-cvm-exporter server --port 8000  # 启动 HTTP 服务
tce-cvm-exporter server --test       # 测试模式（仅前 10 个实例）

tce-db-exporter list                 # 列出所有数据库实例
tce-db-exporter server --port 8001
tce-db-exporter backup -i tdsql-xxx        # 查询单实例冷备
tce-db-exporter backup -i tdsql-xxx -t 1   # binlog
```

### HTTP 端点

| Exporter | 端点 | 说明 |
|---|---|---|
| CVM | `/metrics` `/instances` `/health` `/refresh` | Prometheus 指标 / 实例 JSON / 健康检查 / 手动刷新 |
| DB | `/metrics` `/instances` `/slow_sql` `/health` `/refresh` | 同上，另有慢 SQL JSON |

### 工具脚本（`tools/`）

```bash
pip install -e ".[tools]"           # 工具脚本需要 requests

python tools/list_instances.py                        # 列出 CVM 实例
python tools/get_instance_metrics.py --instance ins-xxx
python tools/get_db_instances.py
python tools/get_db_slow_sql.py
python tools/query_prometheus.py --instance ins-xxx   # 查询 Prometheus
python tools/generate_reports.py                      # 生成实例监控报告到 instance_reports/
python tools/grafana/setup_grafana.py                 # 向已有 Grafana 导入数据源+仪表盘

# 历史数据回填（详见 docs/backfill.md）
pip install -e ".[remote-write]"
python tools/export_to_openmetrics.py --hours 72 --output /tmp/x.prom
python tools/prom_remote_write.py --prometheus-url http://localhost:9090 --hours 48
```

## 仪表盘与告警

- `dashboards/cvm.json` — CVM 资源（CPU/内存/网络 + Exporter 自监控）
- `dashboards/mariadb.json` — MariaDB/TDSQL 性能指标
- `dashboards/mariadb-slow-sql.json` — 慢 SQL 概览
- `prometheus/alerts.yml` — exporter 存活/采集超时、CVM CPU/内存/磁盘、DB CPU 等告警规则

## 历史数据回填

需要给 Prometheus 补录历史监控数据时，见 [`docs/backfill.md`](docs/backfill.md)。

## 第三方说明

`tcecloud/` 目录是从腾讯云专有云 Python SDK 中抽取的精简子集（仅 `common`、`cvm/v20170312`、`monitor/v20170312`、`mariadb/v20170312`），版权与许可见 [`tcecloud/LICENSE`](tcecloud/LICENSE)，与本项目同为 Apache License 2.0。

## 许可证

[Apache License 2.0](LICENSE)