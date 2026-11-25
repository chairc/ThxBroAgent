# files

文件上传、读取、同步与展示用例

> 目录形态：单服务｜规范：[APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md)

## 目录结构

```text
__init__.py
service.py
```

## 模块与入口

| 文件 | 主要类 / 函数 | 说明 |
| --- | --- | --- |
| `service.py` | `FileService` | 文件应用服务 |

## 依赖

- 跨业务域：`errors`
- 领域层：是
- 基础设施：无
- 核心配置：无

## 使用方

`app/bootstrap/wiring/files.py`、`app/interfaces/http/desktop_release/desktop_release_routes.py`、`app/interfaces/http/files/file_routes.py`、`tests/app/application/files/test_file_service_url.py`

## 扩展指引

- 新增用例方法加到 `service.py` 的对应类；请求/响应模型放 `models.py`；文件超过 600 行时按读写与外部调用拆分内部文件，不新建平行服务。

- 目录归属与命名以 [APPLICATION_LAYOUT.md](../../../../.specs/APPLICATION_LAYOUT.md) 为准。
