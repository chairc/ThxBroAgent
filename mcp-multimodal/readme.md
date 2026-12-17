# mcp-multimodal 多模态 MCP 服务

独立部署的多模态 MCP 服务，提供图片识别/OCR/PDF/PPT/语音/视频/截图/图像生成能力。
本服务独立于主项目 `api/`，拥有独立的部署脚本和配置，通过 MCP 管理界面动态接入。

> **文件来源契约**：所有文件类工具**仅支持 http(s) URL**（如附件的 OSS 地址），
> 不提供上传端点，不接受沙箱路径/upload引用/base64/本地路径。

## 目录结构

```
mcp-multimodal/
├── deploy.ps1             # 独立部署脚本(Windows PowerShell)
├── docker-compose.yml     # 独立 Docker Compose 编排
├── Dockerfile             # 多阶段构建(Python 3.12 + Playwright Chromium)
├── config.yaml            # 多模态模型配置(敏感项由 .env 注入)
├── .env.example           # 环境变量模板
├── .env                   # 本地环境配置(不入版本控制)
├── pyproject.toml         # Python 依赖声明
├── uv.lock                # 依赖锁文件
├── pytest.ini             # 测试配置
├── run.sh                 # 容器/本地启动脚本
├── mcp_multimodal/
│   ├── __init__.py        # 公共导出(create_app/main/AppConfig/BigModelClient)
│   ├── app.py             # 应用工厂：FastMCP、生命周期、健康检查、鉴权中间件
│   ├── server.py          # 进程入口：日志 + uvicorn
│   ├── config.py          # 配置管理(YAML + 环境变量覆盖)
│   ├── core/
│   │   ├── errors.py              # 异常类型与 HTTP 错误映射
│   │   ├── request_context.py     # 请求级 API Key 中间件(X-MCP-Api-Key)
│   │   └── tool_response.py       # 统一工具错误响应
│   ├── infrastructure/
│   │   ├── http_client.py         # 共享 httpx 连接池 + 重试
│   │   ├── bigmodel_client.py     # BigModel API 能力
│   │   ├── file_source.py         # URL 校验/流式下载/页码解析
│   │   └── screenshot.py          # Playwright 网页截图
│   └── tools/
│       ├── base.py                # ToolDependencies + URL 前置校验
│       ├── __init__.py            # 工具注册入口(register_all_tools)
│       ├── image_understand.py    # 图像理解(仅URL)
│       ├── browser_image.py       # 网页视觉分析(截图+理解)
│       ├── ocr_extract.py         # OCR 文字提取(仅URL)
│       ├── speech2text.py         # 语音转文本(仅URL)
│       ├── video_analyse.py       # 视频摘要 & 关键帧(仅URL)
│       ├── pdf_parse.py           # 图文 PDF 解析(pypdfium2渲染+续页机制)
│       ├── ppt_parse.py           # 图文 PPT 解析(多图收集+续页机制)
│       └── image_create.py        # 图像生成
└── tests/                 # 单元测试(pytest)
```

## 快速部署

### 前置条件

1. Docker Desktop 已启动
2. 主项目(api)已部署过至少一次(网络 `web-app-network` 已存在)
3. 已在 [智谱开放平台](https://open.bigmodel.cn/) 申请 API Key

### 配置

```bash
cd mcp-multimodal
cp .env.example .env
# 编辑 .env,填入真实的 MULTIMODAL_API_KEY
```

`.env` 关键配置:

| 变量 | 说明 | 示例 |
|------|------|------|
| `MULTIMODAL_API_KEY` | 智谱 BigModel API Key | `xxxxxxxx.xxxxxxxx`(在开放平台申请) |
| `MULTIMODAL_BASE_URL` | BigModel API 地址 | `https://open.bigmodel.cn/api/paas/v4/` |
| `MULTIMODAL_VL_MODEL` | 视觉/视频理解模型 | `glm-5.3-flash` |
| `MULTIMODAL_IMAGE_MODEL` | 图像生成模型 | `cogview-4` |
| `MULTIMODAL_ASR_MODEL` | 语音识别模型 | `glm-asr-2512` |
| `MCP_SERVER_PORT` | MCP 服务端口 | `9100` |

### 部署

```powershell
cd mcp-multimodal
.\deploy.ps1
```

部署脚本会自动完成: 检查环境 -> 校验配置 -> 构建镜像 -> 启动服务 -> 健康检查。

### 管理命令

```powershell
.\deploy.ps1 -Action down      # 停止并移除容器
.\deploy.ps1 -Action restart   # 重启服务
.\deploy.ps1 -Action logs      # 查看日志(实时跟踪)
.\deploy.ps1 -Action build     # 仅构建镜像,不启动
```

### 单元测试

```bash
python -m pytest -q    # 72个用例,秒级完成
```

## 服务端点

| 端点 | 用途 |
|------|------|
| `GET http://localhost:9100/health` | 健康检查(含截图服务状态) |
| `POST http://localhost:9100/mcp` | MCP streamable-http 端点 |
| `http://mcp-multimodal:9100/mcp` | Docker 网络内访问(api 容器使用此地址) |

> `/upload` 与 `/files` 端点已下线(仅URL契约)，任何请求返回 404。

## api 项目集成

### 接入方式(管理 API,无需改代码)

api 项目的 MCP 配置存储于数据库 `mcp_servers` 表，超管调用管理 API 动态接入:

```bash
curl -X POST "http://<api-host>/api/admin/mcp-servers" \
  -H "Authorization: Bearer <管理员JWT>" \
  -H "Content-Type: application/json" \
  -d '{
    "server_name": "multimodal",
    "transport": "streamable_http",
    "enabled": true,
    "description": "多模态能力: 图片理解/OCR/语音转写/视频分析/PDF/PPT图文解析/网页视觉分析/AI生图(文件仅支持URL传入)",
    "url": "http://mcp-multimodal:9100/mcp",
    "category": "system"
  }'
```

接入后验证工具发现:

```bash
curl "http://<api-host>/api/admin/mcp-servers/multimodal/tools" \
  -H "Authorization: Bearer <管理员JWT>"
```

配置变更自动生效(用户工具配置缓存与运行时版本号自动失效)，新会话即可使用。

**服务名建议 `multimodal`**: api 侧工具最终暴露名为 `mcp_{服务名}_{工具名}`，
即 `mcp_multimodal_vl_image_understand` 等 8 个工具。

### 鉴权方式

| 方式 | 配置 | 适用场景 |
|------|------|----------|
| 服务端配置(推荐) | 本服务 `.env` 填 `MULTIMODAL_API_KEY`，接入方无需凭证 | 单租户统一计费 |
| 请求头覆盖 | 接入配置 `headers: {"X-MCP-Api-Key": "<智谱Key>"}` | 多租户分别计费 |

```
X-MCP-Api-Key 请求头  >  环境变量 MULTIMODAL_API_KEY  >  config.yaml
```

### 关键集成约束

1. **仅URL文件来源**: 所有文件类工具只接受 http(s) URL（如附件的 OSS 地址）。
   非URL来源（沙箱路径/本地路径/base64等）统一返回
   `"仅支持URL方式传入，请提供文件的URL地址（如附件的OSS地址）"`。
   api 侧的沙箱文件自动上传机制对其他 MCP 服务仍然有效，但对本服务会因
   `/upload` 已下线而快速失败(404)，随后由工具返回上述明确引导，LLM 会转而
   使用附件 OSS 地址调用。
2. **120s 调用超时**: api 侧 `call_tool` 硬超时 120s(异步回退也是重新完整调用)，
   本服务所有工具与单次 HTTP 请求均控制在 ~110s 内返回。
3. **长文档续页机制**: `pdf_multimodal_parse`/`ppt_multimodal_parse` 单次默认最多
   解析 20/30 页，且有 90s 解析时间预算；超限会在结果尾部提示用
   `page_range="N-M"` 参数继续解析剩余页(如"21-40")。
4. **URL下载限额**: 服务端拉取URL文件有 100MB 上限与 60s 下载超时。

## 提供的工具

| 工具名 | 功能 |
|--------|------|
| `vl_image_understand` | 视觉理解(图片描述/问答,仅URL) |
| `webpage_visual_analyse` | 网页截图与视觉分析(仅限必须视觉理解的场景) |
| `ocr_extract` | OCR 文字提取(仅URL) |
| `asr_speech2text` | 语音转文本(仅URL) |
| `video_analyse` | 视频摘要与关键帧(仅URL) |
| `pdf_multimodal_parse` | 图文 PDF 解析(仅URL,支持 page_range 续页) |
| `ppt_multimodal_parse` | 图文 PPT 解析(仅URL,多图收集,支持 page_range 续页) |
| `image_create` | 图像生成(CogView) |

## 生产部署

### 1. 镜像构建与推送

```bash
# 在构建机执行
docker build -t <registry>/mcp-multimodal:0.4.0 -t <registry>/mcp-multimodal:latest .
docker push <registry>/mcp-multimodal:0.4.0
docker push <registry>/mcp-multimodal:latest
```

### 2. 服务器部署

```bash
# 服务器上准备目录
mkdir -p /opt/mcp-multimodal && cd /opt/mcp-multimodal
# 上传 docker-compose.yml / .env(或从配置中心下发)

# 生产环境建议:
# - .env 中 MULTIMODAL_API_KEY 由密钥管理注入,不入代码仓库
# - 若与 api 容器同机: 复用 web-app-network(external),api 通过
#   http://mcp-multimodal:9100/mcp 访问
# - 若跨机: 去掉 ports 的宿主映射,改由内网网关/SLA 暴露,并强制 HTTPS

docker compose pull
docker compose up -d
docker compose ps                      # 确认 healthy
curl http://localhost:9100/health      # 健康验证
```

### 3. 运维要点

| 项 | 说明 |
|----|------|
| 健康检查 | `GET /health`(Docker HEALTHCHECK 已配置,15s间隔) |
| 日志 | `docker compose logs -f`(滚动查看工具调用与超时保护日志) |
| 升级 | 更新镜像tag后 `docker compose pull && docker compose up -d`(无状态服务,直接滚动) |
| 回滚 | 切回旧tag重新 `up -d` |
| 监控告警 | 建议对 `/health` 配置外部拨测; 关注日志中"时间保护"告警频率 |

### 4. 资源建议

- 最小配置: 1C2G(Playwright Chromium 约 400MB 内存)
- 建议配置: 2C4G,并发网页截图场景适当上调
