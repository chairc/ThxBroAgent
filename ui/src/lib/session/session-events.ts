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
 * 将 SSE 事件列表转换为时间线展示项与计划步骤
 * 与 chat 流式 / 任务详情接口的响应格式一致
 *
 * 后端事件格式为 { event: "message"|"title"|..., data: {...} }，
 * 前端统一使用 { type, data }，需先归一化。
 */

import type {
  SSEEventData,
  SSEEventType,
  ChatMessage,
  PlanStep,
  PlanEvent,
  StepEvent,
  ToolEvent,
  SessionFile,
  QueuedEventPayload,
} from "@/lib/api/types";
import { resolveClientLocale } from "@/i18n/client";
import { translate } from "@/i18n/translate";

/** 后端返回的原始事件（可能用 event 或 type 表示类型） */
type RawEvent = { event?: string; type?: string; data?: unknown };

/**
 * 存储侧reasoning回填占位符文本(与后端openai_llm.REASONING_BACKFILL_PLACEHOLDER一致)。
 * 该占位仅供LLM回放使用,出现在思考事件中即为污染(网关回显/历史数据),前端兜底丢弃。
 */
const REASONING_BACKFILL_PLACEHOLDER_TEXT = "（历史轮次思考占位）";

/**
 * 将后端单条事件转为前端 SSEEventData（统一 type + data）
 */
export function normalizeEvent(raw: RawEvent): SSEEventData | null {
  const type = (raw.type ?? raw.event) as SSEEventType | undefined;
  const data = raw.data;
  if (!type || data === undefined) return null;
  return { type, data } as SSEEventData;
}

/**
 * 将后端事件列表转为前端 SSEEventData[]
 */
export function normalizeEvents(rawList: unknown): SSEEventData[] {
  if (!Array.isArray(rawList)) return [];
  const out: SSEEventData[] = [];
  for (const raw of rawList) {
    const normalized = normalizeEvent(raw as RawEvent);
    if (normalized) out.push(normalized);
  }
  return out;
}

/** 心跳消息标识: 后端在SSE空闲期间发送的临时状态消息(is_streaming=true, SSE-only)。
 *  后续实际响应事件到达后应自动移除,避免残留在对话历史中。
 *  匹配策略: 优先检查结构化 is_heartbeat 标志(后端契约,与文案解耦防漂移);
 *  文本前缀匹配仅作兜底(兼容旧后端/历史缓存的is_streaming事件)。
 *
 *  兜底前缀须覆盖全部心跳产出点：
 *  - "正在准备运行环境"/"任务执行中": 沙箱创建/LLM执行期间软警告
 *  - "正在思考"/"Thinking, please wait": 直答链路等待心跳(中英文)
 *  - "异步任务[": task_wait 长等待心跳(文案如"异步任务[shell_xxx]仍在执行中(已等待90秒)...")
 *  - "命令仍在沙箱中执行": Shell同步收割轮询心跳(文案含动态秒数)
 *
 *  P5.1: 连接保活改由EventSourceResponse(ping=15)的SSE comment帧处理,
 *  后端不再每3秒发送MessageEvent心跳,改为每60秒发送软警告MessageEvent。
 *
 *  显示设计: 心跳不进对话时间线(eventsToTimeline过滤),由 getLatestActivityText
 *  转移到底部 ThinkingIndicator 状态行(spinner+实时等待秒数),长命令期间
 *  恰好一条滚动更新的状态反馈,命令完成随实际内容到达自动消失。 */
function isHeartbeatMessage(msg: ChatMessage): boolean {
  if (msg.role !== "assistant" || !msg.is_streaming) return false;
  if (msg.is_heartbeat === true) return true;
  const text = (msg.message ?? "").trim();
  return (
    text.startsWith("正在准备运行环境") ||
    text.startsWith("任务执行中") ||
    text.startsWith("正在思考") ||
    text.startsWith("Thinking, please wait") ||
    text.startsWith("异步任务[") ||
    text.startsWith("命令仍在沙箱中执行")
  );
}

/**
 * 将新事件合并到已有事件列表，处理流式delta聚合。
 *
 * - is_streaming=true 的 assistant 增量chunk：按 is_thinking 分组聚合
 *   - is_thinking=true（思考增量）：合并到最后一条「思考流式消息」（若存在），否则新增
 *   - is_thinking=false（最终答案增量）：合并到最后一条「非思考流式消息」（若存在），否则新增
 *   - 思考与最终答案互不合并，避免思考内容污染最终答案累积
 *   - 心跳消息(正在准备运行环境)不参与合并: 防止实际答案chunk污染心跳文本,
 *     心跳消息由 eventsToTimeline 的 hasRealContent 预扫描独立过滤
 * - is_final=true 的 assistant 最终答案：替换最后一条「非思考流式消息」（若存在），否则新增。
 *   思考消息不被最终答案替换（思考属过程性内容，独立展示）。
 *   若中间夹有不进入时间线的 title 事件，跨过它原位替换，避免流式心跳/片段残留。
 * - 其余事件：直接追加。
 *
 * 返回新数组（不修改原数组），适合 setEvents((prev) => appendEventWithStreaming(prev, ev))。
 */
export function appendEventWithStreaming(
  prev: SSEEventData[],
  ev: SSEEventData
): SSEEventData[] {
  if (ev.type === "message") {
    const msgData = ev.data as ChatMessage;
    if (msgData.role === "assistant" && msgData.is_streaming) {
      return appendStreamingAssistantMessage(prev, ev, msgData);
    }
    if (msgData.role === "assistant" && msgData.is_final) {
      return appendFinalAssistantMessage(prev, ev, msgData);
    }
  }
  return [...prev, ev];
}

/**
 * 处理 is_streaming=true 的 assistant 增量消息。
 *
 * 心跳消息就地替换末尾心跳; 其余按思考/答案同类合并, 不匹配则追加。
 */
function appendStreamingAssistantMessage(
  prev: SSEEventData[],
  ev: SSEEventData,
  msgData: ChatMessage
): SSEEventData[] {
  if (isHeartbeatMessage(msgData)) {
    return replaceLastHeartbeatOrAppend(prev, ev);
  }
  const isThinking = !!msgData.is_thinking;
  const last = prev[prev.length - 1];
  if (isMergeableStreamingEvent(last, isThinking)) {
    const merged: SSEEventData = {
      type: "message",
      data: {
        ...last.data,
        message: (last.data.message || "") + (msgData.message || ""),
      } as ChatMessage,
    };
    return [...prev.slice(0, -1), merged];
  }
  return [...prev, ev];
}

/**
 * 心跳消息就地替换: 长等待期间心跳按间隔连续推送(30s/60s), 若末尾已是心跳
 * 则滚动更新同一条状态行而非追加, 避免堆叠多条气泡(会话b5e757f3实锤)。
 * 答案chunk不并入心跳文本, 由 eventsToTimeline 统一过滤心跳。
 */
function replaceLastHeartbeatOrAppend(
  prev: SSEEventData[],
  ev: SSEEventData
): SSEEventData[] {
  const lastHeartbeat = prev[prev.length - 1];
  if (
    lastHeartbeat?.type === "message" &&
    isHeartbeatMessage(lastHeartbeat.data as ChatMessage)
  ) {
    return [...prev.slice(0, -1), ev];
  }
  return [...prev, ev];
}

/**
 * 判断末尾事件是否可与当前流式 chunk 合并。
 *
 * 同类(思考/最终答案)流式消息才合并,避免二者错误交织;
 * 心跳消息(正在准备运行环境)排除合并: 防止实际答案chunk追加到心跳文本后,
 * 导致 isHeartbeatMessage 误判而隐藏真实答案(eventsToTimeline 会过滤心跳)。
 *
 * @param last 末尾事件
 * @param isThinking 当前 chunk 是否属于思考增量
 * @returns 可合并时返回 true, 并对 last 收窄为 assistant 流式消息
 */
function isMergeableStreamingEvent(
  last: SSEEventData | undefined,
  isThinking: boolean
): last is SSEEventData & { type: "message"; data: ChatMessage } {
  if (last?.type !== "message") return false;
  const lastMsg = last.data as ChatMessage;
  return (
    lastMsg.role === "assistant" &&
    !!lastMsg.is_streaming &&
    !!lastMsg.is_thinking === isThinking &&
    !isHeartbeatMessage(lastMsg)
  );
}

/**
 * 处理 is_final=true 的 assistant 最终消息。
 *
 * 最终答案应替换其前一条「同类(思考/非思考)流式消息」:
 * - 非思考 is_final: 替换最终答案累积流式消息(含流式心跳)
 * - 思考 is_final: 替换思考累积流式消息(聚合为完整思考,前端 ThoughtBlock 据此折叠)
 * 中间可能夹着不进入时间线的 title 事件(直答首轮: 心跳→title→最终答案):
 * 跳过 title 回找流式消息原位替换, 避免旧心跳/流式片段残留在事件流中。
 */
function appendFinalAssistantMessage(
  prev: SSEEventData[],
  ev: SSEEventData,
  msgData: ChatMessage
): SSEEventData[] {
  const isThinking = !!msgData.is_thinking;
  const targetIdx = findLastNonTitleIndex(prev);
  const target = targetIdx >= 0 ? prev[targetIdx] : undefined;
  if (isReplaceableStreamingEvent(target, isThinking)) {
    return [...prev.slice(0, targetIdx), ev, ...prev.slice(targetIdx + 1)];
  }
  return [...prev, ev];
}

/** 从后往前跳过分属时间线之外的 title 事件, 返回待替换目标的下标(无则 -1) */
function findLastNonTitleIndex(prev: SSEEventData[]): number {
  let targetIdx = prev.length - 1;
  while (targetIdx >= 0 && prev[targetIdx].type === "title") targetIdx -= 1;
  return targetIdx;
}

/** 判断目标事件是否可被当前 is_final 消息原位替换(同类流式消息) */
function isReplaceableStreamingEvent(
  target: SSEEventData | undefined,
  isThinking: boolean
): boolean {
  if (target?.type !== "message") return false;
  const targetMsg = target.data as ChatMessage;
  return (
    targetMsg.role === "assistant" &&
    !!targetMsg.is_streaming &&
    !!targetMsg.is_thinking === isThinking
  );
}

/** 本地乐观事件ID前缀: 前端构造的临时事件(未持久化),服务器回显后按内容合并去重 */
const LOCAL_EVENT_ID_PREFIX = "local:";

/** 判断事件是否为本地乐观用户消息(发送即回显的临时副本) */
function isLocalUserEvent(ev: SSEEventData): boolean {
  if (ev.type !== "message") return false;
  const eventId = (ev.data as { event_id?: string }).event_id;
  return (ev.data as ChatMessage).role === "user" && typeof eventId === "string" && eventId.startsWith(LOCAL_EVENT_ID_PREFIX);
}

/** 同文消息按发送顺序逐条确认，保留尚未收到回显的副本。 */
function findLocalEcho(events: SSEEventData[], server: ChatMessage): number {
  for (let index = 0; index < events.length; index++) {
    const event = events[index];
    if (isLocalUserEvent(event) && (event.data as ChatMessage).message === server.message) {
      return index;
    }
  }
  return -1;
}

/**
 * 秒数格式化为人类可读时长(如 45秒 / 3分20秒 / 2小时5分), 按当前界面语言输出。
 * 供会话头/思考块标题的耗时展示使用。
 */
export function formatDuration(totalSeconds: number): string {
  const locale = resolveClientLocale();
  if (totalSeconds < 60) {
    return translate(locale, "common.duration.seconds", { value: totalSeconds });
  }
  const minutes = Math.floor(totalSeconds / 60);
  if (minutes < 60) {
    const seconds = totalSeconds % 60;
    return seconds > 0
      ? translate(locale, "common.duration.minutesSeconds", { minutes, seconds })
      : translate(locale, "common.duration.minutes", { minutes });
  }
  const hours = Math.floor(minutes / 60);
  const restMinutes = minutes % 60;
  return restMinutes > 0
    ? translate(locale, "common.duration.hoursMinutes", { hours, minutes: restMinutes })
    : translate(locale, "common.duration.hours", { hours });
}

/**
 * 事件时间戳 → 毫秒。后端 created_at 序列化为秒级 Unix 时间戳
 * (interfaces/schemas/event.py: int(v.timestamp())),兼容已是毫秒的输入。
 * 非法值(字符串非数字/NaN/Infinity/≤0)返回 null,调用方跳过该事件。
 */
export function eventTsToMs(value: unknown): number | null {
  const n = typeof value === "string" ? Number(value) : value;
  if (typeof n !== "number" || !Number.isFinite(n) || n <= 0) return null;
  return n < 1e11 ? n * 1000 : n;
}

/**
 * 构造本地乐观用户消息事件(发送即回显,不等后端SSE回推)。
 *
 * - event_id 用 local: 前缀标识,不与服务器事件ID冲突
 * - 不携带 attachments: 上传区在发送前已展示文件,完整附件等服务器回显补充
 * - created_at 秒级Unix时间戳, 与后端事件 created_at 同格式:
 *   该轮耗时从用户提问时刻起算, 乐观回显期间即可计时(不必等服务器回显)
 * - 服务器回显(或refresh/replay拉到持久化事件)后由 appendServerEvent/mergeServerEvents 去重
 */
export function buildLocalUserMessageEvent(message: string): SSEEventData {
  return {
    type: "message",
    data: {
      role: "user",
      message,
      event_id: `${LOCAL_EVENT_ID_PREFIX}${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      created_at: Math.floor(Date.now() / 1000),
    } as ChatMessage,
  };
}

/**
 * 排队回执文案(P1-3 queued 事件的唯一用户可读出口)
 *
 * 只在服务端确认入队后调用,不做前端预判;
 * position 非法(缺字段/0/负数/非数字)时回落为不带位次的表述。
 */
export function describeQueuedEvent(data: QueuedEventPayload | null | undefined): string {
  const locale = resolveClientLocale()
  const position = Number(data?.position)
  if (Number.isInteger(position) && position >= 1) {
    return translate(locale, 'sessions.queued.position', { position })
  }
  return translate(locale, 'sessions.queued')
}

/**
 * 事件去重键(会话09b35190实锤): REST历史事件data无event_id而SSE重放事件携带,
 * 两侧仅按event_id比对永远失配→notify等执行期message整场双份。
 * 优先SSE协议层event_id;message非流式事件回退用data.id(后端事件自增id,
 * DB与SSE同源一致,见interfaces/schemas/event.py "event_id": event.id)。
 * is_streaming分片无稳定id,返回undefined排除在去重外,避免误杀流式聚合。
 */
export function messageDedupKey(
  type: string,
  data: { event_id?: string; id?: string; is_streaming?: boolean } | undefined
): string | undefined {
  if (!data) return undefined;
  if (data.event_id) return data.event_id;
  if (type === 'message' && data.is_streaming !== true) return data.id;
  return undefined;
}

/**
 * 将服务器SSE事件并入事件列表(流式delta聚合 + 乐观副本去重)。
 *
 * 在 appendEventWithStreaming 基础上补充: 服务器回显用户消息时,
 * 移除内容一致的本地乐观副本,避免同一消息显示两次。
 */
export function appendServerEvent(prev: SSEEventData[], ev: SSEEventData): SSEEventData[] {
  if (ev.type === "message" && (ev.data as ChatMessage).role === "user") {
    const index = findLocalEcho(prev, ev.data as ChatMessage);
    if (index >= 0) {
      const next = prev.slice();
      next[index] = ev;
      return next;
    }
  }
  return appendEventWithStreaming(prev, ev);
}

/**
 * 服务器全量事件(refresh/replay)与本地乐观事件的合并。
 *
 * 以服务器列表为准,末尾保留尚未被服务器回显的乐观副本,
 * 防止refresh期间乐观回显被清空导致用户消息短暂消失。
 */
export function mergeServerEvents(prev: SSEEventData[], serverEvents: SSEEventData[]): SSEEventData[] {
  const pending = prev.filter(isLocalUserEvent);
  if (!pending.length) return serverEvents;

  // 全量快照中已见过的用户事件不参与确认。旧载荷无 ID 时按同文出现次数抵扣。
  const seen = new Set<string>();
  const legacyCounts = new Map<string, number>();
  for (const event of prev) {
    if (event.type !== "message" || isLocalUserEvent(event)) continue;
    const data = event.data as ChatMessage;
    if (data.role !== "user") continue;
    const key = messageDedupKey(event.type, data);
    if (key) seen.add(key);
    else legacyCounts.set(data.message, (legacyCounts.get(data.message) ?? 0) + 1);
  }
  for (const event of serverEvents) {
    if (event.type !== "message" || !pending.length) continue;
    const data = event.data as ChatMessage;
    if (data.role !== "user") continue;
    const key = messageDedupKey(event.type, data);
    if (key && seen.has(key)) continue;
    const count = legacyCounts.get(data.message) ?? 0;
    if (count) {
      legacyCounts.set(data.message, count - 1);
      continue;
    }
    const index = findLocalEcho(pending, data);
    if (index >= 0) pending.splice(index, 1);
  }
  return pending.length ? [...serverEvents, ...pending] : serverEvents;
}

/**
 * 提取当前最新活动状态文案(供"正在思考中"指示器展示细粒度进度)。
 *
 * 优先级(从后往前找): 心跳软警告(环境准备/任务执行中) > 最近工具调用。
 * 乐观回显用户消息后 hasRealContent 为真,心跳消息从时间线隐藏,
 * 通过此函数把状态信息转移到指示器,保持"始终有进度反馈"。
 */
export function getLatestActivityText(events: SSEEventData[]): string | null {
  for (let i = events.length - 1; i >= 0; i--) {
    const ev = events[i];
    if (ev.type === "message") {
      const msg = ev.data as ChatMessage;
      if (msg.role === "assistant" && msg.is_streaming && isHeartbeatMessage(msg)) {
        return (msg.message ?? "").trim();
      }
    }
    if (ev.type === "tool") {
      const tool = ev.data as ToolEvent;
      const locale = resolveClientLocale();
      const name = tool.function || translate(locale, "common.toolFallback");
      return translate(locale, "common.runningTool", { name });
    }
  }
  return null;
}

/** 时间线单项：用于渲染对话区的一条记录 */
export type TimelineItem =
  | { kind: "user"; id: string; data: ChatMessage; usedSkills?: string[] }
  | { kind: "attachments"; id: string; role: "user" | "assistant"; files: AttachmentFile[] }
  | { kind: "assistant"; id: string; data: ChatMessage; suggestExtract?: boolean }
  | { kind: "thought"; id: string; data: ChatMessage[] }
  | { kind: "tool"; id: string; data: ToolEvent; timeLabel?: string }
  | { kind: "step"; id: string; data: StepEvent; tools: ToolEvent[] }
  | { kind: "local_files"; id: string; files: LocalFileRef[] }
  | { kind: "uploaded_files"; id: string; files: UploadedFileRef[] }
  | {
      kind: "error";
      resumeAnchor?: string;
      id: string;
      error: string;
      /** 用户可读文案(优先展示; C1结构化错误, 缺省回落error) */
      userMessage?: string;
      /** 错误码(图标/文案分型) */
      errorCode?: string;
      /** 可重试本轮(渲染重试按钮) */
      retryable?: boolean;
      /** U1: 一句话"为什么"(空=不展示该行) */
      hint?: string;
      /** U1: 可执行动作(白名单过滤, 最多3条; 空=走旧渲染) */
      actions?: ErrorAction[];
      timestamp?: number;
    };

/** U1 失败卡片动作(与后端 ErrorAction 枚举一致) */
export type ErrorActionName =
  | "retry_turn"
  | "resume_from_here"
  | "adjust_budget"
  | "change_approach"
  | "copy_diagnostics"
  | "open_bot_list"
  | "new_session"
  | "open_plan_credits";

export type ErrorAction = {
  action: ErrorActionName;
  label?: string;
  target?: string;
};

/** U1 动作白名单: 后端新增动作时前端需同步, 未知动作静默丢弃(不渲染空按钮) */
const ERROR_ACTION_NAMES: ReadonlySet<string> = new Set<ErrorActionName>([
  "retry_turn",
  "resume_from_here",
  "adjust_budget",
  "change_approach",
  "copy_diagnostics",
  "open_bot_list",
  "new_session",
  "open_plan_credits",
]);

/**
 * 解析失败卡片的动作数组
 *
 * 只保留白名单内的动作、最多 3 条、丢弃缺字段项;
 * 非法输入返回空数组(调用方据此回退旧渲染)。
 */
export function parseErrorActions(raw: unknown): ErrorAction[] {
  if (!Array.isArray(raw)) return []
  const actions: ErrorAction[] = []
  for (const item of raw) {
    if (!item || typeof item !== "object") continue
    const record = item as Record<string, unknown>
    const name = typeof record.action === "string" ? record.action : ""
    if (!ERROR_ACTION_NAMES.has(name)) continue
    actions.push({
      action: name as ErrorActionName,
      label: typeof record.label === "string" && record.label ? record.label : undefined,
      target: typeof record.target === "string" && record.target ? record.target : undefined,
    })
    if (actions.length >= 3) break
  }
  return actions
}

/** 桌面会话本机交付文件(AQ): Agent经local_open_file打开过的文件(快速打开入口) */
export type LocalFileRef = { path: string; filename: string };

/**
 * 从工具事件提取本机打开交付文件(AQ)
 *
 * 判据: local_open_file完成调用(status=called)且执行成功(success!==false),
 * path参数为非空字符串——调用中/失败/幻觉调用均不产生卡片。
 */
export function extractLocalOpenFile(tool: ToolEvent): LocalFileRef | null {
  if (tool.function !== "local_open_file" || tool.status !== "called") return null;
  if (tool.success === false) return null;
  const raw = tool.args?.path;
  if (typeof raw !== "string" || !raw.trim()) return null;
  const path = raw.trim();
  const filename = path.split(/[\\/]/).filter(Boolean).pop() || path;
  return { path, filename };
}

/** web会话本机交付附件(BE): Agent经local_upload_file成功上传的会话附件(下载入口) */
export type UploadedFileRef = { path: string; filename: string };

/**
 * 从工具事件提取web会话交付附件(BE, 与AQ local_files同构)
 *
 * 判据: local_upload_file完成调用(status=called)且执行成功(success!==false)
 * ——交付回调完成(OSS上传+session.files登记)先于CALLED事件, path为非空字符串。
 */
export function extractLocalUploadFile(tool: ToolEvent): UploadedFileRef | null {
  if (tool.function !== "local_upload_file" || tool.status !== "called") return null;
  if (tool.success === false) return null;
  const raw = tool.args?.path;
  if (typeof raw !== "string" || !raw.trim()) return null;
  const path = raw.trim();
  const filename = path.split(/[\\/]/).filter(Boolean).pop() || path;
  return { path, filename };
}

/** 附件展示用（文件名、类型、大小等） */
export type AttachmentFile = {
  id: string;
  filename: string;
  extension: string;
  size: number;
  sizeLabel?: string;
  /** 沙箱路径(用于从会话files真相源解析最新同步状态) */
  filepath?: string;
  /** 同步状态(缺省视为SYNCED,附件卡片据此渲染状态徽标) */
  sync_status?: string;
  /** 同步失败原因(LOST/FAILED提示) */
  last_error?: string;
};

/** 从 SessionFile 转为 AttachmentFile */
export function sessionFileToAttachment(f: SessionFile): AttachmentFile {
  return {
    id: f.id,
    filename: f.filename,
    extension: f.extension,
    size: f.size,
    filepath: f.filepath,
    sync_status: f.sync_status,
    last_error: f.last_error,
  };
}

/** 用户上传原件的沙箱路径前缀(契约: sandbox_contract.SANDBOX_UPLOAD_DIR)
 *  上传原件同步到沙箱时落在该目录,LLM 生成的交付物不会存放于此,
 *  前端据此将"我上传的文件"与"AI 生成的交付物"分组展示。 */
const USER_UPLOAD_PATH_PREFIX = "/home/ubuntu/upload/";

/** 判断文件是否为用户上传原件(按沙箱路径前缀,非沙箱路径视为非上传原件) */
export function isUserUploadFile(file: { filepath?: string }): boolean {
  return typeof file.filepath === "string" && file.filepath.startsWith(USER_UPLOAD_PATH_PREFIX);
}

/** 从 ChatMessage.attachments 项转为 AttachmentFile（无 size 时用 0） */
export function chatAttachmentToDisplay(
  a: { file_id?: string; id?: string; filename: string; size?: number; filepath?: string; [key: string]: unknown }
): AttachmentFile {
  const ext = (a.filename || "").split(".").pop() || "";
  return {
    id: a.file_id || a.id || "",
    filename: a.filename || "",
    extension: ext,
    size: typeof a.size === "number" ? a.size : 0,
    filepath: typeof a.filepath === "string" ? a.filepath : undefined,
    sync_status: typeof a.sync_status === "string" ? a.sync_status : undefined,
    last_error: typeof a.last_error === "string" ? a.last_error : undefined,
  };
}

/** 同路径允许多个已同步版本。只有临时记录可由后续真实编号替换。 */
function isTemporary(file: AttachmentFile): boolean {
  return !file.id || file.sync_status === "SYNCING" || file.sync_status === "PENDING";
}

function fileIndexById(files: SessionFile[], id: string): number {
  if (!id) return -1;
  return files.findIndex(function sameVersion(file) {
    return file.id === id;
  });
}

export function upsertSessionFile(files: SessionFile[], next: SessionFile): SessionFile[] {
  const index = fileIndexById(files, next.id);
  if (index >= 0) {
    const updated = files.slice();
    updated[index] = { ...updated[index], ...next };
    return updated;
  }
  const retained = files.filter(function keepOtherVersion(file) {
    return !next.filepath || file.filepath !== next.filepath || !isTemporary(file);
  });
  return [...retained, next];
}

/** 已绑定的附件只按 ID 取状态，临时附件允许回退到同路径的最新记录。 */
export function resolveAttachmentStatus(
  file: AttachmentFile,
  sessionFiles?: SessionFile[],
): AttachmentFile {
  if (!Array.isArray(sessionFiles)) return file;
  const index = fileIndexById(sessionFiles, file.id);
  let latest = index >= 0 ? sessionFiles[index] : undefined;
  if (!latest && file.filepath && isTemporary(file)) {
    for (let i = sessionFiles.length - 1; i >= 0; i--) {
      if (sessionFiles[i].filepath === file.filepath) {
        latest = sessionFiles[i];
        break;
      }
    }
  }
  if (!latest) return file;
  return {
    ...file,
    id: latest.id || file.id,
    size: latest.size || file.size,
    sync_status: latest.sync_status,
    last_error: latest.last_error,
  };
}

function stableId(prefix: string, index: number, suffix: string): string {
  return `${prefix}-${index}-${suffix}`;
}

/** 将时间戳格式化为相对时间(按当前界面语言: 刚刚 / 2分钟前 / 昨天 ...) */
function formatTimeLabel(ts: number | string | undefined): string | undefined {
  if (ts === undefined || ts === null) return undefined;
  let t = typeof ts === "string" ? parseInt(ts, 10) : ts;
  if (Number.isNaN(t)) return undefined;
  
  // 后端返回的是秒级时间戳（10位数），需要转为毫秒级（13位数）
  if (t < 10000000000) {
    t = t * 1000;
  }
  
  const locale = resolveClientLocale();
  const now = Date.now();
  const diff = now - t;
  if (diff < 0) return translate(locale, "common.justNow");
  if (diff < 60 * 1000) return translate(locale, "common.justNow");
  if (diff < 60 * 60 * 1000) {
    return translate(locale, "common.minutesAgo", { count: Math.floor(diff / (60 * 1000)) });
  }
  if (diff < 24 * 60 * 60 * 1000) {
    return translate(locale, "common.hoursAgo", { count: Math.floor(diff / (60 * 60 * 1000)) });
  }
  if (diff < 2 * 24 * 60 * 60 * 1000) return translate(locale, "common.yesterday");
  if (diff < 7 * 24 * 60 * 60 * 1000) {
    return translate(locale, "common.daysAgo", { count: Math.floor(diff / (24 * 60 * 60 * 1000)) });
  }
  if (diff < 30 * 24 * 60 * 60 * 1000) {
    return translate(locale, "common.weeksAgo", { count: Math.floor(diff / (7 * 24 * 60 * 60 * 1000)) });
  }
  return undefined;
}

export function getToolTimeLabel(tool: ToolEvent): string | undefined {
  const ts = (tool as { timestamp?: number; created_at?: number; ts?: number }).timestamp
    ?? (tool as { created_at?: number }).created_at
    ?? (tool as { ts?: number }).ts;
  return formatTimeLabel(ts);
}

/** 从工具 content 中提取 shell console 数组(非数组返回 null) */
function extractConsoleArray(tool: ToolEvent): unknown[] | null {
  const c = tool.content as { console?: unknown } | undefined;
  if (c && Array.isArray(c.console)) return c.console as unknown[];
  return null;
}

/**
 * 合并相同 tool_call_id 的 shell 工具更新(改进B)
 * - 新事件 is_streaming=true 且已有事件也是 is_streaming: console 累积 append(中间轮询增量)
 * - 否则(CALLED 到达或非流式): 用新事件的 console replace(完整输出)
 * 非 shell 工具直接返回新事件(向后兼容,保持原覆盖语义)。
 */
function mergeToolUpdate(existing: ToolEvent, incoming: ToolEvent): ToolEvent {
  if (incoming.name !== "shell") return incoming;
  if (incoming.is_streaming && existing.is_streaming) {
    const existingConsole = extractConsoleArray(existing);
    const incomingConsole = extractConsoleArray(incoming);
    if (existingConsole && incomingConsole) {
      return { ...incoming, content: { console: [...existingConsole, ...incomingConsole] } };
    }
  }
  return incoming;
}

/** 时间线构建过程的可变状态（仅在单次 eventsToTimeline 调用内有效） */
interface TimelineState {
  list: TimelineItem[];
  lastStepId: string | null;
  messageIndex: number;
  toolIndex: number;
  stepIndex: number;
  errorIndex: number;
  turnLocalFiles: LocalFileRef[];
  turnUploadedFiles: UploadedFileRef[];
  shownDeliverableKeys: Set<string>;
  currentThoughtBlockIdx: number | null;
  lastUserIdx: number | null;
  turnSkills: string[];
  lastAssistantIdx: number | null;
  turnErrorCardTexts: Set<string>;
}

/** 错误事件载荷（兼容历史缺字段形态） */
type TimelineErrorData = {
  error?: string;
  created_at?: number;
  event_id?: string;
  user_message?: string;
  error_code?: string;
  retryable?: boolean;
  hint?: string;
  actions?: unknown;
  [key: string]: unknown;
};

function createTimelineState(): TimelineState {
  return {
    list: [],
    lastStepId: null,
    messageIndex: 0,
    toolIndex: 0,
    stepIndex: 0,
    errorIndex: 0,
    turnLocalFiles: [],
    turnUploadedFiles: [],
    shownDeliverableKeys: new Set(),
    currentThoughtBlockIdx: null,
    lastUserIdx: null,
    turnSkills: [],
    lastAssistantIdx: null,
    turnErrorCardTexts: new Set(),
  };
}

/** 交付附件跨轮去重键: 路径优先, 缺路径回退文件名(反斜杠归一+小写) */
function deliverableKey(a: { filepath?: unknown; filename?: unknown }): string {
  const normalized =
    typeof a.filepath === "string" && a.filepath
      ? a.filepath
      : typeof a.filename === "string"
        ? a.filename
        : "";
  return normalized.replace(/\\/g, "/").toLowerCase();
}

/**
 * 心跳消息过滤预扫描: 检查是否存在实际内容(step/tool/非心跳assistant/user消息)
 *
 * 若存在则跳过心跳消息(正在准备运行环境),避免环境准备状态残留到对话历史
 */
function eventsHaveRealContent(events: SSEEventData[]): boolean {
  return events.some((ev) => {
    if (ev.type === "step" || ev.type === "tool") return true;
    if (ev.type === "message") {
      const msg = ev.data as ChatMessage;
      if (msg.role === "user") return true;
      if (msg.role === "assistant" && !isHeartbeatMessage(msg)) return true;
    }
    return false;
  });
}

/** 记录本轮技能名并刷新用户气泡标记(去重; 无用户气泡时仅累积) */
function rememberSkills(state: TimelineState, names: unknown): void {
  if (!Array.isArray(names)) return;
  let added = false;
  for (const raw of names) {
    if (typeof raw !== "string") continue;
    const name = raw.trim();
    if (!name || state.turnSkills.includes(name)) continue;
    state.turnSkills.push(name);
    added = true;
  }
  if (!added || state.lastUserIdx === null) return;
  const userItem = state.list[state.lastUserIdx];
  if (userItem.kind === "user") {
    state.list[state.lastUserIdx] = { ...userItem, usedSkills: [...state.turnSkills] };
  }
}

/** 从后往前查找最新的匹配步骤条目索引 */
function findLastStepIndex(list: TimelineItem[], stepId: string): number {
  for (let i = list.length - 1; i >= 0; i--) {
    const item = list[i];
    if (item.kind === "step" && item.data.id === stepId) return i;
  }
  return -1;
}

/** 将思考消息追加/替换进思考块: is_final 到达时替换最后一条流式段(去重) */
function appendThoughtToBlock(
  block: Extract<TimelineItem, { kind: "thought" }>,
  msg: ChatMessage
): Extract<TimelineItem, { kind: "thought" }> {
  if (!msg.is_final) {
    return { ...block, data: [...block.data, msg] };
  }
  // 若中间插入了 step/tool 事件, 流式消息与 is_final 消息会共存, 此处兜底替换。
  const dedupedData = [...block.data];
  for (let i = dedupedData.length - 1; i >= 0; i--) {
    if (dedupedData[i].is_streaming) {
      dedupedData.splice(i, 1);
      break;
    }
  }
  return { ...block, data: [...dedupedData, msg] };
}

/**
 * 将思考消息合并到当前轮次的思考块
 *
 * - 无活跃块: 新建块(位置=首段思考出现处,符合"思考在行动之前"心智模型)
 * - 有活跃块: 追加到该块data数组(段间在 ThoughtBlock 内用分隔线区分)
 * - 兜底过滤存储侧回填占位符(历史数据已落库, 后端源头过滤仅对新数据生效)
 */
function appendThoughtMessage(state: TimelineState, msg: ChatMessage): void {
  if ((msg.message || "").trim() === REASONING_BACKFILL_PLACEHOLDER_TEXT) return;
  if (state.currentThoughtBlockIdx !== null && state.currentThoughtBlockIdx < state.list.length) {
    const block = state.list[state.currentThoughtBlockIdx];
    if (block.kind === "thought") {
      state.list[state.currentThoughtBlockIdx] = appendThoughtToBlock(block, msg);
      return;
    }
  }
  // 新建合并块(首段思考生成ID,后续吸收段不递增messageIndex保证ID稳定)
  state.list.push({
    kind: "thought",
    id: stableId("thought", state.messageIndex++, String(state.list.length)),
    data: [msg],
  });
  state.currentThoughtBlockIdx = state.list.length - 1;
}

/** 用户消息开启新对话轮次: 结束思考块与步骤上下文, 并追加用户/附件条目 */
function appendUserMessage(state: TimelineState, msg: ChatMessage): void {
  state.currentThoughtBlockIdx = null;
  state.lastStepId = null;
  state.turnLocalFiles = [];
  state.turnSkills = [];
  state.lastAssistantIdx = null;
  state.turnErrorCardTexts.clear();

  state.list.push({
    kind: "user",
    id: stableId("user", state.messageIndex++, String(state.list.length)),
    data: msg,
  });
  state.lastUserIdx = state.list.length - 1;
  if (msg.attachments && msg.attachments.length > 0) {
    state.list.push({
      kind: "attachments",
      id: stableId("att", state.messageIndex, "user"),
      role: "user",
      files: msg.attachments.map(chatAttachmentToDisplay),
    });
  }
}

/** 将执行期说明收纳进所属步骤的 notes, 并跳过同步骤内重复文案 */
function appendStepNote(
  state: TimelineState,
  stepEntry: Extract<TimelineItem, { kind: "step" }>,
  lastStepId: string,
  message?: string
): void {
  if (!message) return;
  // 重放防重(会话09b35190实锤): SSE重连/刷新补发同一notify时,
  // 同步骤内同文本说明不得重复收纳; 上游 event_id 去重失效时仍保证说明不翻倍。
  const duplicated = state.list.some(
    (it) =>
      it.kind === "step" &&
      it.data.id === lastStepId &&
      Array.isArray(it.data.notes) &&
      it.data.notes.some((n) => n.text === message)
  );
  if (duplicated) return;
  const prevNotes = Array.isArray(stepEntry.data.notes) ? stepEntry.data.notes : [];
  // 替换式更新: 直接 push 会变异可能被多个 step 条目共享的数组引用
  stepEntry.data.notes = [
    ...prevNotes,
    { text: message, toolIndex: stepEntry.tools.length },
  ];
}

/** 追加助手交付附件卡片, 按跨轮去重键过滤历史轮次已出卡的同路径文件 */
function appendAssistantAttachments(state: TimelineState, msg: ChatMessage): void {
  const newAttachments = (msg.attachments ?? []).filter((a) => {
    const key = deliverableKey(a);
    return !key || !state.shownDeliverableKeys.has(key);
  });
  for (const a of newAttachments) {
    const key = deliverableKey(a);
    if (key) state.shownDeliverableKeys.add(key);
  }
  if (newAttachments.length > 0) {
    state.list.push({
      kind: "attachments",
      id: stableId("att", state.messageIndex, "assistant"),
      role: "assistant",
      files: newAttachments.map(chatAttachmentToDisplay),
    });
  }
}

/** 最终答案后渲染本轮本机打开文件与未被最终消息附件覆盖的上传附件 */
function appendTurnDeliverableCardsOnFinal(state: TimelineState, msg: ChatMessage): void {
  if (state.turnLocalFiles.length > 0) {
    state.list.push({
      kind: "local_files",
      id: stableId("localfiles", state.messageIndex, String(state.list.length)),
      files: state.turnLocalFiles,
    });
    state.turnLocalFiles = [];
  }
  if (state.turnUploadedFiles.length > 0) {
    const attPaths = new Set(
      (msg.attachments || [])
        .map((a) => (typeof a?.filepath === "string" ? a.filepath : ""))
        .filter(Boolean),
    );
    const attNames = new Set(
      (msg.attachments || [])
        .map((a) => (typeof a?.filename === "string" ? a.filename : ""))
        .filter(Boolean),
    );
    const uncovered = state.turnUploadedFiles.filter(
      (f) => !attPaths.has(f.path.replace(/\\/g, "/")) && !attNames.has(f.filename),
    );
    if (uncovered.length > 0) {
      state.list.push({
        kind: "uploaded_files",
        id: stableId("uploadedfiles", state.messageIndex, String(state.list.length)),
        files: uncovered,
      });
    }
    state.turnUploadedFiles = [];
  }
}

/**
 * 助手消息处理: 失败卡片去重、思考块切割、步骤说明收纳、连续消息合并与交付附件
 *
 * - 非终态中间说明在步骤活跃时收纳进步骤 notes(豁免 is_ask 与无活跃步骤)
 * - 仅当上一条助手消息未标记 is_final 时合并, 避免对话区连续碎片消息
 */
function appendAssistantMessage(state: TimelineState, msg: ChatMessage): void {
  if (state.turnErrorCardTexts.has((msg.message || "").trim())) return;
  if (msg.is_final) {
    state.currentThoughtBlockIdx = null;
  }
  if (!msg.is_final && !msg.is_ask && state.lastStepId !== null) {
    const stepIdx = findLastStepIndex(state.list, state.lastStepId);
    const stepEntry = stepIdx >= 0 ? state.list[stepIdx] : undefined;
    if (stepEntry?.kind === "step") {
      appendStepNote(state, stepEntry, state.lastStepId, msg.message);
      return;
    }
  }
  const lastItem = state.list[state.list.length - 1];
  if (lastItem && lastItem.kind === "assistant" && !lastItem.data.is_final) {
    state.list[state.list.length - 1] = {
      ...lastItem,
      data: {
        ...msg,
        message: (lastItem.data.message || "") + "\n\n" + (msg.message || ""),
      },
    };
  } else {
    state.list.push({
      kind: "assistant",
      id: stableId("assistant", state.messageIndex++, String(state.list.length)),
      data: msg,
    });
  }
  state.lastAssistantIdx = state.list.length - 1;
  if (msg.attachments && msg.attachments.length > 0) {
    appendAssistantAttachments(state, msg);
  }
  if (msg.is_final && (state.turnLocalFiles.length > 0 || state.turnUploadedFiles.length > 0)) {
    appendTurnDeliverableCardsOnFinal(state, msg);
  }
}

/** 消息事件处理: 心跳过滤、思考块合并, 并按角色分派用户/助手消息 */
function handleMessageEvent(
  state: TimelineState,
  msg: ChatMessage,
  hasRealContent: boolean
): void {
  if (hasRealContent && isHeartbeatMessage(msg)) return;
  if (msg.is_thinking) {
    appendThoughtMessage(state, msg);
    return;
  }
  if (msg.role === "user") {
    appendUserMessage(state, msg);
  } else if (msg.role === "assistant") {
    appendAssistantMessage(state, msg);
  }
}

/** 步骤事件处理: 新步骤建卡、同 id 更新保留 notes/tools、维护活跃步骤跟踪 */
function handleStepEvent(state: TimelineState, step: StepEvent): void {
  // 新step标志新行动阶段: 结束当前思考块, 思考块与计划步骤一一对应。
  // 会话71e76182实锤: lastStepId为null(首步/上步已完成/失败重试)同样视为新行动阶段。
  if (state.lastStepId !== step.id) {
    state.currentThoughtBlockIdx = null;
  }
  if (state.lastStepId !== null && state.lastStepId === step.id) {
    const existingIdx = findLastStepIndex(state.list, step.id);
    if (existingIdx >= 0) {
      const existing = state.list[existingIdx];
      if (existing.kind === "step") {
        state.list[existingIdx] = {
          kind: "step",
          id: existing.id,
          // 保留既有 notes: progress/completed 整体替换 data 会清空已收纳说明
          data: { ...step, notes: existing.data.notes },
          tools: existing.tools,
        };
      }
    }
  } else {
    // 新的 step: data 浅拷贝, 避免 notes 收纳污染事件源(重放场景二次入列)
    state.list.push({
      kind: "step",
      id: stableId("step", state.stepIndex++, step.id + "_" + String(state.list.length)),
      data: { ...step },
      tools: [],
    });
  }
  // 只要 step 不是 completed/failed 状态, 就保持跟踪
  state.lastStepId = step.status === "completed" || step.status === "failed" ? null : step.id;
}

/** 工具事件处理: 技能打标、交付文件累积, 并按活跃步骤归属或独立出卡 */
function handleToolEvent(state: TimelineState, toolEvent: ToolEvent): void {
  const toolCallId = (toolEvent as { tool_call_id?: string }).tool_call_id;
  // 技能使用打标: Agent主动调用get_skill_guide并成功加载 → 该技能实际参与了本轮回答
  if (
    toolEvent.name === "skill" &&
    toolEvent.function === "get_skill_guide" &&
    toolEvent.status === "called" &&
    toolEvent.success !== false
  ) {
    rememberSkills(state, [(toolEvent.args as { skill_name?: unknown })?.skill_name]);
  }
  // 本机打开交付文件累积(AQ): 去重(同路径重试/重放不重复出卡)
  const localFile = extractLocalOpenFile(toolEvent);
  if (localFile && !state.turnLocalFiles.some((f) => f.path === localFile.path)) {
    state.turnLocalFiles.push(localFile);
  }
  // web交付附件累积(BE): 去重(同路径重试/重放不重复出卡)
  const uploadedFile = extractLocalUploadFile(toolEvent);
  if (uploadedFile && !state.turnUploadedFiles.some((f) => f.path === uploadedFile.path)) {
    state.turnUploadedFiles.push(uploadedFile);
  }

  if (state.lastStepId !== null) {
    // 工具属于当前 step, 添加到 step 的 tools 中(从后往前找最新匹配步骤)
    const stepIdx = findLastStepIndex(state.list, state.lastStepId);
    const stepEntry = stepIdx >= 0 ? state.list[stepIdx] : undefined;
    if (stepEntry?.kind === "step") {
      if (toolCallId != null) {
        const existingToolIdx = stepEntry.tools.findIndex(
          (t) => (t as { tool_call_id?: string }).tool_call_id === toolCallId
        );
        if (existingToolIdx >= 0) {
          // 更新现有工具(改进B: shell streaming 事件 console 累积)
          const newTools = [...stepEntry.tools];
          newTools[existingToolIdx] = mergeToolUpdate(stepEntry.tools[existingToolIdx], toolEvent);
          state.list[stepIdx] = { ...stepEntry, tools: newTools };
          return;
        }
      }
      state.list[stepIdx] = { ...stepEntry, tools: [...stepEntry.tools, toolEvent] };
    }
    return;
  }

  // 工具不属于任何 step, 作为独立工具添加/更新
  if (toolCallId != null) {
    const last = state.list[state.list.length - 1];
    if (
      last?.kind === "tool" &&
      (last.data as { tool_call_id?: string }).tool_call_id === toolCallId
    ) {
      // 更新最后一个独立工具(改进B: shell streaming 事件 console 累积)
      state.list[state.list.length - 1] = { ...last, data: mergeToolUpdate(last.data, toolEvent) };
      return;
    }
  }
  state.list.push({
    kind: "tool",
    id: stableId("tool", state.toolIndex++, (toolEvent.name || "") + (toolEvent.function || "")),
    data: toolEvent,
    timeLabel: getToolTimeLabel(toolEvent),
  });
}

/** 后端轻量LLM判定本轮回答值得沉淀为技能 → 标记本轮最后一条回答 */
function markLastAssistantSuggestion(state: TimelineState): void {
  if (state.lastAssistantIdx === null) return;
  const assistantItem = state.list[state.lastAssistantIdx];
  if (assistantItem.kind === "assistant") {
    state.list[state.lastAssistantIdx] = { ...assistantItem, suggestExtract: true };
  }
}

/**
 * 错误事件处理: 生成失败卡片, 登记同文案助手消息去重, 并输出本轮交付文件卡片
 *
 * 失败路径会额外持久化一条同文案助手消息(供列表预览/未读), 命中时跳过该消息;
 * 仅登记"会渲染成卡片"的错误(有 hint/actions), 开关关闭时保持旧行为。
 */
function handleErrorEvent(state: TimelineState, errorData: TimelineErrorData): void {
  if (!errorData.error) return;
  const actions = parseErrorActions(errorData.actions);
  if (errorData.hint || actions.length > 0) {
    const cardText = (errorData.user_message || errorData.error || "").trim();
    if (cardText) state.turnErrorCardTexts.add(cardText);
  }
  state.list.push({
    kind: "error",
    id: stableId("error", state.errorIndex++, String(state.list.length)),
    resumeAnchor: errorData.event_id,
    error: errorData.error,
    userMessage: errorData.user_message || undefined,
    errorCode: errorData.error_code || undefined,
    retryable: errorData.retryable === true,
    hint: typeof errorData.hint === "string" && errorData.hint ? errorData.hint : undefined,
    actions: actions.length > 0 ? actions : undefined,
    timestamp: errorData.created_at,
  });
  // 轮次以错误收场: 已打开的本机文件与已交付的 web 附件同样出卡
  if (state.turnLocalFiles.length > 0) {
    state.list.push({
      kind: "local_files",
      id: stableId("localfiles", state.errorIndex, String(state.list.length)),
      files: state.turnLocalFiles,
    });
    state.turnLocalFiles = [];
  }
  if (state.turnUploadedFiles.length > 0) {
    state.list.push({
      kind: "uploaded_files",
      id: stableId("uploadedfiles", state.errorIndex, String(state.list.length)),
      files: state.turnUploadedFiles,
    });
    state.turnUploadedFiles = [];
  }
}

/** 按事件类型分派时间线处理; title/wait/done 与未知事件不产生条目 */
function dispatchTimelineEvent(
  state: TimelineState,
  ev: SSEEventData,
  hasRealContent: boolean
): void {
  switch (ev.type) {
    case "message":
      handleMessageEvent(state, ev.data as ChatMessage, hasRealContent);
      break;
    case "step":
      handleStepEvent(state, ev.data as StepEvent);
      break;
    case "tool":
      handleToolEvent(state, ev.data as ToolEvent);
      break;
    case "skill":
      // 后端技能回执: 本轮提问实际使用的技能(显式选择、附件自动匹配)
      rememberSkills(state, (ev.data as { skills?: unknown } | undefined)?.skills);
      break;
    case "skill_suggestion":
      markLastAssistantSuggestion(state);
      break;
    case "plan":
      // 计划卡到达=规划阶段结束: 规划思考不合并进执行思考
      state.currentThoughtBlockIdx = null;
      break;
    case "error":
      handleErrorEvent(state, ev.data as TimelineErrorData);
      break;
    default:
      break;
  }
}

/**
 * 将 SSE 事件列表归并为时间线展示项（顺序与设计一致）
 *
 * 软警告消息过滤: 后端在任务执行期间发送 "正在准备运行环境"/"任务执行中" 软警告消息
 * (is_streaming=true, SSE-only 不写DB)。当后续出现实际内容(step/tool/assistant)时,
 * 软警告消息应自动移除,避免残留污染对话历史。仅在无后续实际内容时保留(状态反馈)。
 */
export function eventsToTimeline(events: SSEEventData[]): TimelineItem[] {
  const state = createTimelineState();
  const hasRealContent = eventsHaveRealContent(events);
  for (const ev of events) {
    dispatchTimelineEvent(state, ev, hasRealContent);
  }
  return state.list;
}

/**
 * 从事件列表中取最新的 plan 步骤，并合并其后的 step 事件状态（用于底部任务进度面板）
 *
 * 实时更新原理：
 * - plan 事件携带初始步骤列表（通常 status=pending）
 * - 后续 step 事件逐条更新步骤状态（running → completed）
 * - 本函数将两者合并，使进度面板在执行过程中实时更新
 */
export function getLatestPlanFromEvents(events: SSEEventData[]): PlanStep[] {
  let steps: PlanStep[] = [];
  let planIndex = -1;

  // 1.从后往前找到最新的 plan 事件
  for (let i = events.length - 1; i >= 0; i--) {
    const ev = events[i];
    if (ev.type === "plan") {
      const plan = ev.data as PlanEvent;
      if (plan.steps && Array.isArray(plan.steps)) {
        // 深拷贝避免修改原始事件数据
        steps = plan.steps.map((s) => ({ ...s }));
        planIndex = i;
      }
      break;
    }
  }

  if (planIndex < 0 || steps.length === 0) return steps;

  // 1.5 步骤ID唯一性兜底(生产2356ed9c实锤): 旧版后端update_plan可能落库
  // 同id重复步骤(如 id=3已完成 + id=3执行中),进度面板显示两个执行中任务;
  // 同id保留最后出现者(新规划语义),对正常计划零影响
  const lastIdxById = new Map<string, number>();
  steps.forEach((s, i) => lastIdxById.set(s.id, i));
  if (lastIdxById.size !== steps.length) {
    steps = [...lastIdxById.values()].sort((a, b) => a - b).map((i) => steps[i]);
  }

  // 2.合并 plan 事件之后的 step 事件，实时更新步骤状态
  for (let i = planIndex + 1; i < events.length; i++) {
    const ev = events[i];
    if (ev.type !== "step") continue;
    const step = ev.data as StepEvent;
    const idx = steps.findIndex((s) => s.id === step.id);
    if (idx >= 0) {
      steps[idx] = {
        ...steps[idx],
        status: step.status,
        description: step.description || steps[idx].description,
      };
    }
  }

  return steps;
}
