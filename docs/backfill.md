# 历史数据回填指南

当需要给 Prometheus 补录过去一段时间（不中断的新旧切换、补录缺失）时，本项目提供两条路径：

- **离线导入**：`tools/export_to_openmetrics.py` 把云平台历史指标导出为 OpenMetrics 文本，再用 `promtool` 生成 TSDB 块，停 Prometheus 后放入数据目录。
- **在线写入**：`tools/prom_remote_write.py` 走 Prometheus 的 Remote Write 协议，把历史数据直接写进运行中的 Prometheus。

两条路径都只依赖云平台监控 API 的历史查询能力，按 5 分钟粒度回填。下面以离线导入为主示例。

## 准备

先安装依赖并确保凭证有效：

```bash
pip install -e ".[tools]"          # requests（离线导入路径需要）
pip install -e ".[remote-write]"   # requests + python-snappy + protobuf（在线写入路径需要）

export TCE_SECRET_ID="..."; export TCE_SECRET_KEY="..."
export TCE_CVM_ENDPOINT="cvm.api3.example.com"
export TCE_MONITOR_ENDPOINT="monitor.api3.example.com"
export TCE_REGION="sh"
```

---

## 方式一：离线导入（export_to_openmetrics + promtool）

### 1. 导出历史数据

```bash
python tools/export_to_openmetrics.py --hours=72 --output=/tmp/backfill/metrics.prom
```

- `--hours`：导出过去 N 小时（默认值见脚本）。
- `--instance`：可选，只导出单个实例。
- `--output`：输出文件路径。

### 2. 用 promtool 生成 TSDB 块

```bash
rm -rf /tmp/backfill/blocks && mkdir -p /tmp/backfill/blocks

promtool tsdb create-blocks-from openmetrics \
  /tmp/backfill/metrics.prom \
  /tmp/backfill/blocks
```

> 本仓库附带的 `promtool` 来自 Prometheus 官方发行版；亦可用 Docker：
> `docker run --rm -v /tmp/backfill:/data -v /tmp/backfill/blocks:/out prom/prometheus:latest tsdb create-blocks-from openmetrics /data/metrics.prom /out`

### 3. 导入块

```bash
# 停止 Prometheus
systemctl stop prometheus   # 或 docker compose stop prometheus

# 把生成的块目录放入 Prometheus 的数据目录
cp -r /tmp/backfill/blocks/* /var/lib/prometheus/

# 重启
systemctl start prometheus
```

---

## 方式二：在线写入（Remote Write）

```bash
python tools/prom_remote_write.py \
  --prometheus-url http://localhost:9090 \
  --hours 48
```

参数以脚本 `argparse` 为准，常见的有实例、时间范围、目标 Prometheus 地址等。

---

## 注意事项

- **不要在有实时 metric 的时间段重复导入旧数据**，相同时间戳的样本以写入顺序为准，可能覆盖实时数据。
- 云平台监控数据通常为 5 分钟粒度，回填粒度不由本工具决定。
- 大量实例时注意控制 API 调用频率，避免触发云平台限流。