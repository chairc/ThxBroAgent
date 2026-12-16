#!/usr/bin/env node
// Copyright 2026 ThxBro Contributors
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

/**
 * 主进程(P2桌面MVP→0.2.0双窗形态, 轨道二)
 *
 * 双窗形态(对齐Manus桌面: 完整应用+后台连接器):
 * - Web主窗: 加载完整Web应用(80通道, api同源), 登录/会话/知识库与浏览器一致;
 *   登录令牌经主窗localStorage轮询捕获(与Web共用一套SSO流程);
 * - 连接器面板窗: 本地renderer(状态/命令审批/授权中心/配置), 托盘或
 *   审批事件唤起——"云端大脑, 本地双手"的控制面;
 * - app_node sidecar(Python)承担WSS连接+安全三检, JSON-lines协议通信。
 *
 * 免配置: isPackaged判定环境默认值(打包=正式/开发=本地),
 * TB_SERVER/TB_WEB_URL可覆盖; refresh token经safeStorage持久化,
 * access 2h到期前自动刷新并set_token热推送sidecar。
 */
const { app, BrowserWindow, Tray, Menu, ipcMain, dialog, nativeImage, safeStorage, Notification, shell, WebContentsView, session } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
// BK: 认证流纯决策层(JWT预检/刷新节流/凭证失效分类/登录接管门控), 独立单测
const { tokenExpired, shouldAttemptRefresh, isPermanentAuthFailure, shouldCaptureWebToken } = require('./auth_flow');
// 菜单模板纯决策层(0.3.31): 应用菜单/标题条弹层/托盘菜单共用单一来源,
// "开发者工具"仅开发态注入(生产隐藏), 托盘右键不含"连接器面板"
const { buildAppMenuTemplate, buildTrayMenuTemplate, trayTooltip } = require('./menus');
// 应用名称单一事实源(默认取 package.json productName, 支持环境变量覆盖)
const { APP_NAME, APP_NICKNAME, APP_ASSISTANT_NAME } = require('./app-info');
// 权限模式纯决策层(0.3.39): 非法值防线/规范化/热更新变更判定, 独立单测
const { isValidMode, normalizeMode, isModeChanged } = require('./mode_state');
// stdin帧编码(cbfaf8d7): 非ASCII统一\uXXXX转义——PyInstaller子进程stdin按
// GBK解码, 原始UTF-8中文帧会被解码成乱码目录(set_dirs从未生效的根因)
const { configureSidecarEncoding, toFrame } = require('./frame_codec');
// AU: 前端资源缓存护栏(版本变化才清一次HTTP缓存, 防升级后仍显示旧页面)
const { needsCacheReset } = require('./version_cache');

// 禁用GPU硬件加速: 企业环境(VM/远程桌面/受限驱动)下远程页面渲染
// 白屏的Electron首因; 本地面板为轻量DOM不受影响
app.disableHardwareAcceleration();

// Linux WM_CLASS 必须是ASCII: Electron默认用productName(中文)填WM_CLASS, 而它是
// X11的STRING属性, GNOME顶栏/任务栏按Latin-1解读→标题栏显示é™†æµ·æ™ºè¡Œ式乱码。
// 改成ASCII名后窗口标题(WM_NAME/UTF8_STRING)仍是中文; 同时把userData钉回原目录,
// 避免已有配置与登录态(cfg.userData/config.json)因改名而丢失
if (process.platform === 'linux') {
  const userDataDir = app.getPath('userData');
  app.setName('thxbro-desktop');
  app.setPath('userData', userDataDir);
}

// ── 环境自适应默认值(打包=正式环境, 开发=本地环境) ──────────
const PACKAGED = app.isPackaged;
// BH: 构建期服务地址注入——build-exe.ps1/build-linux.sh 必须显式提供地址并生成
// build-config.json(随asar打包); 运行时优先级:
// env(TB_SERVER/TB_WEB_URL) > build-config.json > 本机开发兜底
let BUILD_CFG = {};
try { BUILD_CFG = require('./build-config.json'); } catch { /* 开发态无此文件 */ }
const DEFAULTS = {
  // api: 本机 8000 兜底; Web主窗: 本机 3000 兜底(正式包由 build-config.json 覆盖)
  server: process.env.TB_SERVER || BUILD_CFG.server || 'http://localhost:8000',
  webUrl: process.env.TB_WEB_URL || BUILD_CFG.webUrl || 'http://localhost:3000',
  defaultDirName: APP_ASSISTANT_NAME,
};
// access token有效期(后端8h), 刷新提前量10分钟
const REFRESH_INTERVAL_MS = (8 * 60 - 10) * 60 * 1000;

// ── 自绘标题条(仅Windows; 0.3.27浅色改版) ────────────────────
// 实测依据: titleBarStyle:hidden 后原生菜单栏消失, 且 titleBarOverlay 底色
// 只铺右侧控制按钮区——要得到"带背景色的头部(应用名+菜单+控制按钮)"必须自绘。
// 结构: 主窗自身加载本地标题条(浅色/应用名/菜单/拖拽区), Web应用在
// WebContentsView 中占标题条以下区域, 控制按钮保留系统WCO原生覆盖层;
// 原生应用菜单降为隐藏态(仅作快捷键宿主), 菜单弹层经 Menu.popup 原生弹出。
// ⚠️0.3.26事故: 标题条文档html/body曾用height:100%, 全窗拖拽区导致Electron
// 把整个客户区判为HTCAPTION(WM_NCHITTEST实测=2), 页面点击全部失效——
// 标题条文档高度必须钉死TITLEBAR_HEIGHT, 详见titlebar.html红线注释。
const TITLEBAR_HEIGHT = 40;
const TITLEBAR_COLOR = '#FAFAFA'; // 与Web端侧边栏同色(0.3.29), 无边线一体衔接

// ── 配置持久化(userData目录, 跨启动保留) ──────────────────────
const CONFIG_PATH = () => path.join(app.getPath('userData'), 'config.json');

function defaultDirs() {
  const dir = path.join(app.getPath('documents'), DEFAULTS.defaultDirName);
  try { fs.mkdirSync(dir, { recursive: true }); } catch { /* 无文档目录时静默 */ }
  return [dir];
}

function loadConfig() {
  let cfg = {};
  try {
    cfg = JSON.parse(fs.readFileSync(CONFIG_PATH(), 'utf-8'));
  } catch { /* 首启无配置 */ }
  // AL: 目录消毒——剔除GBK管道时代固化的乱码项(含\ufffd/控制字符的路径
  // 无法有效授权与执行)。检测到损伤即清洗写回, 盘上数据一次性自愈
  let rawDirs = Array.isArray(cfg.dirs) && cfg.dirs.length ? cfg.dirs : defaultDirs();
  const cleanDirs = rawDirs.filter((d) => typeof d === 'string' && d.trim()
    && !/[\uFFFD\u0000-\u001F]/.test(d));
  if (cleanDirs.length !== rawDirs.length) {
    rawDirs = cleanDirs.length ? cleanDirs : defaultDirs();
    try { saveConfig({ ...cfg, dirs: rawDirs }); } catch { /* 清洗失败用内存态 */ }
  }
  // BS: 开发残留server迁移——早期开发版安装包把开发机地址持久化进config.json,
  // 升级正式包后残留值继续覆盖包内build-config地址, 连接器WSS连向失联开发机
  // 永久离线(会话双下拉因nodeDirs为空不渲染; 0.3.42正式包实测)。仅打包态迁移
  // 且只重置指向开发机/localhost的确定残留: 面板自定义其他地址不受影响; 源码
  // 开发流(PACKAGED=false)与env显式指定(TB_SERVER已优先成为DEFAULTS)不经过本分支
  if (PACKAGED && cfg.server && cfg.server !== DEFAULTS.server) {
    try {
      // 开发机/内网地址判定: localhost、回环、10/8、192.168/16、172.16/12
      const host = new URL(cfg.server).hostname;
      const isDevHost = host === 'localhost' || host === '127.0.0.1'
        || /^10\./.test(host) || /^192\.168\./.test(host)
        || /^172\.(1[6-9]|2\d|3[01])\./.test(host);
      if (isDevHost) {
        cfg.server = DEFAULTS.server;
        try { saveConfig(cfg); } catch { /* 写盘失败用内存态 */ }
      }
    } catch { /* 非法URL原样保留 */ }
  }
  return {
    server: cfg.server || DEFAULTS.server,
    dirs: rawDirs,
    nodeId: cfg.nodeId || '',
    mode: cfg.mode || 'confirm',
    autoStart: !!cfg.autoStart,
    // 系统通知开关(S2): 审批等待/任务终局/连接器掉线, 默认全开
    notify: {
      approval: cfg.notify?.approval !== false,
      task: cfg.notify?.task !== false,
      offline: cfg.notify?.offline !== false,
    },
    // refresh token以safeStorage密文存储(明文仅内存)
    encRefresh: cfg.encRefresh || '',
    // AU: 上次成功加载前端资源的应用版本(用于决定是否清HTTP缓存)
    webAssetVersion: cfg.webAssetVersion || '',
  };
}

// ── 系统通知(S2): Windows toast, 降级托盘气泡 ─────────────────
function showSystemNotification(title, body, onClick) {
  if (!Notification.isSupported()) {
    // 降级: 托盘气泡(部分环境toast不可用时兜底)
    if (tray) tray.displayBalloon({ iconType: 'info', title, content: body });
    return;
  }
  try {
    const n = new Notification({ title, body, silent: false });
    n.on('click', () => { if (onClick) onClick(); n.close(); });
    n.show();
  } catch { /* 通知失败静默(增强能力) */ }
}

function saveConfig(cfg) {
  fs.mkdirSync(path.dirname(CONFIG_PATH()), { recursive: true });
  fs.writeFileSync(CONFIG_PATH(), JSON.stringify(cfg, null, 2), 'utf-8');
}

// AJ: sidecar错误日志(有界256KB)——异常退出码+stderr尾部落盘userData,
// 打包后无console, 此文件是用户机排障唯一事实源
function appendSidecarErrorLog(code, stderrTail) {
  try {
    const logPath = path.join(app.getPath('userData'), 'sidecar-error.log');
    let content = '';
    try { content = fs.readFileSync(logPath, 'utf-8'); } catch { /* 首次 */ }
    const entry = `\n[${new Date().toISOString()}] exit code=${code}\n${stderrTail || '(无stderr输出)'}\n`;
    fs.writeFileSync(logPath, (content + entry).slice(-256 * 1024), 'utf-8');
  } catch { /* 日志失败静默(增强能力) */ }
}

function storeRefreshToken(token) {
  const cfg = loadConfig();
  cfg.encRefresh = token && safeStorage.isEncryptionAvailable()
    ? safeStorage.encryptString(token).toString('base64') : '';
  saveConfig(cfg);
}

function loadRefreshToken() {
  const cfg = loadConfig();
  if (!cfg.encRefresh || !safeStorage.isEncryptionAvailable()) return '';
  try {
    return safeStorage.decryptString(Buffer.from(cfg.encRefresh, 'base64'));
  } catch { return ''; }
}

// JWT本地预检(tokenExpired)已迁auth_flow.js(BK轮): 纯决策独立单测

// ── sidecar定位: 打包后extraResources / 开发态connector/dist ──
// 可执行名随平台: Windows=app_node.exe, Linux=无扩展名的ELF(构建脚本产出同名)
const SIDECAR_BIN = process.platform === 'win32' ? 'app_node.exe' : 'app_node';
function sidecarPath() {
  const packaged = path.join(process.resourcesPath, 'sidecar', SIDECAR_BIN);
  if (fs.existsSync(packaged)) return packaged;
  return path.join(__dirname, '..', 'connector', 'dist', SIDECAR_BIN);
}

// 内嵌Python运行时目录(P3): 打包后extraResources / 开发态connector/runtime;
// 不存在时返回''(sidecar走系统PATH)。仅Windows侧有该运行时:
// embeddable包与sidecar的manifest校验(python.exe/python312._pth)均为Windows形态
function embeddedPythonHome() {
  if (process.platform !== 'win32') return '';
  const candidates = [
    path.join(process.resourcesPath, 'runtime', 'python'),
    path.join(__dirname, '..', 'connector', 'runtime', 'python'),
  ];
  for (const dir of candidates) {
    if (fs.existsSync(path.join(dir, 'python.exe'))) return dir;
  }
  return '';
}

let webWindow = null;    // Web主窗(完整应用; Windows下自身文档=自绘标题条)
let contentView = null;  // Web内容视图(标题条以下区域, 仅Windows自绘标题条形态)
let panelWindow = null;  // 连接器面板窗(状态/审批/配置)
let tray = null;
let sidecar = null;          // ChildProcess
let sidecarStartChain = Promise.resolve(); // 启动串行化队列(防并发拉起多实例)
let sidecarBuffer = '';      // 行缓冲(残包处理)
// AJ: sidecar异常退出自愈与可观测(0.3.17用户机exit(1)盲区收口)
const SIDECAR_MAX_RESTARTS = 5;
let sidecarCrashCount = 0;   // 连续异常退出计数(稳定运行60s重置)
let sidecarStartedAt = 0;    // 本次启动时刻(判稳定运行)
let sidecarStderrTail = [];  // stderr尾部缓冲(exit归因, 打包后console不可见)
let currentMode = 'confirm';
let accessToken = '';        // 内存态access token(刷新循环维护)
let refreshTimer = null;
let loginPoll = null;        // Web主窗登录轮询定时器
let refreshCooldownUntil = 0; // 刷新失败后的节流窗口(60s), 防403循环打爆刷新接口
let authRejectCount = 0;      // 连续连接器鉴权拒绝计数(上线即清零)
let authRejectHandling = false;
let lastCapturedAccess = '';  // 上次从Web端接管的access token(接管去重, 防振荡)

// Web内容统一入口: 自绘标题条形态=内容视图, 其余=主窗自身文档
function webContentsOf() {
  return (contentView && !contentView.webContents.isDestroyed())
    ? contentView.webContents
    : webWindow.webContents;
}

// 自绘标题条形态下的内容区布局: 始终钉在标题条以下、随窗口尺寸/最大化/全屏跟随
function layoutContentView() {
  if (!contentView || !webWindow || webWindow.isDestroyed()) return;
  const [w, h] = webWindow.getContentSize();
  contentView.setBounds({
    x: 0, y: TITLEBAR_HEIGHT,
    width: w, height: Math.max(0, h - TITLEBAR_HEIGHT),
  });
}

function createWebWindow() {
  const customTitlebar = process.platform === 'win32';
  webWindow = new BrowserWindow({
    width: 1280, height: 840, minWidth: 960, minHeight: 600,
    icon: path.join(__dirname, 'assets', 'tray.png'),
    title: APP_ASSISTANT_NAME,
    show: false,
    backgroundColor: customTitlebar ? TITLEBAR_COLOR : '#ffffff', // 启动期底色, 防白闪/黑闪
    // Windows: 自绘彩色标题条(应用名+菜单+拖拽区), 控制按钮走系统WCO覆盖层;
    // 其余平台: 保持系统原生标题栏(无WCO, 自绘条会缺控制按钮, 维持原形态)
    ...(customTitlebar ? {
      titleBarStyle: 'hidden',
      titleBarOverlay: { color: TITLEBAR_COLOR, symbolColor: '#3D4451', height: TITLEBAR_HEIGHT },
    } : {}),
    webPreferences: customTitlebar ? {
      // 主窗自身文档=标题条(本地renderer, 经titlebar-preload开放菜单动作)
      contextIsolation: true, nodeIntegration: false, sandbox: true,
      preload: path.join(__dirname, 'renderer', 'titlebar-preload.js'),
    } : {
      // AE: 主窗专用preload(仅pickFolder最小能力面, 见web-preload.js)
      contextIsolation: true, nodeIntegration: false, sandbox: true,
      preload: path.join(__dirname, 'web-preload.js'),
    },
  });
  if (customTitlebar) {
    webWindow.loadFile(path.join(__dirname, 'renderer', 'titlebar.html'));
    // 品牌名称注入: 静态HTML不含硬编码名称, 统一取自app-info
    webWindow.webContents.once('did-finish-load', () => {
      webWindow.webContents.executeJavaScript(
        `document.title = ${JSON.stringify(APP_ASSISTANT_NAME)};`
        + `var brand = document.getElementById('brand-name');`
        + `if (brand) brand.textContent = ${JSON.stringify(APP_NAME)};`,
      ).catch(() => { /* 注入失败保持空标题, 不影响功能 */ });
    });
    contentView = new WebContentsView({
      webPreferences: {
        contextIsolation: true, nodeIntegration: false, sandbox: true,
        preload: path.join(__dirname, 'web-preload.js'),
      },
    });
    contentView.setBackgroundColor('#ffffff');
    webWindow.contentView.addChildView(contentView);
    layoutContentView();
    webWindow.on('resize', layoutContentView);
    webWindow.on('maximize', layoutContentView);
    webWindow.on('unmaximize', layoutContentView);
    webWindow.on('enter-full-screen', layoutContentView);
    webWindow.on('leave-full-screen', layoutContentView);
    // 白屏根治: Windows下close→hide→show循环后, WebContentsView子视图的GPU纹理
    // 偶发不重合成——标题条正常而内容区全白。show时重挂载子视图(先移除再添加)
    // 强制合成器重建纹理; 同帧同步完成无可见闪烁, webContents进程保持不重载页面。
    // 统一挂在show事件, 托盘/菜单/双击/login/second-instance五个恢复入口全覆盖。
    // 导航在途保护(0.3.64): 冷启动首次加载可能超3s(新域名DNS首查+建连), 3s兜底
    // show落在导航在途窗口。重挂在途WebContents存在时序风险(实测Electron 33下
    // 未中止导航, 属防御性加固)——在途时跳过本次重挂, did-stop-loading后补挂,
    // 白屏修复语义不变。
    const remountContentView = () => {
      if (!contentView || contentView.webContents.isDestroyed()) return;
      webWindow.contentView.removeChildView(contentView);
      webWindow.contentView.addChildView(contentView);
      layoutContentView();
      contentView.webContents.focus();
    };
    webWindow.on('show', () => {
      if (!contentView || contentView.webContents.isDestroyed()) return;
      if (contentView.webContents.isLoading()) {
        contentView.webContents.once('did-stop-loading', () => {
          if (webWindow.isVisible()) remountContentView();
        });
        return;
      }
      remountContentView();
    });
  }
  const wc = webContentsOf();
  // 桌面客户端标识(Z1): UA追加标记供Web UI区分客户端/浏览器上下文——
  // 本机作用域双下拉(工作空间/权限)仅客户端渲染(浏览器会话无法响应桌面审批弹窗)
  wc.setUserAgent(wc.getUserAgent() + ` App-Desktop/${app.getVersion()}`);
  // AU: 前端资源缓存护栏——exe升级后Electron可能复用上一版页面资源(旧文案残留),
  // 版本号变化时先清一次HTTP缓存再加载; 清缓存失败静默降级, 不阻塞可用性
  const startWebLoad = () => {
    if (!webWindow || webWindow.isDestroyed()) return;
    wc.loadURL(DEFAULTS.webUrl);
  };
  if (needsCacheReset(app.getVersion(), loadConfig().webAssetVersion)) {
    session.defaultSession.clearCache()
      .catch(() => { /* 清缓存失败: 直接加载, 下次启动再试 */ })
      .finally(() => {
        try { saveConfig({ ...loadConfig(), webAssetVersion: app.getVersion() }); } catch { /* 写盘失败下次再清 */ }
        startWebLoad();
      });
  } else {
    startWebLoad();
  }
  // 首启即显示完整应用; 部分环境加载事件不触发, 3秒兜底强制显示
  wc.once('did-finish-load', () => { if (webWindow && !webWindow.isDestroyed()) webWindow.show(); });
  setTimeout(() => { if (webWindow && !webWindow.isDestroyed() && !webWindow.isVisible()) webWindow.show(); }, 3000);
  // 可观测: 主窗页面错误转发连接器面板(白屏免开DevTools可见原因)
  wc.on('console-message', (_e, level, message) => {
    if (level >= 2) {
      sendToRenderer('auth-state', { error: `主窗口页面错误: ${String(message).slice(0, 160)}` });
    }
  });
  // 可观测: 渲染进程崩溃(白屏典型成因)自动重载一次并提示
  wc.on('render-process-gone', (_e, details) => {
    sendToRenderer('auth-state', { error: `主窗口渲染异常(${details.reason}), 正在重载` });
    if (!webWindow.isDestroyed()) wc.loadURL(DEFAULTS.webUrl);
  });
  // 可观测: 加载失败显示可读错误页(地址/错误码/排查指引)
  // -3(ERR_ABORTED)自动重试一次(0.3.64): 瞬态中止(在途导航被系统/时序打断)重试
  // 即恢复, 避免冷启动偶发中止直接落到错误页(正式域名首启实锚)。
  let loadAbortRetried = false;
  wc.on('did-fail-load', (_e, code, desc, _url, isMain) => {
    if (!isMain) return;
    if (code === -3 && !loadAbortRetried) {
      loadAbortRetried = true;
      wc.loadURL(DEFAULTS.webUrl);
      return;
    }
    const html = '<meta charset="utf-8"><body style="font-family:Microsoft YaHei;padding:40px;' +
      'color:#1f2533;background:#fff"><h2 style="margin-bottom:12px">无法打开主界面</h2>' +
      `<p style="color:#6b7280;line-height:1.8">地址 <b>${DEFAULTS.webUrl}</b> 加载失败(${code} ${desc})。</p>` +
      '<p style="color:#6b7280;line-height:1.8">请确认服务端前端已部署且本机可访问, ' +
      '或设置环境变量 <b>TB_WEB_URL</b> 后重启本应用。</p>' +
      // 重载按钮跳转真实站点: 错误页为data:URL, location.reload()只会刷新错误页自身
      `<p><a href="#" onclick="location.replace(${JSON.stringify(DEFAULTS.webUrl)});return false" ` +
      'style="color:#1f2533">重新加载</a></p></body>';
    wc.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(html));
  });
  webWindow.on('close', (e) => { e.preventDefault(); webWindow.hide(); }); // 关闭即隐藏(托盘常驻)
  watchWebLogin();
}

function createPanelWindow() {
  panelWindow = new BrowserWindow({
    width: 560, height: 780, minWidth: 480, minHeight: 560,
    icon: path.join(__dirname, 'assets', 'tray.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,   // 隔离红线: renderer无Node能力
      nodeIntegration: false,
    },
    show: false,
  });
  panelWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));
  // 品牌名称注入: 标题与页面品牌名统一取自app-info
  panelWindow.webContents.once('did-finish-load', () => {
    panelWindow.setTitle(APP_ASSISTANT_NAME);
    panelWindow.webContents.executeJavaScript(
      `document.title = ${JSON.stringify(APP_ASSISTANT_NAME)};`
      + `var brand = document.getElementById('brand-name');`
      + `if (brand) brand.textContent = ${JSON.stringify(APP_ASSISTANT_NAME)};`,
    ).catch(() => { /* 注入失败保持空标题, 不影响功能 */ });
  });
  panelWindow.on('close', (e) => { e.preventDefault(); panelWindow.hide(); });
}

function showPanel() {
  if (panelWindow) { panelWindow.show(); panelWindow.focus(); }
}

function sendToRenderer(channel, payload) {
  if (panelWindow && !panelWindow.isDestroyed()) {
    panelWindow.webContents.send(channel, payload);
  }
}

// ── 认证: Web主窗登录捕获 + 刷新令牌 ──────────────────────────
// 登录捕获: Web主窗与浏览器共用SSO流程, 轮询localStorage出现令牌即完成登录
function watchWebLogin() {
  if (loginPoll) clearInterval(loginPoll);
  loginPoll = setInterval(async () => {
    if (!webWindow || webWindow.isDestroyed()) { clearInterval(loginPoll); return; }
    if (accessToken) return; // 已登录(刷新循环维护)
    try {
      const tokenJson = await webContentsOf().executeJavaScript(
        'JSON.stringify({t: localStorage.getItem("auth_token"), r: localStorage.getItem("auth_refresh_token")})',
      );
      const tokens = JSON.parse(tokenJson);
      if (tokens.t && tokens.r) {
        // 过期令牌不接管: 直接拿去握手会被服务端403拒绝, 先走刷新
        if (tokenExpired(tokens.t)) {
          if (!loadRefreshToken()) storeRefreshToken(tokens.r);
          // 0.3.32: 刷新成功即拉起连接器(原分支return漏启动——静默恢复
          // 登录后连接器离线的根因); 冷却期内自动短路, 不再每1.5s撞刷新接口
          if (await tryRefresh()) startSidecar(loadConfig());
          return;
        }
        // BK振荡防护: 同token只接管一次+刷新失败冷却期内不接管——Web端
        // localStorage未感知refresh已失效, 反复接管会形成"接管→刷新失败
        // →清空→再接管"的1.5s循环(双卡闪烁+sidecar反复重启根因)
        if (!shouldCaptureWebToken(tokens.t, lastCapturedAccess, Date.now(), refreshCooldownUntil)) return;
        lastCapturedAccess = tokens.t;
        accessToken = tokens.t;
        storeRefreshToken(tokens.r);
        sendToRenderer('auth-state', { loggedIn: true });
        startRefreshLoop();
        startSidecar(loadConfig()); // 登录即连
      }
    } catch { /* 页面跳转间隙忽略 */ }
  }, 1500);
}

async function refreshAccessToken() {
  const refreshToken = loadRefreshToken();
  if (!refreshToken) {
    // 无凭证(或系统密钥环不可用导致解不开): 明确告知, 避免静默失败后
    // 连接器一直拿过期token撞403
    if (accessToken) {
      sendToRenderer('auth-state', { loggedIn: false, error: '本地登录凭证不可用, 请重新登录' });
      appendSidecarErrorLog('refresh', '本地登录凭证不可用(encRefresh为空或密钥环不可解密)');
    }
    return false;
  }
  const cfg = loadConfig();
  try {
    const resp = await fetch(`${cfg.server}/api/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    const body = await resp.json();
    const data = body && body.data;
    if (!resp.ok || !data || !data.access_token) {
      const err = new Error((body && body.msg) || `HTTP ${resp.status}`);
      err.permanent = isPermanentAuthFailure(resp.status); // 4xx=凭证已死, 5xx/网络异常=抖动
      throw err;
    }
    accessToken = data.access_token;
    if (data.refresh_token) storeRefreshToken(data.refresh_token); // 滚动更新
    sendTokenToSidecar();
    sendToRenderer('auth-state', { loggedIn: true });
    return true;
  } catch (e) {
    // 死令牌不再复用: 置空后登录轮询可重新捕获, 否则连接器会拿它反复撞403
    accessToken = '';
    refreshCooldownUntil = Date.now() + 60_000;
    // 服务端明确拒绝(refresh已轮换/过期): 清除本地死凭证, 静默恢复登录与
    // 登录轮询只认Web端新令牌; 网络抖动保留凭证待冷却后重试
    if (e && e.permanent) storeRefreshToken('');
    appendSidecarErrorLog('refresh', `令牌刷新失败: ${e.message}`);
    sendToRenderer('auth-state', { loggedIn: false, error: `令牌刷新失败: ${e.message}` });
    return false;
  }
}

// 刷新节流入口(5f5d28b调用先行而定义缺失的补齐, BK轮): 冷却窗口内直接
// 短路返回当前状态, 防登录轮询/握手前置/403自愈多路并发撞刷新接口
async function tryRefresh() {
  if (!shouldAttemptRefresh(Date.now(), refreshCooldownUntil)) {
    return accessToken !== '';
  }
  return refreshAccessToken();
}

// 连接器鉴权拒绝(WS握手403)自愈: 先两连刷热推送新token, 仍失败判定凭证
// 失效——停连接器并引导重新登录(Web端重登后登录轮询自动接管新token)
async function handleAuthRejected() {
  if (authRejectHandling) return; // 重入防护: offline事件可能密集到达
  authRejectHandling = true;
  try {
    authRejectCount += 1;
    if (authRejectCount <= 2 && await tryRefresh()) {
      sendTokenToSidecar(); // 新token热推送, sidecar内部自动重连
      return;
    }
    accessToken = ''; // 凭证失效: 清场防死令牌继续撞403
    stopSidecar();
    sendToRenderer('auth-state', { loggedIn: false, error: '登录凭证已失效, 请在主窗口重新登录' });
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: '登录已失效: 请在主窗口重新登录后重连' });
  } finally {
    authRejectHandling = false;
  }
}

function startRefreshLoop() {
  refreshTimer && clearInterval(refreshTimer);
  // 0.3.32: 返回首轮刷新结果(单一刷新调用, 供whenReady按"登录即连接"决策)
  const first = refreshAccessToken();
  refreshTimer = setInterval(refreshAccessToken, REFRESH_INTERVAL_MS);
  return first;
}

// ── 版本升级检查(AV轮): 启动时匿名拉取latest-release比对引导 ──
/** 语义化版本比较: a>b→1, a<b→-1, 相等→0(缺段按0处理) */
function compareVersions(a, b) {
  const pa = String(a).split('.').map(Number);
  const pb = String(b).split('.').map(Number);
  for (let i = 0; i < 3; i++) {
    const d = (pa[i] || 0) - (pb[i] || 0);
    if (d) return d > 0 ? 1 : -1;
  }
  return 0;
}

async function checkForUpdates() {
  const cfg = loadConfig();
  try {
    // 匿名端点(AuthMiddleware白名单放行), 未发布/网络异常均静默跳过
    const resp = await fetch(`${cfg.server}/api/desktop/latest-release`);
    const body = await resp.json();
    const release = body && body.data;
    if (!resp.ok || !release || !release.version || !release.file_url) return;
    if (compareVersions(release.version, app.getVersion()) <= 0) return; // 已是最新
    const { response } = await dialog.showMessageBox({
      type: 'info',
      title: '发现新版本',
      message: `发现新版本 v${release.version}(当前 v${app.getVersion()})`,
      detail: `${release.notes ? release.notes + '\n\n' : ''}建议下载最新版安装包, 下载完成后退出当前应用并安装升级。`,
      buttons: ['前往下载', '稍后提醒'],
      defaultId: 0,
      noLink: true,
    });
    if (response === 0) shell.openExternal(release.file_url);
  } catch { /* 服务不可达/响应异常: 静默跳过, 不打扰用户 */ }
}

// ── sidecar生命周期 ───────────────────────────────────────────
function stopSidecar() {
  if (!sidecar) return;
  try { sidecar.stdin.write(toFrame({ type: 'shutdown' })); } catch { /* 忽略 */ }
  const child = sidecar;
  sidecar = null;
  setTimeout(() => { try { child.kill(); } catch { /* 忽略 */ } }, 1500);
}

function sendTokenToSidecar() {
  if (sidecar && sidecar.stdin.writable && accessToken) {
    sidecar.stdin.write(toFrame({ type: 'set_token', token: accessToken }));
  }
}

// 启动串行化: 握手前续期是异步的, 并发调用(登录捕获/保存配置/退出重启)若各自
// stopSidecar+spawn, 会留下不受管理的幽灵进程; 排队执行保证按配置变更顺序生效
function startSidecar(cfg) {
  sidecarStartChain = sidecarStartChain
    .then(() => startSidecarInner(cfg))
    .catch((e) => appendSidecarErrorLog('start', String((e && e.message) || e)));
  return sidecarStartChain;
}

async function startSidecarInner(cfg) {
  stopSidecar();
  const exe = sidecarPath();
  if (!fs.existsSync(exe)) {
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: `sidecar不存在: ${exe}(请先打包或运行 npm start 开发态)` });
    return;
  }
  // 握手前先保证token可用: 冷启动静默续期, 临期/过期先刷新, 否则必然被服务端403
  if (!accessToken || tokenExpired(accessToken)) {
    await tryRefresh();
  }
  if (!accessToken) {
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: '尚未登录: 请在主窗口完成登录' });
    return;
  }
  if (tokenExpired(accessToken)) {
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: '登录已过期, 请在主窗口重新登录' });
    return;
  }
  // AJ: 目录值消毒——过滤空/空白项(全空退化时节点侧sys.exit(1)的确定性来源)
  const validDirs = (cfg.dirs || []).filter((d) => typeof d === 'string' && d.trim());
  if (!validDirs.length) {
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: '请至少授权一个目录' });
    return;
  }
  currentMode = normalizeMode(cfg.mode);
  refreshTrayMode(); // 配置同步后刷新托盘(重启路径next.mode可能已变)
  const args = [
    '--server', cfg.server, '--token', accessToken,
    '--dirs', validDirs.join(','), '--control',
  ];
  const pythonHome = embeddedPythonHome();
  if (pythonHome) args.push('--python-home', pythonHome); // P3内嵌运行时(manifest校验失败sidecar自动降级)
  if (cfg.nodeId) args.push('--node-id', cfg.nodeId);
  if (currentMode === 'auto') args.push('--auto-approve');
  const child = spawn(exe, args, { stdio: ['pipe', 'pipe', 'pipe'] });
  sidecar = child;
  sidecarBuffer = '';
  sidecarStderrTail = [];         // AJ: 每实例重置归因缓冲
  sidecarStartedAt = Date.now(); // AJ: 稳定运行计时起点

  configureSidecarEncoding(child);
  // stdout事件流: 行切分→转发面板(命令审批弹窗在此触发)
  child.stdout.on('data', (chunk) => {
    if (sidecar !== child) return; // 旧实例残留输出(如shutdown回执)不再进入面板
    sidecarBuffer += chunk;
    let idx;
    while ((idx = sidecarBuffer.indexOf('\n')) >= 0) {
      const line = sidecarBuffer.slice(0, idx).trim();
      sidecarBuffer = sidecarBuffer.slice(idx + 1);
      if (!line) continue;
      let event = null;
      try { event = JSON.parse(line); } catch { continue; }
      sendToRenderer('sidecar-event', event);
      // AG: 节点上线即通知Web主窗(事件驱动, 免15s轮询等待——冷启动时
      // 主窗先于连接器注册, 双下拉"未立刻显示"根因)
      if (event.type === 'status' && event.state === 'online') {
        authRejectCount = 0; // 上线即清零鉴权拒绝计数
        if (webWindow && !webWindow.isDestroyed()) {
          webContentsOf().send('node-online');
        }
      }
      // AL: WS层断连(进程存活的offline循环)归因落盘——AJ落盘仅在exit时,
      // 此类"no close frame"式循环断连进程不死, 需事件驱动补齐取证源
      if (event.type === 'status' && event.state === 'offline' && event.error) {
        appendSidecarErrorLog('ws', String(event.error).slice(-600));
        // 403=握手阶段JWT校验失败: 刷新令牌自愈, 仍失败则引导重新登录
        if (/\b403\b/.test(String(event.error))) handleAuthRejected();
      }
      if (event.type === 'pending_dirs') {
        // AH: 目录授权确认卡必须可见(与审批卡同语义强制弹面板,
        // 否则卡静默出现在后台面板, 用户盯Web页等待以为无反应)
        showPanel();
        const notifyCfg = loadConfig().notify;
        if (notifyCfg.approval && !panelWindow.isFocused()) {
          showSystemNotification(
            '目录授权请求',
            `会话请求授权本机目录: ${String(event.dir || '').slice(0, 60)}`,
            showPanel,
          );
        }
      }
      if (event.type === 'pending_command') {
        // 审批必须可见: 强制弹出连接器面板(Manus模式)
        showPanel();
        // S2系统通知: 人不在面板前也能触达(面板已聚焦时不重复打扰)
        const notifyCfg = loadConfig().notify;
        if (notifyCfg.approval && !panelWindow.isFocused()) {
          showSystemNotification(
            '命令待审批',
            `${APP_NICKNAME}请求在本机执行: ${String(event.command || '').slice(0, 60)}`,
            showPanel,
          );
        }
      }
      if (event.type === 'notify') {
        // 云端会话终局推送(S2): 完成/失败系统通知, 点击聚焦Web主窗
        const notifyCfg = loadConfig().notify;
        if (notifyCfg.task) {
          showSystemNotification(
            String(event.title || '任务'),
            String(event.message || ''),
            () => { webWindow.show(); webWindow.focus(); },
          );
        }
      }
    }
  });
  child.stderr.on('data', (chunk) => {
    const text = chunk.trim();
    console.error('[sidecar]', text);
    if (sidecar !== child) return;
    // AJ: 尾部环形缓冲(exit归因; 打包后console不可见, Python栈仅此一处可回收)
    sidecarStderrTail.push(text);
    if (sidecarStderrTail.length > 30) sidecarStderrTail.shift();
  });
  child.on('exit', (code) => {
    // 身份校验: 换服务器/换目录会先停旧进程再拉新进程, 旧进程的exit(多为code=0)
    // 若按模块级sidecar判定, 会被误报成"新实例异常退出"并清空新实例引用
    if (sidecar !== child) return;
    // AJ: 先取证落盘再清场(exit后stderr不再到达)
    const stderrTail = sidecarStderrTail.join('\n').slice(-1200);
    appendSidecarErrorLog(code, stderrTail);
    sidecar = null;
    const detail = stderrTail ? `\n${stderrTail}` : '';
    if (Date.now() - sidecarStartedAt >= 60_000) sidecarCrashCount = 0; // 稳定过: 重置
    // AJ: 异常退出自愈——指数退避拉起(1/2/4/8/16s, 上限5次; token在位才重启)
    if (sidecarCrashCount < SIDECAR_MAX_RESTARTS && accessToken) {
      sidecarCrashCount += 1;
      const delayMs = Math.min(1000 * 2 ** (sidecarCrashCount - 1), 30_000);
      const restartMsg = `sidecar异常退出(code=${code}), ${Math.round(delayMs / 1000)}秒后自动重启(${sidecarCrashCount}/${SIDECAR_MAX_RESTARTS})`;
      sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: restartMsg + detail });
      if (loadConfig().notify.offline) {
        showSystemNotification('连接器已断开', restartMsg, showPanel);
      }
      setTimeout(() => { if (!sidecar && accessToken) startSidecar(loadConfig()); }, delayMs);
      return;
    }
    const stopMsg = `sidecar退出(code=${code}), 已停止自动重启, 详情见 sidecar-error.log`;
    sendToRenderer('sidecar-event', { type: 'status', state: 'offline', error: stopMsg + detail });
    if (loadConfig().notify.offline) {
      showSystemNotification('连接器已断开', stopMsg, showPanel);
    }
  });
}

function sendDecision(cmdId, decision) {
  if (sidecar && sidecar.stdin.writable) {
    sidecar.stdin.write(toFrame({ type: 'approve', cmd_id: cmdId, decision }));
  }
}

// ── 应用菜单(中文, 可自定义) ──────────────────────────────────
// Electron未调用setApplicationMenu时会挂内置英文默认菜单(File/Edit/View/...),
// 此处用中文模板整体替换。0.3.26起Windows端标题条自绘: 原生菜单栏在
// titleBarStyle:hidden下不可见(仅作快捷键宿主), 菜单弹层经标题条IPC+
// Menu.popup原生弹出; 两入口共用webAction动作集与menus.js模板。
// 0.3.31生产收敛: "开发者工具"仅开发态注入(PACKAGED判定)。
/** 视图缩放(对齐role zoomIn/zoomOut步进0.5, zoomLevel为1.2底对数) */
async function adjustZoom(delta) {
  try {
    const wc = webContentsOf();
    const current = await wc.getZoomLevel();
    wc.setZoomLevel(Math.min(5, Math.max(-5, current + delta)));
  } catch { /* 缩放失败静默(增强能力) */ }
}

/** 菜单动作集(原生菜单快捷键与标题条弹层共用; 一律作用于Web内容区) */
function webAction(action) {
  const wc = () => webContentsOf();
  switch (action) {
    case 'show-web': webWindow.show(); webWindow.focus(); break;
    case 'show-panel': showPanel(); break;
    case 'quit': stopSidecar(); app.exit(0); break;
    case 'undo': wc().undo(); break;
    case 'redo': wc().redo(); break;
    case 'cut': wc().cut(); break;
    case 'copy': wc().copy(); break;
    case 'paste': wc().paste(); break;
    case 'select-all': wc().selectAll(); break;
    case 'reload': wc().reload(); break;
    case 'force-reload': wc().reloadIgnoringCache(); break;
    case 'devtools': wc().toggleDevTools(); break; // 仅开发态菜单可达(生产隐藏)
    case 'zoom-reset': wc().setZoomLevel(0); break;
    case 'zoom-in': adjustZoom(0.5); break;
    case 'zoom-out': adjustZoom(-0.5); break;
    case 'fullscreen': webWindow.setFullScreen(!webWindow.isFullScreen()); break;
    case 'minimize': webWindow.minimize(); break;
    case 'close': webWindow.close(); break; // 走close→隐藏(托盘常驻)
    case 'about': dialog.showMessageBox({
      type: 'info',
      title: '关于',
      message: APP_ASSISTANT_NAME,
      detail: `版本 ${app.getVersion()}\n服务地址 ${DEFAULTS.server}\nWeb 地址 ${DEFAULTS.webUrl}`,
    }); break;
  }
}

/** 菜单模板装配: 开发者工具仅开发态可见(生产交付隐藏, 见menus.js) */
function appMenuTemplate() {
  return buildAppMenuTemplate({
    onAction: webAction,
    includeDevTools: !PACKAGED,
    appAssistantName: APP_ASSISTANT_NAME,
  });
}

function createAppMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate(
    appMenuTemplate().map((m) => ({ label: m.label, submenu: m.items })),
  ));
}

// ── 托盘 ──────────────────────────────────────────────────────
// 托盘mode刷新提为模块级——此前createTray内局部rebuildMenu仅在构建时执行一次,
// 后续mode变更(配置同步/面板切换)永不刷新, 托盘停留在硬编码'confirm'快照,
// 与sidecar上报云端的真实模式双源漂移(托盘逐条审批vs下拉自动放行)
function refreshTrayMode() {
  if (!tray || tray.isDestroyed()) return;
  // 0.3.31: 托盘右键菜单移除"连接器面板"(面板入口收敛至 文件→连接器面板,
  // 审批/目录授权事件仍自动唤起面板)
  tray.setContextMenu(Menu.buildFromTemplate(buildTrayMenuTemplate({
    mode: currentMode,
    onShowMain: () => { webWindow.show(); webWindow.focus(); },
    onQuit: () => { stopSidecar(); app.exit(0); },
  })));
  tray.setToolTip(trayTooltip(currentMode, APP_ASSISTANT_NAME));
}

function createTray() {
  const icon = nativeImage.createFromPath(path.join(__dirname, 'assets', 'tray.png'));
  tray = new Tray(icon);
  currentMode = normalizeMode(loadConfig().mode); // 初始即真实配置(此前硬编码confirm快照)
  refreshTrayMode();
  tray.on('double-click', () => { webWindow.show(); webWindow.focus(); });
}

// ── IPC(面板renderer→main) ────────────────────────────────────
ipcMain.handle('get-config', () => {
  const cfg = loadConfig();
  return {
    ...cfg, encRefresh: undefined, webUrl: DEFAULTS.webUrl, hasLogin: !!loadRefreshToken(),
    // S3常用位置快捷添加: 面板"文档/桌面"一键授权
    knownDirs: {
      documents: app.getPath('documents'),
      desktop: app.getPath('desktop'),
    },
  };
});
ipcMain.handle('pick-directory', async () => {
  const result = await dialog.showOpenDialog(panelWindow, { properties: ['openDirectory'] });
  return result.canceled ? null : result.filePaths[0];
});
// AE: Web主窗文件夹选择(工作空间"选择本地文件夹"入口, 挂主窗模态)
ipcMain.handle('web-pick-folder', async () => {
  if (!webWindow || webWindow.isDestroyed()) return null;
  const result = await dialog.showOpenDialog(webWindow, { properties: ['openDirectory'] });
  return result.canceled ? null : result.filePaths[0];
});
// AE/AL: 目录授权公共入口——追加授权目录并热更新(面板确认卡与Web主窗
// pickFolder对话框即授权共用; 对话框=用户亲自选定, 强于面板按钮确认)
function addAuthorizedDir(dir) {
  if (typeof dir !== 'string' || !dir) return false;
  const cfg = loadConfig();
  const abs = path.resolve(dir);
  if (cfg.dirs.some((d) => path.resolve(d) === abs)) return false; // 已授权去重
  const next = { ...cfg, dirs: [...cfg.dirs, abs] };
  saveConfig(next);
  if (sidecar && sidecar.stdin.writable) {
    sidecar.stdin.write(toFrame({ type: 'set_dirs', dirs: next.dirs }));
  } else {
    startSidecar(next); // 未连接: 冷启动生效
  }
  return true;
}

// AE: 会话请求目录授权确认(面板确认卡"允许"→追加授权并热更新, 复用S3链路)
ipcMain.on('allow-dirs', (_e, dir) => { addAuthorizedDir(dir); });
// AL: Web主窗pickFolder对话框即授权(免面板二次确认——系统对话框本身
// 即用户亲自选定的强授权语义, 授权后dirs热更新→前端轮询自动选定)
ipcMain.handle('web-allow-dir', (_e, dir) => addAuthorizedDir(dir));
// AQ: Web主窗本机文件快速打开(会话本地文件卡片入口)——系统默认程序打开;
// 校验绝对路径+存在性(与local_open_file实际语义一致: 打开动作走命令审批
// 而非目录限制, 此处不叠加授权目录约束), 失败回传可读错误渲染toast
ipcMain.handle('web-open-local-file', async (_e, p) => {
  if (typeof p !== 'string' || !p.trim()) return { ok: false, error: '文件路径无效' };
  const target = path.resolve(p.trim());
  try {
    const stat = fs.statSync(target);
    if (!stat.isFile() && !stat.isDirectory()) return { ok: false, error: '路径不是文件或目录' };
  } catch {
    return { ok: false, error: '文件不存在或已被移动' };
  }
  const result = await shell.openPath(target);
  if (result) return { ok: false, error: `打开失败: ${result}` };
  return { ok: true };
});
// 标题条菜单弹层(0.3.26): 自绘标题条按钮点击→原生Menu.popup在按钮下方弹出;
// 模板与原生应用菜单同源(appMenuTemplate), x为按钮左缘(窗口DIP坐标)
ipcMain.on('titlebar-menu', (_e, { id, x }) => {
  const menu = appMenuTemplate().find((m) => m.id === id);
  if (!menu || !webWindow || webWindow.isDestroyed()) return;
  Menu.buildFromTemplate(menu.items).popup({
    window: webWindow,
    x: Math.max(0, Number.isFinite(x) ? Math.round(x) : 0),
    y: TITLEBAR_HEIGHT,
  });
});
// 登录入口=打开Web主窗(与浏览器一致的SSO流程)
ipcMain.handle('login', () => { webWindow.show(); webWindow.focus(); return true; });
ipcMain.handle('logout', () => {
  accessToken = '';
  storeRefreshToken('');
  if (refreshTimer) clearInterval(refreshTimer);
  stopSidecar();
  sendToRenderer('auth-state', { loggedIn: false });
  return true;
});
ipcMain.on('save-config', (_e, partial) => {
  const cfg = loadConfig();
  // S3目录热更新: sidecar存活且连接参数(server/nodeId)未变→set_dirs帧热替换,
  // 免重启免断连(在途命令不受影响); server变更才走重启路径
  const canHotUpdate = !!sidecar
    && partial.server === cfg.server && partial.nodeId === cfg.nodeId
    && Array.isArray(partial.dirs) && partial.dirs.length;
  const next = { ...cfg, ...partial };
  delete next.hasLogin; delete next.webUrl; // 派生字段不落盘
  saveConfig(next);
  if (canHotUpdate && sidecar && sidecar.stdin.writable) {
    sidecar.stdin.write(toFrame({ type: 'set_dirs', dirs: partial.dirs }));
    // mode变更此前被热更新分支丢弃(next虽落盘但sidecar感知不到,须重启才生效)
    // ——补发set_mode帧热更(节点上行云端meta即时同步)
    if (isModeChanged(partial.mode, cfg.mode)) {
      currentMode = partial.mode;
      sidecar.stdin.write(toFrame({ type: 'set_mode', mode: partial.mode }));
      refreshTrayMode();
    }
    return; // 热更新生效(dirs_updated事件回执面板), 不重启sidecar
  }
  startSidecar(next); // 冷启动/连接参数变更: 重启生效
});
// Always-Allow规则管理(S3): 转发节点协议帧(rules结果经sidecar-event回传面板)
ipcMain.on('list-rules', () => {
  if (sidecar && sidecar.stdin.writable) {
    sidecar.stdin.write(toFrame({ type: 'list_rules' }));
  }
});
ipcMain.on('remove-rule', (_e, program) => {
  if (sidecar && sidecar.stdin.writable && typeof program === 'string' && program) {
    sidecar.stdin.write(toFrame({ type: 'remove_rule', program }));
  }
});
ipcMain.on('approve-command', (_e, { cmdId, decision }) => sendDecision(cmdId, decision));
ipcMain.on('set-mode', (_e, mode) => {
  // 非法值拒绝(防脏配置落盘); 合法切换统一"落盘+托盘刷新+帧热更"三件套
  // ——此前仅改内存+发帧, 重启后模式回退、托盘不刷新
  if (!isValidMode(mode)) return;
  currentMode = mode;
  saveConfig({ ...loadConfig(), mode });
  refreshTrayMode();
  if (sidecar && sidecar.stdin.writable) {
    sidecar.stdin.write(toFrame({ type: 'set_mode', mode }));
  }
});

// ── 应用生命周期 ──────────────────────────────────────────────
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => { webWindow.show(); webWindow.focus(); });
  app.whenReady().then(async () => {
    createWebWindow();
    createPanelWindow();
    createAppMenu(); // 中文应用菜单(需在窗口创建后调用, 菜单项引用了webWindow/panelWindow)
    createTray();
    checkForUpdates(); // 版本管理(AV轮): 匿名拉取最新版本, 落后时弹窗引导下载
    // 0.3.32登录即连接: 首轮刷新成功(静默恢复登录)即拉起sidecar, 连接器
    // 不再依赖autoStart开关(面板"启动时自动连接"兼容保留)——登录不失效、
    // 连接器不离线; 未登录时由watchWebLogin捕获登录后再拉起
    if (await startRefreshLoop()) startSidecar(loadConfig());
  });
  app.on('before-quit', () => { stopSidecar(); });
  app.on('window-all-closed', () => { /* 托盘常驻, 不退出 */ });
}
