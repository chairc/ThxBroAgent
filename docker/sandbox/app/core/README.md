# 沙箱核心组件（sandbox/app/core）

沙箱进程级配置、鉴权、中间件、指标与字体初始化。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `config.py` | 沙箱运行配置（环境变量加载与默认值） |
| `middleware.py` | 请求日志/通用 ASGI 中间件 |
| `token_auth.py` | 可选沙箱 API Token 鉴权（`SANDBOX_API_TOKEN_ENABLED`） |
| `metrics.py` | 沙箱运行时指标定义与暴露 |
| `matplotlib_config.py` | matplotlib 中文字体注册与 Windows 字体别名映射 |
| `sitecustomize.py` | Python 进程启动自动加载：为 `shell_execute` 与 `python_kernel` 两条执行路径配置中文字体 |

## 依赖边界

- 只依赖标准库与第三方运行库，不依赖 `interfaces` / `services`。
- `sitecustomize.py` 通过 `PYTHONPATH` 在任意 Python 进程启动时生效，改动需验证对基础解释器无副作用。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
