# domain/ports/security

应用服务所需的加密操作协议，使应用层无需依赖基础设施实现。

## 目录结构

```text
security/
├── __init__.py  # 包入口
└── secret_cipher.py  # 敏感值加解密协议
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `secret_cipher.py` | `SecretCipher` 协议：`encrypt` 返回密文表示，`decrypt` 还原 `encrypt` 的明文 |

## 依赖与边界

- 只定义 Protocol / 数据契约，不引入具体实现；实现位于 `infrastructure/security/`。
- 端口变更属于契约变更，必须同步实现与调用方，并在规格中说明影响面。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/ports/README.md](../README.md)
