#!/bin/bash
set -e

# 本地开发启动前执行迁移(与run.sh一致;容器部署由api-migrate统一执行)
alembic upgrade head

exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --timeout-graceful-shutdown 0