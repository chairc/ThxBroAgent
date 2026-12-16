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

<#
.SYNOPSIS
统一 Docker Compose 入口(本地/生产部署固定命令)
.DESCRIPTION
强制叠加 docker/docker-compose.prod.yml 与根目录 .env。
2026-11-11 事故: 仅用 base 编排重建 nginx 后 3000:80 映射丢失,
用户访问 :3000 连接被拒(ui 容器也未启动, :8000 首页 502)。
prod overlay 是唯一声明 3000 入口与 ui 服务的地方, 不可缺省。
2026-11-12 事故: 重建 ui 后 nginx 仍解析到旧容器 IP, 页面持续 502;
故 up 成功后自动重载 nginx(尽力而为, 失败不影响部署结果)。
.EXAMPLE
  .\scripts\dc.ps1 ps
  .\scripts\dc.ps1 up -d --scale api=3
  .\scripts\dc.ps1 up -d --force-recreate api
#>
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml @args
    $exitCode = $LASTEXITCODE
    # 容器重建会换 IP, 而 nginx 仅启动/重载时解析上游域名; 不重载会出现
    # "容器 healthy 但页面 502"。仅 up 成功后重载, nginx 未运行时忽略。
    if ($exitCode -eq 0 -and $args.Count -gt 0 -and $args[0] -eq 'up') {
        docker compose --env-file .env -f docker/docker-compose.yml -f docker/docker-compose.prod.yml exec -T nginx nginx -s reload *> $null
    }
    exit $exitCode
} finally {
    Pop-Location
}
