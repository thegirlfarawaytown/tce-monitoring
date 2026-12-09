# Prometheus 指标命名规范

## 概述

本文档定义了本监控项目中 Prometheus 指标的命名规范，以确保一致性、可理解性和可维护性。

## 命名规范

### 基本结构

指标名称应遵循以下格式：
```
[namespace]_[subsystem]_[metric_name]_[unit]
```

其中：
- **namespace**: 命名空间，通常是项目或系统名称
- **subsystem**: 子系统或组件名称
- **metric_name**: 描述指标含义的名称
- **unit**: 单位（可选，详见下方单位规范）

### 本项目的命名空间

| 指标类型 | namespace | subsystem | 示例 |
|---------|-----------|-----------|------|
| CVM 资源 | tce | cvm | tce_cvm_cpu_usage |
| 数据库 | tce | db | tce_db_cpu_usage_rate |
| CVM Exporter 自监控 | cvm | exporter | cvm_exporter_scrape_success_total |
| DB Exporter 自监控 | db | exporter | db_exporter_scrape_duration_seconds |

### 单位规范

**必须添加单位后缀的指标类型：**

| 指标类型 | 单位后缀 | 示例 |
|---------|---------|------|
| 时间（秒） | _seconds | scrape_duration_seconds |
| 时间（毫秒） | _milliseconds | request_duration_milliseconds |
| 时间（微秒） | _microseconds | latency_microseconds |
| 字节数 | _bytes | mem_used_bytes |
| 百分比 | 无（值应为 0-100） | cpu_usage |
| 比率（0-1） | _ratio | memory_utilization_ratio |

**不需要单位后缀的指标：**

- 计数类（counts）
- 总数（total）
- 当前值（current）

### Counter（计数器）类型

- **必须**使用 `_total` 后缀
- 表示单调递增的数值

```yaml
# 示例
cvm_exporter_scrape_success_total
cvm_exporter_scrape_failures_total
http_requests_total
```

### Gauge（仪表盘）类型

- 表示可增可减的当前值
- **不使用** `_total` 后缀

```yaml
# 示例
tce_cvm_cpu_usage
tce_cvm_mem_usage
cvm_exporter_instances_total
```

### Histogram（直方图） 和 Summary（摘要）类型

- 使用 `_bucket` 表示桶
- 使用 `_sum` 表示总和
- 使用 `_count` 表示计数

```yaml
# 示例
http_request_duration_seconds_bucket
http_request_duration_seconds_sum
http_request_duration_seconds_count
```

## 当前指标列表

### CVM Exporter - 业务指标

| 指标名称 | 类型 | 描述 |
|---------|------|------|
| tce_cvm_cpu_usage | gauge | CPU 使用率 |
| tce_cvm_base_cpu_usage | gauge | 基础 CPU 使用率 |
| tce_cvm_cpu_loadavg | gauge | CPU 负载 |
| tce_cvm_mem_used | gauge | 内存使用量（字节） |
| tce_cvm_mem_usage | gauge | 内存使用率 |
| tce_cvm_lan_outtraffic | gauge | 内网出带宽 |
| tce_cvm_wan_outtraffic | gauge | 外网出带宽 |

### CVM Exporter - 自监控指标

| 指标名称 | 类型 | 描述 |
|---------|------|------|
| cvm_exporter_scrape_success_total | counter | 成功采集次数 |
| cvm_exporter_scrape_failures_total | counter | 失败采集次数 |
| cvm_exporter_scrape_duration_seconds | gauge | 采集耗时（秒） |
| cvm_exporter_instances_total | gauge | 监控实例总数 |
| cvm_exporter_last_scrape_timestamp_seconds | gauge | 最后成功采集时间戳 |

### DB Exporter - 业务指标

| 指标名称 | 类型 | 描述 |
|---------|------|------|
| tce_db_cpu_usage_rate | gauge | CPU 使用率 |

### DB Exporter - 自监控指标

| 指标名称 | 类型 | 描述 |
|---------|------|------|
| db_exporter_scrape_success_total | counter | 成功采集次数 |
| db_exporter_scrape_failures_total | counter | 失败采集次数 |
| db_exporter_scrape_duration_seconds | gauge | 采集耗时（秒） |
| db_exporter_instances_total | gauge | 监控实例总数 |
| db_exporter_last_scrape_timestamp_seconds | gauge | 最后成功采集时间戳 |

## 标签规范

标签名称应使用小写字母和下划线，避免驼峰命名法。

```yaml
# 良好示例
instance_id
instance_name
private_ip
zone

# 避免使用
InstanceId
instanceName
```

## 改进建议

### 1. 内存使用量单位统一
当前 `tce_cvm_mem_used` 单位是字节，可以考虑更明确的命名：
```
tce_cvm_mem_used_bytes
```

### 2. 指标名称保持一致性
考虑统一使用 `_usage` 或 `_utilization` 表示使用率，避免混用。

### 3. 增加文档注释
每个指标都应有清晰的 HELP 和 TYPE 注释，这已在当前实现中完成。
