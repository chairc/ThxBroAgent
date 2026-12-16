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

/* 渲染层(P2桌面MVP): 原生JS无框架, 状态/审批/配置/结果流 */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const STATE_LABEL = { starting: '连接中', online: '已连接', offline: '未连接' };
  const MODE_LABEL = { auto: '自动放行', confirm: '逐条审批', readonly: '只读' };
  let pendingCmd = null;
  let dirs = [];

  // ── 配置加载与目录管理 ─────────────────────────────────────
  let knownDirs = {};

  async function init() {
    const cfg = await window.appPanel.getConfig();
    $('cfg-server').value = cfg.server || '';
    $('cfg-node-id').value = cfg.nodeId || '';
    $('cfg-autostart').checked = !!cfg.autoStart;
    // 通知开关(S2): 默认全开(undefined视为true)
    $('cfg-notify-approval').checked = cfg.notify?.approval !== false;
    $('cfg-notify-task').checked = cfg.notify?.task !== false;
    $('cfg-notify-offline').checked = cfg.notify?.offline !== false;
    knownDirs = cfg.knownDirs || {};
    $('btn-add-docs').title = knownDirs.documents || '';
    $('btn-add-desktop').title = knownDirs.desktop || '';
    dirs = Array.isArray(cfg.dirs) ? cfg.dirs : [];
    renderDirs();
    if (cfg.mode) checkMode(cfg.mode);
    renderAuthState({ loggedIn: !!cfg.hasLogin });
    window.appPanel.listRules(); // S3: 拉取Always-Allow规则

    $('btn-add-dir').addEventListener('click', async () => {
      const dir = await window.appPanel.pickDirectory();
      if (dir && !dirs.includes(dir)) { dirs.push(dir); renderDirs(); }
    });
    // S3常用位置快捷添加: 我的文档/桌面一键授权(title展示实际路径)
    $('btn-add-docs').addEventListener('click', () => addKnownDir('documents'));
    $('btn-add-desktop').addEventListener('click', () => addKnownDir('desktop'));
    $('btn-save').addEventListener('click', save);
    $('btn-login').addEventListener('click', () => window.appPanel.login());
    $('btn-logout').addEventListener('click', () => window.appPanel.logout());
    document.querySelectorAll('input[name=mode]').forEach((el) =>
      el.addEventListener('change', () => window.appPanel.setMode(checkedMode())));
    window.appPanel.onAuthState(renderAuthState);
  }

  function addKnownDir(key) {
    const dir = knownDirs[key];
    if (dir && !dirs.includes(dir)) { dirs.push(dir); renderDirs(); }
  }

  // BK渲染防抖: 相同状态不重绘——主进程振荡已修, 此为防御层(事件风暴
  // 时账号卡/状态卡不再高频交替闪烁)
  let lastAuthKey = '';
  function renderAuthState(state) {
    const authKey = `${!!state.loggedIn}|${state.error || ''}`;
    if (authKey === lastAuthKey) return;
    lastAuthKey = authKey;
    const label = $('auth-state');
    if (state.loggedIn) {
      label.textContent = '已登录';
      label.style.color = '#15803d';
      $('btn-login').classList.add('hidden');
      $('btn-logout').classList.remove('hidden');
    } else {
      label.textContent = state.error ? `未登录(${state.error})` : '未登录';
      label.style.color = '';
      $('btn-login').classList.remove('hidden');
      $('btn-logout').classList.add('hidden');
    }
  }

  function checkedMode() {
    const el = document.querySelector('input[name=mode]:checked');
    return el ? el.value : 'confirm';
  }

  function checkMode(mode) {
    const el = document.querySelector(`input[name=mode][value=${mode}]`);
    if (el) el.checked = true;
  }

  function renderDirs(indexStats) {
    const list = $('dir-list');
    list.innerHTML = '';
    if (!dirs.length) {
      list.innerHTML = '<li class="muted">尚未授权任何目录</li>';
      return;
    }
    dirs.forEach((dir, i) => {
      const li = document.createElement('li');
      const span = document.createElement('span');
      span.className = 'mono';
      span.textContent = dir;
      const btn = document.createElement('button');
      btn.className = 'btn slim danger';
      btn.textContent = '移除';
      btn.addEventListener('click', () => { dirs.splice(i, 1); renderDirs(); });
      li.appendChild(span); li.appendChild(btn);
      list.appendChild(li);
    });
    // S3索引徽标: dirs_updated回执附带(首个目录卡片下追加说明行)
    if (indexStats && typeof indexStats.files === 'number') {
      const info = document.createElement('li');
      info.className = 'muted';
      info.textContent = indexStats.files > 0
        ? `文件索引: ${indexStats.files} 个${indexStats.built_at ? `(构建于 ${indexStats.built_at})` : ''}`
        : '文件索引为空(首次检索时自动重建)';
      list.appendChild(info);
    }
  }

  function save() {
    window.appPanel.saveConfig({
      server: $('cfg-server').value.trim(),
      nodeId: $('cfg-node-id').value.trim(),
      dirs,
      mode: checkedMode(),
      autoStart: $('cfg-autostart').checked,
      notify: {
        approval: $('cfg-notify-approval').checked,
        task: $('cfg-notify-task').checked,
        offline: $('cfg-notify-offline').checked,
      },
    });
  }

  // ── sidecar事件流 ──────────────────────────────────────────
  let lastStatusKey = ''; // 状态卡渲染防抖键(BK)
  window.appPanel.onSidecarEvent((event) => {
    if (event.type === 'status') {
      if (event.state === 'mode_changed' && event.mode) {
        $('mode-badge').textContent = MODE_LABEL[event.mode] || event.mode;
        checkMode(event.mode);
        return;
      }
      // S3目录热更新回执: 刷新目录卡片与索引徽标(无需重启sidecar)
      if (event.state === 'dirs_updated' && Array.isArray(event.dirs)) {
        dirs = event.dirs;
        renderDirs(event.index_stats);
        return;
      }
      // S3规则移除回执: 重新拉取规则列表
      if (event.state === 'rule_removed') {
        window.appPanel.listRules();
        return;
      }
      if (STATE_LABEL[event.state]) {
        // BK渲染防抖: 相同(state, detail)不重绘(状态卡闪烁防御层)
        const statusKey = `${event.state}|${event.error || event.node_id || ''}`;
        if (statusKey !== lastStatusKey) {
          lastStatusKey = statusKey;
          $('state-dot').className = `dot ${event.state}`;
          $('state-label').textContent = STATE_LABEL[event.state];
          $('state-detail').textContent = event.error || event.node_id || '';
        }
      }
      if (event.mode) $('mode-badge').textContent = MODE_LABEL[event.mode] || event.mode;
    } else if (event.type === 'pending_command') {
      showApproval(event);
    } else if (event.type === 'pending_dirs') {
      // AE目录授权请求: 显示确认卡(允许后allow-dirs走S3热更新链路)
      showDirRequest(event);
    } else if (event.type === 'command_result') {
      appendResult(event);
      if (pendingCmd && pendingCmd.cmd_id === event.cmd_id) hideApproval();
    } else if (event.type === 'rules') {
      renderRules(event.programs || []);
    }
  });

  // ── 目录授权请求交互(AE) ─────────────────────────────────
  let pendingDirRequest = null;

  function showDirRequest(event) {
    pendingDirRequest = event;
    $('dir-request-path').textContent = event.dir || '';
    $('dir-request-card').classList.remove('hidden');
  }

  function hideDirRequest() {
    pendingDirRequest = null;
    $('dir-request-card').classList.add('hidden');
  }

  $('btn-dirs-allow').addEventListener('click', () => {
    if (!pendingDirRequest) return;
    window.appPanel.allowDirs(pendingDirRequest.dir);
    hideDirRequest();
  });
  $('btn-dirs-deny').addEventListener('click', () => hideDirRequest());

  // ── Always-Allow规则管理(S3) ──────────────────────────────
  function renderRules(programs) {
    const box = $('rule-list');
    box.innerHTML = '';
    if (!programs.length) {
      box.innerHTML = '<span class="muted">暂无</span>';
      return;
    }
    programs.forEach((program) => {
      const chip = document.createElement('span');
      chip.className = 'mono';
      chip.style.cssText = 'display:inline-flex;align-items:center;gap:4px;border:1px solid var(--border,#ddd);border-radius:12px;padding:2px 8px;font-size:12px;';
      const name = document.createElement('span');
      name.textContent = program;
      const remove = document.createElement('button');
      remove.className = 'btn slim danger';
      remove.style.cssText = 'padding:0 6px;border:none;background:none;cursor:pointer;';
      remove.textContent = '×';
      remove.title = '移除该免审批程序';
      remove.addEventListener('click', () => window.appPanel.removeRule(program));
      chip.appendChild(name);
      chip.appendChild(remove);
      box.appendChild(chip);
    });
  }

  // ── 审批交互 ──────────────────────────────────────────────
  function showApproval(event) {
    pendingCmd = event;
    $('approval-command').textContent = event.command || '';
    $('approval-dir').textContent = `工作目录: ${event.exec_dir || '.'}`;
    $('approval-card').classList.remove('hidden');
  }

  function hideApproval() {
    pendingCmd = null;
    $('approval-card').classList.add('hidden');
  }

  function decide(decision) {
    if (!pendingCmd) return;
    window.appPanel.approveCommand(pendingCmd.cmd_id, decision);
    hideApproval();
  }

  $('btn-allow').addEventListener('click', () => decide('allow'));
  $('btn-always').addEventListener('click', () => decide('always'));
  $('btn-deny').addEventListener('click', () => decide('deny'));

  function appendResult(event) {
    const list = $('result-list');
    if (list.firstElementChild && list.firstElementChild.className === 'muted') {
      list.innerHTML = '';
    }
    const li = document.createElement('li');
    const ok = event.status === 'ok' && event.exit_code === 0;
    li.innerHTML = `<span class="tag ${ok ? 'ok' : 'fail'}">${event.status || '?'}</span>` +
      `<span class="mono" title="${(event.cmd_id || '').replace(/"/g, '')}">${event.cmd_id || ''}</span>`;
    list.prepend(li);
    while (list.children.length > 20) list.removeChild(list.lastElementChild);
  }

  document.addEventListener('DOMContentLoaded', init);
})();
