# 文件领域包（`app/domain/files`）

文件交付与媒体处理的领域实现：文件展示策略、后台同步传输、交付链路、浏览器截图/图片处理、VNC 状态跟踪，以及文件模型与仓储端口。位于 `api/app/domain/` 下，仓储与存储实现分别位于 `infrastructure/persistence/files/` 与 `infrastructure/external/file_storage/`。

## 目录结构

```
files/
├── services/            # 领域服务：展示策略、同步传输、VNC 状态跟踪
├── delivery/            # 交付协作：沙箱同步、OSS 上传、附件与交付物提取
├── media/               # 媒体协作：浏览器截图节流、图片上传/剥离
├── models/              # 领域模型：File
├── utils/               # OSS 文件名与扩展名映射工具
└── repositories/        # 仓储协议：FileRepository
```

## 模块职责

### services

| 模块 | 职责 |
| --- | --- |
| `presentation.py` | `FilePresentationService`：文件去重、空文件过滤、优先级排序、交付物智能选择与交付前校验；任务文件清单跨轮取最终答案附件并集，显式声明的交付物豁免 workspace/tmp 路径前缀过滤 |
| `sync_worker.py` | `FileSyncWorker`：会话级上传队列、退避重试、`OSSCircuitBreaker` 熔断、Reconciler 崩溃恢复、`finalize_session` 销毁前兜底 |
| `vnc_tracker.py` | `VNCStatusTracker`：进程内共享 VNC 连接状态，供 WebSocket 代理与 Agent 截图策略查询 |

### delivery

| 模块 | 职责 |
| --- | --- |
| `delivery_coordinator.py` | `DeliveryCoordinator`：文件同步到沙箱、消息附件同步、图片部件构建；提供 `sanitize_filename`、`get_stream_size`、`extract_deliverable_paths` 等纯函数 |

### media

| 模块 | 职责 |
| --- | --- |
| `image_types.py` | `is_supported_image` / `is_llm_safe_image_mime`：图片格式判定纯函数（无 IO，不依赖 Pillow） |
| `media_coordinator.py` | `MediaCoordinator`：浏览器截图分级节流、截图上传与图片剥离；`extract_browser_op_summary` 提取浏览器操作摘要 |

### models / repositories

| 模块 | 职责 |
| --- | --- |
| `models/file.py` | 文件领域模型 `File`（`session.files` JSONB 的领域视图） |
| `repositories/file_repository.py` | 文件仓储端口 `FileRepository` |

### utils

| 模块 | 职责 |
| --- | --- |
| `filename_utils.py` | `FilenameUtils`：文件名规范化、扩展名与内容类型映射；`OSSExtensionMapper`：OSS 扩展名映射 |

## 关键链路

```
文件交付
  Agent 执行产出
    → delivery.DeliveryCoordinator（沙箱同步 / 附件提取）
    → services.presentation.FilePresentationService（去重、排序、交付物选择、五项校验）
    → services.sync_worker.FileSyncWorker（异步上传、退避、熔断、崩溃恢复）
    → infrastructure 文件存储（OSS / 本地）

媒体处理
  tools/browser 截图
    → services.vnc_tracker.VNCStatusTracker（VNC 已连接时降低截图频率）
    → media.MediaCoordinator（截图节流、上传、图片剥离）

会话文件读取
  interfaces/http/files、sessions
    → models.file.File
    → repositories.FileRepository → infrastructure/persistence/files
```

## 命名与分层约定

- 包目录使用小写职能名：`services`、`delivery`、`media`、`models`、`utils`、`repositories`。
- 模块统一 `snake_case`，取消私有 `_` 前缀，仅保留 `__init__.py`。
- 按角色使用稳定后缀：`presentation`（展示策略）、`sync_worker`（后台传输）、`vnc_tracker`（状态跟踪）、`*_coordinator`（跨组件协作）、`*_repository`（仓储端口）。
- 全部使用绝对导入（`app.domain.files.<子包>.<模块>`）。
- `repositories/` 只定义协议，实现放在 `infrastructure/persistence/files/`；对象存储读写通过 `app/domain/ports/storage/file_storage.py` 端口。
- `File` 记录（`session.files` JSONB）是唯一事实源，内存队列仅作为上传加速器；任务主循环不得 `await` 同步模块。

## 新增模块放置指引

| 需求 | 放置位置 |
| --- | --- |
| 新增文件展示、去重或交付物选择策略 | `services/presentation.py` |
| 新增上传队列、重试或熔断策略 | `services/sync_worker.py` |
| 新增 VNC 状态相关能力 | `services/vnc_tracker.py` |
| 新增沙箱同步 / 附件 / 交付物提取逻辑 | `delivery/` |
| 新增截图节流或图片处理逻辑 | `media/` |
| 新增文件字段或模型 | `models/file.py` |
| 新增持久化端口 | `repositories/` |
| 新增 OSS 文件名规则 | `utils/` |

## 验证

```bash
cd api
uv run python -m pytest -q
```

移动或重命名模块后，建议额外做一次全包导入冒烟：

```bash
cd api
uv run python - <<'PY'
import importlib
import pkgutil

import app.domain.files as pkg

for module in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
    importlib.import_module(module.name)
print("files import ok")
PY
```
