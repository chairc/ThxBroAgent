# desktop/app（Electron 壳）

桌面端 Electron 主进程、预加载脚本与自绘渲染页面；本地节点 sidecar 源码位于 [../connector](../connector/README.md)。

## 目录内容

| 文件 / 目录 | 职责 |
| --- | --- |
| `main.js` | 主进程：窗口/托盘/菜单/登录态捕获/sidecar 生命周期/版本检查；读取子进程输出前为 stdout/stderr 管道分别设置编码，输出经流式 UTF-8 解码 |
| `auth_flow.js` | 认证纯决策层：JWT 预检、刷新节流、失效分类与登录接管 |
| `mode_state.js` | 本地节点权限模式 `auto` / `confirm` / `readonly` 校验与规范化 |
| `menus.js` | 应用菜单、标题条弹层与托盘菜单模板 |
| `frame_codec.js` | sidecar stdin 帧编码（非 ASCII 转 `\uXXXX`）；标准输入保持 ASCII 安全行 |
| `version_cache.js` | 升级后前端资源缓存清理判定 |
| `app-info.js` | 应用名称单一事实源 |
| `preload.js` / `web-preload.js` | 连接器面板桥接与 Web 主窗桥接（标题条/菜单） |
| `renderer/` | 连接器面板与自绘标题条页面（`index.html` / `renderer.js` / `style.css` / `titlebar.html` / `titlebar-preload.js`） |
| `build-config.json` | 构建期注入的服务地址（随 asar 打包） |
| `tests/` | node:test 单元测试（`frame_codec.test.js` 验证中文/表情与双流逐字节交错解码） |
| `package.json` | Electron / electron-builder 配置与脚本（`npm start` / `npm test`） |

## 依赖边界

- 仅使用 Node.js 内置模块与 Electron API；不直接访问云端业务接口（由 Web 主窗与 sidecar 承担）。
- 渲染进程通过 preload 暴露的桥接对象与主进程通信，不在页面内直接使用 Node API。
- `build.files` 新增主进程/渲染资源时需同步登记，打包脚本会校验 `app.asar` 必需文件。

## 验证方式

```bash
cd desktop/app
npm test
```

打包命令见 [desktop/README.md](../README.md#打包-windows-安装包)。
