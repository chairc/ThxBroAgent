#!/usr/bin/env bash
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

# MinIO 桶初始化(幂等): 创建私有桶并显式关闭匿名访问。
#
# 前提: 已安装 mc(MinIO Client)。若本机没有, 可借用容器内的 mc:
#   docker exec thxbro-minio-1 mc ...
# 或在仓库根目录执行:
#   docker run --rm --network thxbro-network \
#     -e MC_HOST_local="http://minioadmin:minioadmin@minio:9000" \
#     swr.cn-north-4.myhuaweicloud.com/ddn-k8s/quay.io/minio/mc:latest \
#     mb --ignore-existing local/thxbro
#
# 用法:
#   MINIO_ENDPOINT=http://127.0.0.1:9000 \
#   MINIO_ROOT_USER=minioadmin MINIO_ROOT_PASSWORD=minioadmin \
#   MINIO_BUCKET=thxbro ./docker/minio/init-bucket.sh
#
# 说明: API 启动后也会在首次上传时惰性建桶(OSS_AUTO_CREATE_BUCKET=true);
#       本脚本用于部署前显式建桶/校验权限, 两者可重复执行。
set -euo pipefail

MINIO_ENDPOINT="${MINIO_ENDPOINT:-http://127.0.0.1:9000}"
MINIO_ROOT_USER="${MINIO_ROOT_USER:-minioadmin}"
MINIO_ROOT_PASSWORD="${MINIO_ROOT_PASSWORD:-minioadmin}"
MINIO_BUCKET="${MINIO_BUCKET:-thxbro}"
MC_ALIAS="${MC_ALIAS:-thxbro}"

if ! command -v mc >/dev/null 2>&1; then
    echo "[ERROR] 未找到 mc, 请先安装 MinIO Client 或使用容器内 mc" >&2
    exit 1
fi

echo "[1/3] 配置 mc alias: ${MC_ALIAS} -> ${MINIO_ENDPOINT}"
mc alias set "${MC_ALIAS}" "${MINIO_ENDPOINT}" "${MINIO_ROOT_USER}" "${MINIO_ROOT_PASSWORD}" >/dev/null

echo "[2/3] 创建桶(已存在则跳过): ${MINIO_BUCKET}"
mc mb --ignore-existing "${MC_ALIAS}/${MINIO_BUCKET}" >/dev/null

echo "[3/3] 关闭匿名访问(私有桶): ${MINIO_BUCKET}"
# 新版 mc 使用 anonymous, 旧版使用 policy; 两者都兼容
mc anonymous set none "${MC_ALIAS}/${MINIO_BUCKET}" >/dev/null 2>&1 \
    || mc policy set none "${MC_ALIAS}/${MINIO_BUCKET}" >/dev/null

echo "[OK] MinIO 桶已就绪: ${MINIO_ENDPOINT}/${MINIO_BUCKET} (private)"
