# infrastructure/external/file_storage

对象存储适配：MinIO / 腾讯 COS / 阿里 OSS 与工厂；提供上传、直链、代理读取与幂等删除。

## 目录结构

```text
file_storage/
├── __init__.py  # 包入口
├── aliyun_oss_file_storage.py  # 阿里云 OSS 对象存储适配器。
├── base.py  # 对象存储适配层公共实现。
├── factory.py  # 对象存储适配器工厂。
├── minio_file_storage.py  # MinIO(S3 协议)对象存储适配器。
└── tencent_cos_file_storage.py  # 腾讯云 COS 对象存储适配器。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `aliyun_oss_file_storage.py` | 阿里云 OSS 对象存储适配器。 |
| `base.py` | 对象存储适配层公共实现，含 `delete_object` 幂等删除与错误归一化。 |
| `factory.py` | 对象存储适配器工厂。 |
| `minio_file_storage.py` | MinIO(S3 协议)对象存储适配器。 |
| `tencent_cos_file_storage.py` | 腾讯云 COS 对象存储适配器。 |

## 依赖与边界

- 实现 `domain/ports` 或仓储端口；可依赖 `domain` / `core`。
- 不得 import `interfaces` / `application` / `bootstrap`；超时、重试与降级在本层收口。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[infrastructure/external/README.md](../README.md)
