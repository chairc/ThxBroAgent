# 沙箱脚本（docker/sandbox/scripts）

沙箱契约治理脚本。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `export_openapi.py` | 以沙箱 FastAPI 应用的 Pydantic schemas 为事实源导出 `openapi.json` 契约快照，供 `api` 侧契约测试校验端点路径/方法未被静默破坏 |

## 使用

```bash
# 在 docker/sandbox 目录执行
uv run --with fastapi --with pydantic --with pydantic-settings \
  --with python-multipart --with prometheus-client \
  python scripts/export_openapi.py
```

修改任何沙箱端点或请求/响应结构后必须重新导出并提交快照。

## 相关

- [docker/sandbox/README.md](../README.md)
- [docker/sandbox/app/README.md](../app/README.md)
