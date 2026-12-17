# 沙箱领域模型（sandbox/app/models）

沙箱内部业务模型与数据结构：文件、Shell 与 Supervisor 状态。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `file.py` | 文件操作相关数据结构 |
| `shell.py` | Shell 会话与执行结果数据结构 |
| `supervisor.py` | Supervisor 进程状态与超时计时器数据结构 |
| `__init__.py` | 包导出 |

## 依赖边界

- 仅依赖标准库与 Pydantic；不依赖 `interfaces` / `services`。

## 验证

```bash
cd docker/sandbox
python -m pytest -q
```
