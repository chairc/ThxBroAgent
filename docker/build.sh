#!/usr/bin/env bash
# 构建指定服务的镜像，并在镜像变更时重建容器
#
# 用法:
#   ./docker/build.sh            # 构建全部服务
#   ./docker/build.sh api        # 仅构建并重建 api
#   ./docker/build.sh api --logs # 构建并重建后跟随输出日志
#
# 说明:
# - 仅重建指定服务，不触碰 postgres/redis 等依赖(--no-deps)
# - config.yaml 为 bind mount，修改该文件无需执行本脚本，重启容器即可生效
# - 构建前后镜像 ID 一致时跳过容器重建(内容未变化)
set -euo pipefail

# 健壮路径解析：无论从何处执行，始终以项目根目录为工作目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT=""
for _ in 1 2; do
  candidate="$(cd "${SCRIPT_DIR}${REPO_ROOT}/.." && pwd)"
  if [[ -d "${candidate}/.git" ]]; then
    REPO_ROOT="${candidate}"
    break
  fi
  REPO_ROOT="/..${REPO_ROOT}"
done
if [[ -z "${REPO_ROOT}" ]]; then
  echo "Error: cannot locate project root (.git not found)" >&2
  exit 1
fi
cd "${REPO_ROOT}"
echo "==> Project root: ${REPO_ROOT}"

# .env 中的 COMPOSE_PROJECT_NAME 只对 compose 插值生效, 脚本自身需显式读取,
# 否则 -p 会回落到默认值并与 .env 不一致(容器被建成 web-app-api-1 的根因)
ENV_PROJECT_NAME="$(sed -n 's/^COMPOSE_PROJECT_NAME[[:space:]]*=[[:space:]]*//p' .env 2>/dev/null | tail -n1 | tr -d '\r')"
ENV_PROJECT_NAME="${ENV_PROJECT_NAME%\"}"
ENV_PROJECT_NAME="${ENV_PROJECT_NAME#\"}"
PROJECT_NAME="${COMPOSE_PROJECT_NAME:-${ENV_PROJECT_NAME:-web-app}}"

# Docker 上下文兜底: 桌面版上下文未启动时回退到系统默认 socket
DOCKER=(docker)
if ! "${DOCKER[@]}" info >/dev/null 2>&1; then
  if docker --context default info >/dev/null 2>&1; then
    DOCKER=(docker --context default)
  else
    echo "Error: cannot connect to Docker daemon, please ensure Docker is running" >&2
    exit 1
  fi
fi

# 编排文件已迁移至 docker/ 子目录:
# - 必须显式 -f,否则在仓库根执行会报 "no configuration file provided"
# - 必须显式 --env-file .env(compose v2 只从编排文件所在目录读 .env,根 .env 不参与插值)
compose() { "${DOCKER[@]}" compose --env-file .env -f docker/docker-compose.yml -p "${PROJECT_NAME}" "$@"; }

# 解析参数: 第一个非 -- 开头的参数为服务名
SERVICE=""
LOG_FLAG=false
ARGS=("$@")
for arg in "${ARGS[@]}"; do
  if [[ "$arg" == "--logs" ]]; then
    LOG_FLAG=true
  elif [[ "$arg" != -* ]]; then
    SERVICE="$arg"
  fi
done

# 无服务名时构建全部
if [[ -z "${SERVICE}" ]]; then
  echo "==> Building all services"
  compose build
  echo "==> Recreating all containers"
  compose up -d --no-deps
  echo "==> Done"
  exit 0
fi

CONTAINER="${PROJECT_NAME}-${SERVICE}-1"

before_id="$("${DOCKER[@]}" images -q "${SERVICE}:latest" 2>/dev/null | head -n 1 || true)"
echo "==> Image ID before build: ${before_id:-<none>}"

echo "==> Building ${SERVICE} image"
compose build "${SERVICE}"

after_id="$("${DOCKER[@]}" images -q "${SERVICE}:latest" 2>/dev/null | head -n 1 || true)"
echo "==> Image ID after build: ${after_id:-<none>}"

container_running="$("${DOCKER[@]}" inspect "${CONTAINER}" --format '{{.State.Running}}' 2>/dev/null || echo false)"

if [[ -n "${before_id}" && "${before_id}" == "${after_id}" && "${container_running}" == "true" ]]; then
  echo "==> Image unchanged and container running, skipping rebuild"
else
  echo "==> Recreating ${SERVICE} container"
  compose up -d --no-deps "${SERVICE}"
fi

# 一次性任务(api-migrate): 成功后容器会正常退出(exit 0),不能按 running/healthy 判定
skip_health_check=false
if [[ "${SERVICE}" == "api-migrate" ]]; then
  skip_health_check=true
  echo "==> Waiting for one-shot migration to finish"
  status="unknown"
  exit_code=""
  for _ in $(seq 1 60); do
    status="$("${DOCKER[@]}" inspect "${CONTAINER}" --format '{{.State.Status}}' 2>/dev/null || echo missing)"
    case "${status}" in
      exited)
        exit_code="$("${DOCKER[@]}" inspect "${CONTAINER}" --format '{{.State.ExitCode}}' 2>/dev/null || echo 1)"
        break
        ;;
      running|created|restarting)
        sleep 2
        ;;
      *)
        break
        ;;
    esac
  done
  compose ps "${SERVICE}" || true
  if [[ "${status}" != "exited" || "${exit_code}" != "0" ]]; then
    echo "==> Failed: ${CONTAINER} status ${status} exit ${exit_code:-unknown}, check logs:" >&2
    echo "    ${DOCKER[*]} logs --tail=100 ${CONTAINER}" >&2
    exit 1
  fi
  echo "==> Done: ${CONTAINER} migration completed (exit 0)"
fi

if [[ "${skip_health_check}" == "false" ]]; then
  echo "==> Waiting for container health check"
  health="unknown"
  for _ in $(seq 1 30); do
    health="$("${DOCKER[@]}" inspect "${CONTAINER}" \
      --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' \
      2>/dev/null || echo "missing")"
    case "${health}" in
      healthy|running) break ;;
      unhealthy|exited|dead|missing) break ;;
    esac
    sleep 2
  done

  compose ps "${SERVICE}" || true

  case "${health}" in
    healthy|running)
      echo "==> Done: ${CONTAINER} status ${health}"
      ;;
    *)
      echo "==> Failed: ${CONTAINER} status ${health}, check logs:" >&2
      echo "    ${DOCKER[*]} logs --tail=100 ${CONTAINER}" >&2
      exit 1
      ;;
  esac
fi

# 清理悬空镜像
echo "==> Cleaning dangling images"
dangling="$("${DOCKER[@]}" images -f dangling=true -q 2>/dev/null)"
if [[ -n "${dangling}" ]]; then
  "${DOCKER[@]}" rmi ${dangling} 2>/dev/null || true
  echo "==> Dangling images cleaned"
else
  echo "==> No dangling images found"
fi

if [[ "$LOG_FLAG" == true ]]; then
  echo "==> Following logs (Ctrl+C to exit)"
  "${DOCKER[@]}" logs -f --tail=50 "${CONTAINER}"
fi