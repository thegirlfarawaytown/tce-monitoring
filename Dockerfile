# 运行两个 exporter 的精简镜像；核心零第三方依赖，启动极快。
FROM python:3.12-slim

WORKDIR /app

# 复制整个仓库（含内置 tcecloud SDK、两个 exporter 包）
COPY . /app

# 安装核心（不含 tools 依赖）
RUN pip install --no-cache-dir .

EXPOSE 8000 8001

CMD ["tce-cvm-exporter", "server"]