# desktop/connector（Python 本地节点）

桌面端本地节点 sidecar：经出站 WSS 连接云端 `/api/connector/ws`，在用户本机受控执行 Agent 下发的命令，并向连接器面板回传审批与执行结果。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `app_node.py` | WSS 客户端 + 安全三检 + 命令执行 + JSON-lines 控制协议（`--control` / 控制台两种模式） |
| `app_index.py` | 本地文件索引（`@app-index build/search/status`） |
| `build_runtime.py` | 组装 Windows 内嵌 Python 运行时（办公数据栈 + manifest 哈希锁定） |
| `app_node.spec` | PyInstaller 打包配置及 OpenSSL DLL 收集 |
| `build/`、`dist/`、`runtime/` | 打包中间产物与运行期产物（不入库，按需由打包脚本生成） |

## 依赖边界

- 标准库 + `websockets`（运行时）；`build_runtime.py` 额外使用 `requests` 等依赖下载内嵌运行时。
- 安全约束（目录白名单、命令审批、高危命令拦截、只读模式、审批超时默认拒绝）全部在本地节点侧执行，不信任云端下发的路径。
- 与 Electron 壳通过 stdin/stdout JSON-lines 帧通信，非 ASCII 内容经 `frame_codec.js` 转义。

## 验证方式

```bash
cd desktop/connector
python app_node.py --help
```

打包与端到端联调见 [desktop/README.md](../README.md)。
