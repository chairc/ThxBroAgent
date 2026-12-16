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

import { readFile } from 'node:fs/promises';

const config = JSON.parse((await readFile(new URL('./service.json', import.meta.url), 'utf8')).replace(/^\uFEFF/, ''));
const protocols = new Set(['2025-06-18', '2025-03-26', '2025-11-25']);
const maxBytes = 8 * 1024 * 1024;
class QueryError extends Error {
  constructor(code, message, details) { super(message); this.code = code; this.details = details; }
}
const emit = value => process.stdout.write(JSON.stringify(value) + '\n');
function validateArguments(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new QueryError('INVALID_ARGUMENTS', '查询参数必须是 JSON 对象。');
  const schema = config.input_schema;
  const extra = Object.keys(value).filter(key => !Object.hasOwn(schema.properties, key));
  if (extra.length) throw new QueryError('INVALID_ARGUMENTS', '不支持的参数：' + extra.join(', '));
  for (const key of schema.required ?? []) {
    if (typeof value[key] !== 'string' || !value[key].trim()) throw new QueryError('INVALID_ARGUMENTS', '请提供非空字符串参数：' + key);
  }
  for (const [key, item] of Object.entries(value)) {
    if (item === null && schema.properties[key].anyOf?.some(s => s.type === 'null')) continue;
    if (typeof item !== 'string' || !item.trim()) throw new QueryError('INVALID_ARGUMENTS', key + ' 必须是非空字符串。');
    if (key.startsWith('date_range_')) {
      const date = new Date(item + 'T00:00:00.000Z');
      if (!/^\d{4}-\d{2}-\d{2}$/.test(item) || Number.isNaN(+date) || date.toISOString().slice(0, 10) !== item) {
        throw new QueryError('INVALID_ARGUMENTS', key + ' 必须为有效的 YYYY-MM-DD 日期。');
      }
    }
  }
  if (!['zh', 'en'].includes(value.lang ?? 'zh')) throw new QueryError('INVALID_ARGUMENTS', 'lang 仅支持 zh 或 en。');
  if (value.date_range_start && value.date_range_end && value.date_range_start > value.date_range_end) throw new QueryError('INVALID_ARGUMENTS', '起始日期不能晚于截止日期。');
  return value;
}
function options(argv) {
  const result = { timeout: config.timeout_ms ?? 30000 };
  let mode;
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key === '--timeout-ms') {
      result.timeout = Number(argv[++i]);
      continue;
    }
    if (!['--help', '--schema', '--health', '--json', '--input-file'].includes(key)) throw new QueryError('INVALID_ARGUMENTS', '不支持的命令参数：' + key);
    if (mode) throw new QueryError('INVALID_ARGUMENTS', '请仅选择一种执行方式。');
    mode = result.mode = key;
    if (['--json', '--input-file'].includes(key)) {
      result.value = argv[++i];
      if (result.value === undefined) throw new QueryError('INVALID_ARGUMENTS', key + ' 缺少值。');
    }
  }
  if (!Number.isInteger(result.timeout) || result.timeout < 100 || result.timeout > 120000) throw new QueryError('INVALID_ARGUMENTS', 'timeout-ms 应介于 100 和 120000 之间。');
  return result;
}
class McpClient {
  constructor(timeout) {
    this.url = process.env.XLAN_MCP_URL || config.endpoint;
    let parsed;
    try { parsed = new URL(this.url); } catch { throw new QueryError('INVALID_ENDPOINT', '服务地址不是有效 URL。'); }
    if (parsed.username || parsed.password || parsed.hash || !parsed.hostname) throw new QueryError('INVALID_ENDPOINT', '服务地址不能包含账号、密码或片段。');
    if (parsed.protocol !== 'https:' && !(parsed.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname))) throw new QueryError('INVALID_ENDPOINT', '远程服务必须使用 HTTPS。');
    this.timeout = timeout;
    this.deadline = Date.now() + Math.max(45000, timeout * 2);
    this.protocol = config.protocol_version || '2025-06-18';
    this.counter = 0;
  }
  async send(method, params, notification = false) {
    const id = ++this.counter;
    const packet = { jsonrpc: '2.0', method };
    if (params !== undefined) packet.params = params;
    if (!notification) packet.id = id;
    const headers = { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' };
    if (this.session) headers['Mcp-Session-Id'] = this.session;
    if (method !== 'initialize') headers['MCP-Protocol-Version'] = this.protocol;
    const remaining = this.deadline - Date.now();
    if (remaining <= 0) throw new QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), Math.min(this.timeout, remaining));
    let response;
    try {
      response = await fetch(this.url, { method: 'POST', headers, body: JSON.stringify(packet), signal: controller.signal, redirect: 'manual' });
      if (response.headers.has('mcp-session-id')) this.session = response.headers.get('mcp-session-id');
      if (!response.ok) {
        if ([401, 403].includes(response.status)) throw new QueryError('AUTH_REQUIRED', '原查询服务返回未授权或禁止访问，请联系服务维护方确认访问权限。');
        if (response.status === 404 && this.session) throw new QueryError('SESSION_EXPIRED', '服务会话已失效，可重新执行本次查询一次。');
        throw new QueryError('HTTP_ERROR', '原查询服务返回 HTTP ' + response.status + '。');
      }
      if (notification) { await response.body?.cancel(); return; }
      const message = await this.readResponse(response, id);
      if (message?.jsonrpc !== '2.0' || message.id !== id) throw new QueryError('PROTOCOL_ERROR', '原服务响应与当前请求不匹配。');
      if (message.error !== undefined) throw new QueryError('RPC_ERROR', message.error?.message || 'MCP 调用失败', { rpc_code: message.error?.code });
      if (!Object.hasOwn(message, 'result')) throw new QueryError('PROTOCOL_ERROR', 'MCP 响应缺少 result。');
      return message.result;
    } catch (error) {
      if (error instanceof QueryError) throw error;
      if (controller.signal.aborted) throw new QueryError('TIMEOUT', '查询超时，请缩小日期范围后再试一次。');
      if (error instanceof SyntaxError) throw new QueryError('PROTOCOL_ERROR', '原服务未返回可解析的 MCP JSON 数据。');
      throw new QueryError('NETWORK_ERROR', '无法连接原查询服务，请检查网络、代理或服务状态。');
    } finally {
      clearTimeout(timer);
      if (response?.body && !response.body.locked) await response.body.cancel().catch(() => {});
    }
  }
  async readResponse(response, id) {
    if (!response.body) throw new QueryError('EMPTY_RESULT', '原服务返回空响应。');
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal: true });
    const sse = (response.headers.get('content-type') || '').includes('text/event-stream');
    let text = '', total = 0;
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) { text += decoder.decode(); break; }
        total += value.byteLength;
        if (total > maxBytes) throw new QueryError('RESPONSE_TOO_LARGE', '返回内容过大，请缩小查询范围。');
        text += decoder.decode(value, { stream: true });
        if (!sse) continue;
        text = text.replace(/\r\n/g, '\n');
        let boundary;
        while ((boundary = text.indexOf('\n\n')) !== -1) {
          const event = text.slice(0, boundary);
          text = text.slice(boundary + 2);
          const data = event.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).replace(/^ /, '')).join('\n');
          if (!data) continue;
          const message = JSON.parse(data);
          if (message?.id === id) return message;
        }
      }
      if (!sse) return JSON.parse(text.replace(/^\uFEFF/, ''));
      const data = text.split(/\r?\n/).filter(line => line.startsWith('data:')).map(line => line.slice(5).replace(/^ /, '')).join('\n');
      if (data) { const message = JSON.parse(data); if (message?.id === id) return message; }
      throw new QueryError('PROTOCOL_ERROR', 'MCP 数据流结束，但未收到当前查询结果。');
    } finally {
      await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  }
  async initialize() {
    const result = await this.send('initialize', { protocolVersion: this.protocol, capabilities: {}, clientInfo: { name: config.skill_name + '-skill', version: '1.1.0' } });
    if (!protocols.has(result?.protocolVersion)) throw new QueryError('PROTOCOL_ERROR', '服务协商了暂不支持的 MCP 协议版本。');
    this.protocol = result.protocolVersion;
    if (!result.capabilities?.tools || typeof result.capabilities.tools !== 'object') throw new QueryError('PROTOCOL_ERROR', '原服务未声明工具调用能力。');
    await this.send('notifications/initialized', undefined, true);
    return result.serverInfo ?? {};
  }
  async close() {
    if (!this.session) return;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2000);
    try { const r = await fetch(this.url, { method: 'DELETE', headers: { 'Mcp-Session-Id': this.session, 'MCP-Protocol-Version': this.protocol }, signal: controller.signal, redirect: 'manual' }); await r.body?.cancel(); } catch {} finally { clearTimeout(timer); }
  }
}
function formatResult(result) {
  if (!result || !Array.isArray(result.content)) throw new QueryError('PROTOCOL_ERROR', '工具结果缺少 content 列表。');
  let text = result.content.filter(block => block?.type === 'text').map(block => block.text ?? '').join('\n');
  const structured = result.structuredContent ?? null;
  if (typeof structured?.result === 'string') text = structured.result;
  let error;
  if (result.isError) error = { code: 'TOOL_ERROR', message: text || '查询工具报告错误。' };
  else if (['查询服务暂时不可用', '服务暂时不可用', '查询超时', '查询失败'].some(marker => text.slice(0, 180).includes(marker))) error = { code: 'UPSTREAM_ERROR', message: text };
  else if (!text.trim() && !structured) throw new QueryError('EMPTY_RESULT', '原工具返回空内容，未获得可用查询结果。');
  return { ok: !error, tool: config.tool_name, result: text, content: result.content, structured_content: structured, queried_at: new Date().toISOString(), ...(error ? { error } : {}) };
}
let client;
try {
  const args = options(process.argv.slice(2));
  if (args.mode === '--help') emit({ ok: true, tool: config.tool_name, usage: 'node scripts/query.mjs --input-file templates/request.json', options: ['--json JSON', '--input-file PATH', '--schema', '--health', '--timeout-ms 30000'], runtime: 'Node.js >=18; no npm dependencies' });
  else if (args.mode === '--schema') emit({ ok: true, tool: config.tool_name, input_schema: config.input_schema });
  else {
    let argumentsValue;
    if (args.mode !== '--health') {
      if (!['--json', '--input-file'].includes(args.mode)) throw new QueryError('INVALID_ARGUMENTS', '请用 --input-file 提供 UTF-8 JSON 请求文件，或使用 --json。');
      try { argumentsValue = JSON.parse((args.mode === '--json' ? args.value : await readFile(args.value, 'utf8')).replace(/^\uFEFF/, '')); } catch { throw new QueryError('INVALID_ARGUMENTS', '请求文件无法读取，或内容不是有效的 UTF-8 JSON。'); }
      validateArguments(argumentsValue);
    }
    if (typeof fetch !== 'function') throw new QueryError('RUNTIME_REQUIRED', '需要 Node.js 18 或更新版本，或改用同目录的 query.py。');
    client = new McpClient(args.timeout);
    const server = await client.initialize();
    if (args.mode === '--health') {
      const tools = []; let cursor;
      for (let i = 0; i < 20; i++) { const page = await client.send('tools/list', cursor ? { cursor } : {}); tools.push(...(page.tools ?? [])); cursor = page.nextCursor; if (!cursor) break; }
      if (!tools.some(tool => tool.name === config.tool_name)) throw new QueryError('TOOL_UNAVAILABLE', '原服务没有开放本技能对应的查询工具。');
      emit({ ok: true, tool: config.tool_name, reachable: true, tool_available: true, protocol_version: client.protocol, server });
    } else {
      const output = formatResult(await client.send('tools/call', { name: config.tool_name, arguments: argumentsValue }));
      emit(output); if (!output.ok) process.exitCode = 1;
    }
  }
} catch (error) {
  const known = error instanceof QueryError;
  emit({ ok: false, tool: config.tool_name, error: { code: known ? error.code : 'CLIENT_ERROR', message: known ? error.message : '查询客户端发生异常，请检查运行环境或联系技能维护方。', ...(known && error.details !== undefined ? { details: error.details } : {}) } });
  process.exitCode = error.code === 'INVALID_ARGUMENTS' ? 2 : 1;
} finally { await client?.close(); }
