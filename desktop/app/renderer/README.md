# 连接器面板渲染层（desktop/app/renderer）

Electron 连接器面板与自绘标题条的原生 HTML/JS/CSS 页面，通过 preload 暴露的桥接对象与主进程通信，不直接使用 Node API。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `index.html` / `renderer.js` / `style.css` | 连接器面板：节点状态（连接中/已连接/未连接）、审批模式与配置、授权目录管理与命令结果流 |
| `titlebar.html` / `titlebar-preload.js` | Web 主窗自绘标题条与菜单弹层桥接 |

## 依赖边界

- 无框架、无打包步骤；`renderer.js` 仅通过 `window.appPanel` 与主进程交互。
- `index.html` 内置 CSP 限制资源加载；新增脚本/样式需同步 CSP 与 `package.json` 的 `build.files`。

## 验证方式

```bash
cd desktop/app
npm start
```
