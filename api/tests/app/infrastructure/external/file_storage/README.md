# 对象存储适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_storage_base.py` | 对象存储公共基类行为（键规范化、预签名与异常归一化） |
| `test_storage_factory.py` | 按 `OSS_PROVIDER` 工厂分派与未知 provider 拒绝 |
| `test_minio_storage.py` | MinIO 适配器上传/下载/预签名 |
| `test_tencent_storage.py` | 腾讯 COS 适配器 |
| `test_aliyun_storage.py` | 阿里 OSS 适配器 |
| `conftest.py` | 测试夹具与客户端桩 |

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/file_storage -q
```
