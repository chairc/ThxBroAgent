#!/bin/bash
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

set -e

# T4.1: prometheus-client多进程模式共享目录(每worker写mmap文件,/metrics端点聚合读取)
export PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus_multiproc
rm -rf "$PROMETHEUS_MULTIPROC_DIR" && mkdir -p "$PROMETHEUS_MULTIPROC_DIR"

# 数据库迁移由Compose的api-migrate服务在API启动前统一执行(幂等),
# 多副本API进程不再重复迁移;独立运行镜像时可设置 RUN_DB_MIGRATION_ON_STARTUP=true。

# 启用uvicorn运行服务（使用exec让uvicorn成为主进程）
# Phase 4.5: 多worker(task_registry已Redis化,支持跨进程共享)
# - workers=2: 注意沙箱预热池按worker独立维护, 常驻沙箱数=副本数×workers×SANDBOX_POOL_MIN_SIZE
#   (2026-10-15事故: 3副本×4worker×min5理论60个Chromium压垮VM致会话无响应, 2×3×1=6为12G VM安全水位)
# - timeout-graceful-shutdown=30: 优雅关闭(SSE流不截断)
# - limit-concurrency=2000: 最大并发连接上限
# - backlog=2048: 等待连接队列
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
  --workers 2 \
  --timeout-graceful-shutdown 30 \
  --limit-concurrency 2000 \
  --backlog 2048