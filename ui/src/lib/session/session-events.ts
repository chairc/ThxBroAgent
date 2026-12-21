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
      // 心跳消息就地替换: 长等待期间心跳按间隔连续推送(30s/60s),若末尾已是心跳
      // 则滚动更新同一条状态行而非追加,避免堆叠多条气泡(会话b5e757f3实锤)。
      // 答案chunk不并入心跳文本(下方守卫),由 eventsToTimeline 统一过滤心跳。
      if (isHeartbeatMessage(msgData)) {
        const lastHeartbeat = prev[prev.length - 1];
        if (
          lastHeartbeat?.type === "message" &&
          isHeartbeatMessage(lastHeartbeat.data as ChatMessage)
        ) {
          return [...prev.slice(0, -1), ev];
        }
        return [...prev, ev];
      }
      const isThinking = !!msgData.is_thinking;
      const last = prev[prev.length - 1];
      const lastMsg = last?.data as ChatMessage | undefined;
      // 同类(思考/最终答案)流式消息才合并,避免二者错误交织
      // 心跳消息(正在准备运行环境)排除合并: 防止实际答案chunk追加到心跳文本后,
      // 导致 isHeartbeatMessage 误判而隐藏真实答案(eventsToTimeline 会过滤心跳)
      if (
        last?.type === "message" &&
        lastMsg?.role === "assistant" &&
        lastMsg?.is_streaming &&
        !!lastMsg?.is_thinking === isThinking &&
        !isHeartbeatMessage(lastMsg)
      ) {
        const merged: SSEEventData = {
          type: "message",
          data: {
            ...lastMsg,
            message: (lastMsg.message || "") + (msgData.message || ""),
          } as ChatMessage,
        };
        return [...prev.slice(0, -1), merged];
      }
      return [...prev, ev];
    } else if (msgData.role === "assistant" && msgData.is_final) {
      const isThinking = !!msgData.is_thinking;
      // 最终答案应替换其前一条「同类(思考/非思考)流式消息」:
      // - 非思考 is_final: 替换最终答案累积流式消息(含流式心跳)
      // - 思考 is_final: 替换思考累积流式消息(聚合为完整思考,前端 ThoughtBlock 据此折叠)
      // 中间可能夹着不进入时间线的 title 事件(直答首轮: 心跳→title→最终答案):
      // 跳过 title 回找流式消息原位替换, 避免旧心跳/流式片段残留在事件流中。
      let targetIdx = prev.length - 1;
      while (targetIdx >= 0 && prev[targetIdx].type === "title") targetIdx -= 1;
      const target = targetIdx >= 0 ? prev[targetIdx] : undefined;
      const targetMsg = target?.data as ChatMessage | undefined;
      if (
        target?.type === "message" &&
        targetMsg?.role === "assistant" &&
        targetMsg?.is_streaming &&
        !!targetMsg?.is_thinking === isThinking
      ) {
        return [...prev.slice(0, targetIdx), ev, ...prev.slice(targetIdx + 1)];
      }
      return [...prev, ev];
    }
  }
  return [...prev, ev];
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

/**
 * 将 SSE 事件列表归并为时间线展示项（顺序与设计一致）
 *
 * 软警告消息过滤: 后端在任务执行期间发送 "正在准备运行环境"/"任务执行中" 软警告消息
 * (is_streaming=true, SSE-only 不写DB)。当后续出现实际内容(step/tool/assistant)时,
 * 软警告消息应自动移除,避免残留污染对话历史。仅在无后续实际内容时保留(状态反馈)。
 */
export function eventsToTimeline(events: SSEEventData[]): TimelineItem[] {
  const list: TimelineItem[] = [];
  let lastStepId: string | null = null;
  let messageIndex = 0;
  let toolIndex = 0;
  let stepIndex = 0;
  let errorIndex = 0;
  // 当前对话轮次的本机交付文件(AQ): local_open_file成功调用累积,
  // 轮次结束(最终答案/错误)时在对应消息后渲染本地文件卡片行
  let turnLocalFiles: LocalFileRef[] = [];
  // 当前对话轮次的web交付附件(BE): local_upload_file成功调用累积, 同轮次渲染
  let turnUploadedFiles: UploadedFileRef[] = [];
  // 历史轮次已在时间线出卡过的助手交付附件(键=归一化路径/文件名):
  // 后端summarize的known_files会跨轮携带上一轮交付物, 轮次卡片只呈现本轮新增文件
  const shownDeliverableKeys = new Set<string>();
  /** 交付附件跨轮去重键: 路径优先, 缺路径回退文件名(反斜杠归一+小写) */
  const deliverableKey = (a: { filepath?: unknown; filename?: unknown }): string => {
    const normalized =
      typeof a.filepath === "string" && a.filepath
        ? a.filepath
        : typeof a.filename === "string"
          ? a.filename
          : "";
    return normalized.replace(/\\/g, "/").toLowerCase();
  };
  // 当前对话轮次的合并思考块索引(null=无活跃块,思考阶段已结束或尚未开始)
  // 同一轮次(user消息→非思考assistant消息)内的所有思考段合并为一个 ThoughtBlock,
  // 解决多段思考碎片化问题(一个会话可能产生30+段思考)
  let currentThoughtBlockIdx: number | null = null;
  // 当前对话轮次使用的技能: 后端 skill 事件(显式/选择、附件自动匹配)与
  // skill工具get_skill_guide成功调用汇总后, 挂到本轮用户提问气泡上打标
  let lastUserIdx: number | null = null;
  let turnSkills: string[] = [];
  // 本轮最后一条助手消息索引: 后端 skill_suggestion 事件到达时据此挂"可提炼"标记
  let lastAssistantIdx: number | null = null;
  // 本轮失败卡片文案: 失败路径会额外持久化一条同文案助手消息(供列表预览/未读),
  // 详情页已由失败卡片承载同样信息,命中时跳过该消息避免重复展示。
  // 仅登记"会渲染成卡片"的错误(有 hint/actions),开关关闭时保持旧行为。
  const turnErrorCardTexts = new Set<string>();

  /** 记录本轮技能名并刷新用户气泡标记(去重; 无用户气泡时仅累积) */
  const rememberSkills = (names: unknown) => {
    if (!Array.isArray(names)) return;
    let added = false;
    for (const raw of names) {
      if (typeof raw !== "string") continue;
      const name = raw.trim();
      if (!name || turnSkills.includes(name)) continue;
      turnSkills.push(name);
      added = true;
    }
    if (!added || lastUserIdx === null) return;
    const userItem = list[lastUserIdx];
    if (userItem.kind === "user") {
      list[lastUserIdx] = { ...userItem, usedSkills: [...turnSkills] };
    }
  };

  // 心跳消息过滤预扫描: 检查是否存在实际内容(step/tool/非心跳assistant消息)
  // 若存在则跳过心跳消息(正在准备运行环境),避免环境准备状态残留到对话历史
  const hasRealContent = events.some((ev) => {
    if (ev.type === "step" || ev.type === "tool") return true;
    if (ev.type === "message") {
      const msg = ev.data as ChatMessage;
      if (msg.role === "user") return true;
      if (msg.role === "assistant" && !isHeartbeatMessage(msg)) return true;
    }
    return false;
  });

  for (const ev of events) {
    switch (ev.type) {
      case "message": {
        const msg = ev.data as ChatMessage;
        // 心跳消息过滤: 存在实际内容时跳过"正在准备运行环境"心跳消息
        if (hasRealContent && isHeartbeatMessage(msg)) break;
        // Thought: 思考消息(is_thinking)合并到当前轮次的 ThoughtBlock
        // - 无活跃块: 新建块(位置=首段思考出现处,符合"思考在行动之前"心智模型)
        // - 有活跃块: 追加到该块data数组(段间在 ThoughtBlock 内用分隔线区分)
        if (msg.is_thinking) {
          // 兜底过滤存储侧回填占位符: 历史数据已落库(后端源头过滤仅对新数据生效),
          // "（历史轮次思考占位）"段直接丢弃,不入ThoughtBlock(会话73a05bda实锤)
          if ((msg.message || "").trim() === REASONING_BACKFILL_PLACEHOLDER_TEXT) break;
          if (currentThoughtBlockIdx !== null && currentThoughtBlockIdx < list.length) {
            const block = list[currentThoughtBlockIdx];
            if (block.kind === "thought") {
              // is_final到达时替换最后一条is_streaming段(去重):
              // appendEventWithStreaming仅当最后一条事件是流式思考消息时才替换,
              // 若中间插入了step/tool事件则替换失败,流式消息与is_final消息共存,
              // 导致ThoughtBlock内重复显示(部分文本+完整文本)。
              // 此处在ThoughtBlock层面兜底: is_final替换最近的is_streaming段。
              if (msg.is_final) {
                const dedupedData = [...block.data];
                for (let i = dedupedData.length - 1; i >= 0; i--) {
                  if (dedupedData[i].is_streaming) {
                    dedupedData.splice(i, 1);
                    break;
                  }
                }
                list[currentThoughtBlockIdx] = {
                  ...block,
                  data: [...dedupedData, msg],
                };
              } else {
                list[currentThoughtBlockIdx] = {
                  ...block,
                  data: [...block.data, msg],
                };
              }
              break;
            }
          }
          // 新建合并块(首段思考生成ID,后续吸收段不递增messageIndex保证ID稳定)
          // ThoughtBlock按事件自然顺序追加(step之后),不做位置前移。
          // 前端遵循后端事件流顺序展示,保持与事件实际产出顺序一致。
          const newThought: TimelineItem = {
            kind: "thought",
            id: stableId("thought", messageIndex++, String(list.length)),
            data: [msg],
          };
          list.push(newThought);
          currentThoughtBlockIdx = list.length - 1;
          break;
        }
        if (msg.role === "user") {
          // 用户消息标志新对话轮次: 结束当前思考块 + 清除 step/技能上下文
          currentThoughtBlockIdx = null;
          lastStepId = null;
          turnLocalFiles = [];
          turnSkills = [];
          lastAssistantIdx = null;
          turnErrorCardTexts.clear();

          list.push({
            kind: "user",
            id: stableId("user", messageIndex++, String(list.length)),
            data: msg,
          });
          lastUserIdx = list.length - 1;
          if (msg.attachments && msg.attachments.length > 0) {
            list.push({
              kind: "attachments",
              id: stableId("att", messageIndex, "user"),
              role: "user",
              files: msg.attachments.map(chatAttachmentToDisplay),
            });
          }
        } else if (msg.role === "assistant") {
          // 失败卡片已承载同文案信息时,跳过后端为列表预览落库的重复助手消息
          if (turnErrorCardTexts.has((msg.message || "").trim())) break;
          // 非思考 assistant 消息:
          // - is_final=true(最终答案): 本轮思考阶段结束,切断思考块合并
          // - is_final=false(执行期中间说明,如重试/等待/失败解释): 不切断,
          //   执行期思考段继续归并同一 ThoughtBlock。会话73a05bda实锤: 重试
          //   场景9条中间正文把思考块切割成6+个碎片;正确会话940e2d17执行期
          //   零正文故呈现单一思考块。切断条件对齐后两者结构一致。
          if (msg.is_final) {
            currentThoughtBlockIdx = null;
          }
          // 执行期中间说明收纳(is_final=false且步骤活跃): 这类正文(如"导出任务
          // 已创建,正在轮询")与步骤卡标题信息重复,独立条目刷主时间线造成
          // "同步新增"刷屏感(会话c7b24274实锤)。收纳至所属步骤卡notes区展示。
          // 豁免: ①ask_user提问(is_ask)——需用户回答,必须显示在主时间线;
          //       ②步骤未开始时的正文(如任务开始的需求确认)保留主时间线。
          // notify简报与LLM执行期说明同为is_final=false,均按设计收纳。
          if (!msg.is_final && !msg.is_ask && lastStepId !== null) {
            // 类型谓词收窄到step分支: 否则find返回TimelineItem联合,
            // attachments/error分支无data字段,TS 5.0.2下访问.data报错
            // (Property 'data' does not exist on type 'TimelineItem')。
            const stepEntry = [...list]
              .reverse()
              .find(
                (it): it is Extract<TimelineItem, { kind: "step" }> =>
                  it.kind === "step" && it.data.id === lastStepId
              );
            if (stepEntry) {
              if (msg.message) {
                // 重放防重(会话09b35190实锤): SSE重连/刷新补发同一notify时,
                // 同步骤(含重放期间新建的同id步骤块)内同文本说明不得重复收纳。
                // 防御性兜底,上游event_id去重失效时保证说明不翻倍。
                const duplicated = list.some(
                  (it) =>
                    it.kind === "step" &&
                    it.data.id === lastStepId &&
                    Array.isArray(it.data.notes) &&
                    it.data.notes.some((n) => n.text === msg.message)
                );
                if (!duplicated) {
                  const prevNotes = Array.isArray(stepEntry.data.notes)
                    ? stepEntry.data.notes
                    : [];
                  // 记录收纳时刻的工具数量,渲染时说明穿插在其后首个工具块上方。
                  // tools挂在step分支顶层(非data),收窄后直接读取,无需断言绕过。
                  // 替换式更新: 直接push会变异可能被多个step条目共享的数组引用
                  // (step更新透传existing.data.notes),重放场景跨块扩散翻倍。
                  stepEntry.data.notes = [
                    ...prevNotes,
                    {
                      text: msg.message,
                      toolIndex: stepEntry.tools.length,
                    },
                  ];
                }
              }
              break;
            }
          }
          // 合并连续非思考assistant消息: 后端ReAct流程可能分多条产出最终答案
          // (如正文回答 + 执行摘要), 前端应合并为一条展示,避免对话区出现
          // 连续多条assistant消息造成视觉碎片化。
          // 仅当上一条是assistant且未标记is_final(非终态)时合并,
          // is_final=true的消息作为独立段落结束(不与后续合并)。
          const lastItem = list[list.length - 1];
          if (
            lastItem &&
            lastItem.kind === "assistant" &&
            !lastItem.data.is_final
          ) {
            list[list.length - 1] = {
              ...lastItem,
              data: {
                ...msg,
                message:
                  (lastItem.data.message || "") + "\n\n" + (msg.message || ""),
              },
            };
          } else {
            list.push({
              kind: "assistant",
              id: stableId("assistant", messageIndex++, String(list.length)),
              data: msg,
            });
          }
          lastAssistantIdx = list.length - 1;
          if (msg.attachments && msg.attachments.length > 0) {
            // 轮次隔离: 历史轮次已出卡的同路径文件不再重复展示(本轮仅重写同名
            // 文件时, 文件实体仍在会话文件列表中, 可从「此任务中的所有文件」获取)
            const newAttachments = msg.attachments.filter((a) => {
              const key = deliverableKey(a);
              return !key || !shownDeliverableKeys.has(key);
            });
            for (const a of newAttachments) {
              const key = deliverableKey(a);
              if (key) shownDeliverableKeys.add(key);
            }
            if (newAttachments.length > 0) {
              list.push({
                kind: "attachments",
                id: stableId("att", messageIndex, "assistant"),
                role: "assistant",
                files: newAttachments.map(chatAttachmentToDisplay),
              });
            }
          }
          // 轮次结束(最终答案): 渲染本轮Agent在本机打开过的文件卡片(AQ)
          // + web交付附件卡片(BE); 最终消息attachments已覆盖的交付不再出
          // uploaded卡(同文件双卡去重, BG: 会话09adcb2a实证)
          if (msg.is_final && (turnLocalFiles.length > 0 || turnUploadedFiles.length > 0)) {
            if (turnLocalFiles.length > 0) {
              list.push({
                kind: "local_files",
                id: stableId("localfiles", messageIndex, String(list.length)),
                files: turnLocalFiles,
              });
              turnLocalFiles = [];
            }
            if (turnUploadedFiles.length > 0) {
              const attPaths = new Set(
                (msg.attachments || [])
                  .map((a) => (typeof a?.filepath === 'string' ? a.filepath : ''))
                  .filter(Boolean),
              )
              const attNames = new Set(
                (msg.attachments || [])
                  .map((a) => (typeof a?.filename === 'string' ? a.filename : ''))
                  .filter(Boolean),
              )
              const uncovered = turnUploadedFiles.filter(
                (f) =>
                  !attPaths.has(f.path.replace(/\\/g, '/')) &&
                  !attNames.has(f.filename),
              )
              if (uncovered.length > 0) {
                list.push({
                  kind: "uploaded_files",
                  id: stableId("uploadedfiles", messageIndex, String(list.length)),
                  files: uncovered,
                })
              }
              turnUploadedFiles = [];
            }
          }
        }
        break;
      }
      case "step": {
        const step = ev.data as StepEvent;

        // 新step标志新行动阶段: 结束当前思考块,思考块与计划步骤一一对应。
        // 会话71e76182实锤: 上一步completed已将lastStepId置null,若仅在
        // lastStepId非空且id不同时切断,下一计划的思考会误并入上一计划的
        // 思考块(步骤2/3无独立思考块,步骤1块膨胀至20段)。
        // lastStepId为null(首步/上步已完成/失败重试)同样视为新行动阶段。
        if (lastStepId !== step.id) {
          currentThoughtBlockIdx = null;
        }

        // 判断是更新现有 step 还是创建新 step
        // 关键：只有当 lastStepId === step.id 时才是同一个 step 的状态更新
        if (lastStepId !== null && lastStepId === step.id) {
          // 这是同一个 step 的状态更新（running -> completed）
          // 从后往前查找，确保找到最新的（最后一个）匹配的 step
          let existingIdx = -1;
          for (let i = list.length - 1; i >= 0; i--) {
            const item = list[i];
            if (item.kind === "step" && item.data.id === step.id) {
              existingIdx = i;
              break;
            }
          }
          
          if (existingIdx >= 0) {
            const existing = list[existingIdx];
            if (existing.kind === "step") {
              list[existingIdx] = {
                kind: "step",
                id: existing.id,
                // 保留既有notes: 收纳的动作说明挂在data上,progress/completed
                // 更新若整体替换data会静默清空全部说明(审查实锤)
                data: { ...step, notes: existing.data.notes },
                tools: existing.tools // 保留已有的 tools
              };
            }
          }
        } else {
          // 新的 step (第一次出现或新对话轮次的 step)
          // data浅拷贝: notes收纳会向data写入notes字段,直接引用事件对象会把
          // 说明污染回事件源(同一步骤事件在重放场景二次入列时携带脏notes,
          // 表现为未收纳却自带说明,会话09b35190重放复现实锤)。
          list.push({
            kind: "step",
            id: stableId("step", stepIndex++, step.id + "_" + String(list.length)),
            data: { ...step },
            tools: [], // 初始为空，tools 会在后续添加
          });
        }
        
        // 更新 lastStepId 跟踪
        // 只要 step 不是 completed/failed 状态，就保持跟踪
        if (step.status === 'completed' || step.status === 'failed') {
          lastStepId = null;
        } else {
          // running, pending 等其他状态都设置 lastStepId
          lastStepId = step.id;
        }
        
        break;
      }
      case "tool": {
        const tool = ev.data as ToolEvent;
        const toolCallId = (tool as { tool_call_id?: string }).tool_call_id;
        // 技能使用打标: Agent主动调用get_skill_guide并成功加载 →
        // 该技能实际参与了本轮回答(后端skill事件覆盖显式选择/附件匹配场景)
        if (
          tool.name === "skill" &&
          tool.function === "get_skill_guide" &&
          tool.status === "called" &&
          tool.success !== false
        ) {
          rememberSkills([(tool.args as { skill_name?: unknown })?.skill_name]);
        }
        // 本机打开交付文件累积(AQ): 去重(同路径重试/重放不重复出卡)
        const localFile = extractLocalOpenFile(tool);
        if (localFile && !turnLocalFiles.some((f) => f.path === localFile.path)) {
          turnLocalFiles.push(localFile);
        }
        // web交付附件累积(BE): 去重(同路径重试/重放不重复出卡)
        const uploadedFile = extractLocalUploadFile(tool);
        if (uploadedFile && !turnUploadedFiles.some((f) => f.path === uploadedFile.path)) {
          turnUploadedFiles.push(uploadedFile);
        }

        if (lastStepId !== null) {
          // 工具属于当前 step，添加到 step 的 tools 中
          // 重要：从后往前查找，确保找到最新的（最后一个）匹配的 step
          let stepIdx = -1;
          for (let i = list.length - 1; i >= 0; i--) {
            const item = list[i];
            if (item.kind === "step" && item.data.id === lastStepId) {
              stepIdx = i;
              break;
            }
          }
          
          if (stepIdx >= 0) {
            const step = list[stepIdx];
            if (step.kind === "step") {
              if (toolCallId != null) {
                // 检查是否已存在相同 tool_call_id 的工具（更新场景）
                const existingToolIdx = step.tools.findIndex(
                  (t) => (t as { tool_call_id?: string }).tool_call_id === toolCallId
                );
                if (existingToolIdx >= 0) {
                  // 更新现有工具(改进B: shell streaming 事件 console 累积)
                  const newTools = [...step.tools];
                  newTools[existingToolIdx] = mergeToolUpdate(step.tools[existingToolIdx], tool);
                  list[stepIdx] = { ...step, tools: newTools };
                  break;
                }
              }
              // 添加新工具
              list[stepIdx] = { ...step, tools: [...step.tools, tool] };
            }
          }
        } else {
          // 工具不属于任何 step，作为独立工具添加
          if (toolCallId != null) {
            const last = list[list.length - 1];
            if (
              last?.kind === "tool" &&
              (last.data as { tool_call_id?: string }).tool_call_id === toolCallId
            ) {
              // 更新最后一个独立工具(改进B: shell streaming 事件 console 累积)
              list[list.length - 1] = { ...last, data: mergeToolUpdate(last.data, tool) };
              break;
            }
          }
          // 添加新的独立工具
          list.push({
            kind: "tool",
            id: stableId("tool", toolIndex++, (tool.name || "") + (tool.function || "")),
            data: tool,
            timeLabel: getToolTimeLabel(tool),
          });
        }
        break;
      }
      case "title":
        break;
      case "skill": {
        // 后端技能回执: 本轮提问实际使用的技能(显式 / 选择、附件自动匹配)
        const skillData = ev.data as { skills?: unknown };
        rememberSkills(skillData?.skills);
        break;
      }
      case "skill_suggestion": {
        // 后端轻量LLM判定本轮回答值得沉淀为技能 → 标记本轮最后一条回答
        if (lastAssistantIdx !== null) {
          const assistantItem = list[lastAssistantIdx];
          if (assistantItem.kind === "assistant") {
            list[lastAssistantIdx] = { ...assistantItem, suggestExtract: true };
          }
        }
        break;
      }
      case "plan":
        // 计划卡到达=规划阶段结束: 结束当前思考块(规划思考不合并进执行思考,
        // 规划思考块已持久化,由前端改写为会话状态行展示)
        currentThoughtBlockIdx = null;
        break;
      case "wait":
      case "done":
        break;
      case "error": {
        // 处理错误事件(C1结构化: userMessage优先展示, retryable驱动重试按钮)
        const errorData = ev.data as {
          error?: string; created_at?: number; event_id?: string;
          user_message?: string; error_code?: string; retryable?: boolean;
          hint?: string; actions?: unknown;
          [key: string]: unknown;
        };
        if (errorData.error) {
          const actions = parseErrorActions(errorData.actions);
          if (errorData.hint || actions.length > 0) {
            const cardText = (errorData.user_message || errorData.error || "").trim();
            if (cardText) turnErrorCardTexts.add(cardText);
          }
          list.push({
            kind: "error",
            id: stableId("error", errorIndex++, String(list.length)),
            resumeAnchor: errorData.event_id,
            error: errorData.error,
            userMessage: errorData.user_message || undefined,
            errorCode: errorData.error_code || undefined,
            retryable: errorData.retryable === true,
            hint: typeof errorData.hint === "string" && errorData.hint ? errorData.hint : undefined,
            actions: actions.length > 0 ? actions : undefined,
            timestamp: errorData.created_at,
          });
          // 轮次以错误收场: 已打开的本机文件同样出卡(文件已在用户桌面打开)
          // + 已交付的web附件出卡(交付已入session.files, 不因错误收场丢失入口)(BE)
          if (turnLocalFiles.length > 0) {
            list.push({
              kind: "local_files",
              id: stableId("localfiles", errorIndex, String(list.length)),
              files: turnLocalFiles,
            });
            turnLocalFiles = [];
          }
          if (turnUploadedFiles.length > 0) {
            list.push({
              kind: "uploaded_files",
              id: stableId("uploadedfiles", errorIndex, String(list.length)),
              files: turnUploadedFiles,
            });
            turnUploadedFiles = [];
          }
        }
        break;
      }
      default:
        break;
    }
  }

  return list;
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
