#!/bin/sh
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

# PgBouncer入口脚本: 从环境变量生成配置文件并以非root用户启动PgBouncer
# 环境变量:
#   DB_HOST, DB_USER, DB_PASSWORD, DB_NAME — PostgreSQL连接信息
#   POOL_MODE — 连接池模式(默认transaction)
#   MAX_CLIENT_CONN — 客户端最大连接数(默认2000)
#   DEFAULT_POOL_SIZE — 后端连接池大小(默认50)
#   RESERVE_POOL_SIZE — 预留连接数(默认20)
#   RESERVE_POOL_TIMEOUT — 预留连接超时(默认3)
#   AUTH_TYPE — 认证方式(默认plain)

: "${DB_HOST:=postgres}"
: "${DB_USER:=postgres}"
: "${DB_PASSWORD:=postgres}"
: "${DB_NAME:=tbdatabase}"
: "${POOL_MODE:=transaction}"
: "${MAX_CLIENT_CONN:=2000}"
: "${DEFAULT_POOL_SIZE:=50}"
: "${RESERVE_POOL_SIZE:=20}"
: "${RESERVE_POOL_TIMEOUT:=3}"
: "${AUTH_TYPE:=plain}"

# 1.生成userlist.txt(PgBouncer认证文件) — 以root身份生成,设置postgres用户可读
echo "\"${DB_USER}\" \"${DB_PASSWORD}\"" > /etc/pgbouncer/userlist.txt
chown postgres:postgres /etc/pgbouncer/userlist.txt
echo "[entrypoint] userlist.txt generated for user: ${DB_USER}"

# 2.从模板生成pgbouncer.ini(替换环境变量)
envsubst < /etc/pgbouncer/pgbouncer.ini.tmpl > /etc/pgbouncer/pgbouncer.ini
chown postgres:postgres /etc/pgbouncer/pgbouncer.ini
echo "[entrypoint] pgbouncer.ini generated (pool_mode=${POOL_MODE}, pool_size=${DEFAULT_POOL_SIZE})"

# 3.以postgres用户启动PgBouncer(PgBouncer不允许root运行)
exec su-exec postgres pgbouncer /etc/pgbouncer/pgbouncer.ini
