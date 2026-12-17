# 沙箱错误处理（sandbox/app/interfaces/errors）

统一异常类型与 FastAPI 异常处理器，把内部错误转换为稳定的响应结构。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `exceptions.py` | 沙箱业务异常类型（参数错误、执行失败、超时等） |
| `exception_handler.py` | FastAPI 异常处理器注册：统一响应体与状态码映射 |
| `__init__.py` | 包导出 |

## 依赖边界

- 仅被 `interfaces` 与 `main.py` 使用；不在异常消息中泄露内部路径或 Token。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
