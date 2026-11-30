# interfaces/middleware

全局中间件：JWT 认证。

## 目录结构

```text
middleware/
├── __init__.py  # 包入口
└── auth.py  # 全局认证中间件 - 强制所有业务接口携带JWT令牌
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `auth.py` | 全局认证中间件 - 强制所有业务接口携带JWT令牌 |

## 依赖与边界

- 只做认证、请求上下文等横切关注点；不写业务规则。
- 白名单路径必须显式声明并覆盖测试，避免误放行受保护接口。
- 401 文案以英文为源，经 `app/core/i18n` 按请求语言渲染；关闭态恒为 legacy 中文。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../README.md)
- 上层包：[interfaces/README.md](../README.md)
