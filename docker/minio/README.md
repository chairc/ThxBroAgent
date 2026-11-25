# MinIO 配置说明

本目录集中维护 MinIO 的部署配置、桶初始化脚本与运维说明。

> MinIO 没有传统的独立配置文件：服务端参数由 Compose 环境变量注入，数据落在 `minio_data` 卷，桶策略通过 `mc` 管理。因此本目录提供的是「配置约定 + 初始化脚本 + 运维文档」。

## 目录内容

```
docker/minio/
├── README.md          # 本文档
├── init-bucket.sh     # 幂等创建私有桶并关闭匿名访问
└── certs/             # TLS 证书目录(public.crt / private.key, .gitignore 忽略真实证书)
```

## Compose 中的 MinIO 服务

定义在 [../docker-compose.yml](../docker-compose.yml) 的 `minio` 服务：

| 配置 | 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| 镜像源 | `MINIO_IMAGE` | `swr.cn-north-4.myhuaweicloud.com/ddn-k8s/quay.io/minio/minio:latest` | 华为云 SWR 镜像 |
| 管理员账号 | `MINIO_ROOT_USER` | `minioadmin` | 生产必须替换 |
| 管理员密码 | `MINIO_ROOT_PASSWORD` | `minioadmin` | 生产必须替换 |
| API 绑定地址 | `MINIO_BIND_IP` | `127.0.0.1` | 跨主机访问预签名 URL 时改为 `0.0.0.0` |
| API 端口 | `MINIO_API_PORT` | `9000` | 浏览器直连预签名地址使用 |
| 控制台端口 | `MINIO_CONSOLE_PORT` | `9001` | 运维控制台，不建议公网暴露 |
| 数据卷 | — | `minio_data:/data` | 备份/迁移时备份该卷 |
| 健康检查 | — | `mc ready local` | 镜像自带 `mc` |

## 应用侧配置（根目录 `.env`）

API 通过统一对象存储适配层访问 MinIO，关键变量：

```env
OSS_PROVIDER=minio
OSS_BUCKET=thxbro
OSS_ENDPOINT=http://minio:9000            # 容器内服务端访问
OSS_PUBLIC_ENDPOINT=http://<可达地址>:9000 # 浏览器访问预签名 URL
OSS_ACCESS_KEY=<与 MINIO_ROOT_USER 一致>
OSS_SECRET_KEY=<与 MINIO_ROOT_PASSWORD 一致>
OSS_PRESIGN_EXPIRES_SECONDS=3600
OSS_AUTO_CREATE_BUCKET=true
```

`OSS_PUBLIC_ENDPOINT` 必须是浏览器实际可访问的地址，否则预签名下载会失败；前端仍保留 `/api/files/{id}/download` 代理回退。

## 初始化桶

```bash
# 本机已安装 mc
MINIO_ENDPOINT=http://127.0.0.1:9000 \
MINIO_ROOT_USER=minioadmin \
MINIO_ROOT_PASSWORD=minioadmin \
MINIO_BUCKET=thxbro \
./docker/minio/init-bucket.sh
```

- 脚本幂等，可重复执行。
- API 在 `OSS_AUTO_CREATE_BUCKET=true` 时首次上传也会自动建桶；脚本用于部署前显式校验。
- 桶保持**私有**，下载统一走预签名 URL。

## TLS / 证书（可选）

如需 MinIO 自身 HTTPS，将 `public.crt` / `private.key` 放入 [certs/](certs/)（已被 `.gitignore` 忽略），Compose 已把该目录只读挂载到容器 `/root/.minio/certs`；随后把 `OSS_ENDPOINT` / `OSS_PUBLIC_ENDPOINT` 改为 `https://`。默认部署由 Nginx 终止 TLS，MinIO 仅在容器网络内提供 HTTP。

## 备份

```bash
# 备份数据卷（停机或快照一致性窗口内执行）
docker run --rm -v thxbro_minio_data:/data -v "$PWD":/backup alpine \
  tar czf /backup/minio_data-$(date +%Y%m%d).tar.gz -C /data .
```

## 常见问题

| 现象 | 排查 |
|---|---|
| 预签名 URL 打不开 | 检查 `OSS_PUBLIC_ENDPOINT` 是否是浏览器可达地址；`MINIO_BIND_IP` 是否为 `0.0.0.0` |
| 上传报 AccessDenied | `OSS_ACCESS_KEY/SECRET_KEY` 必须与 `MINIO_ROOT_USER/PASSWORD` 一致 |
| 生产启动失败提示 minioadmin | 生产校验禁止默认凭据，需替换 `MINIO_ROOT_*` 与 `OSS_ACCESS_KEY/SECRET_KEY` |
| 匿名直链返回 403 | 预期行为（私有桶）；请使用接口返回的预签名 URL |
