import { get } from "./fetch";

/**
 * 前端功能开关快照（后端只读接口）
 *
 * 默认值纪律：只读投影类（账本/交付凭据/来源标签，不改变执行、并发或写入）
 * 默认 true；执行/并发/写入类默认 false。拉取失败时按下表回落，
 * 与后端 `_is_projection_on` 的缺省口径保持一致。
 */
export type UiFeatures = {
  failure_card: boolean;
  /** P1-3: 失败后的结构化"换路子"(只读/缩小范围/换工具链) */
  failure_approach_presets: boolean;
  wait_reason: boolean;
  completion_gate: boolean;
  task_notes: boolean;
  discovery_guide: boolean;
  group_collab_visibility: boolean;
  /** 助理层P0: 任务账本入口与页面 */
  task_ledger: boolean;
  /** 助理层P0: 会话运行中"并行新任务"入口 */
  parallel_dispatch: boolean;
  /** 助理层P0: 会话交付摘要卡 */
  delivery_evidence: boolean;
  /** P1-1: 交付凭据证据指针(每类计数可展开到具体条目) */
  delivery_evidence_pointer: boolean;
  /** P1-1: 项目级记忆（记忆页展示所属项目与筛选） */
  project_memory: boolean;
  /** P1-2: 账本父子视图（父任务展示其 Worker 子任务汇总） */
  ledger_worker_view: boolean;
  /** P0 增强: 账本展示等待原因与失败摘要 */
  ledger_signals: boolean;
  /** P1-3: 同会话排队执行(关闭时零入口、零请求) */
  queued_execution: boolean;
  /** 触发面: 运行中输入收敛(排队即时提示 / 阻止注定失败的回车) */
  session_input_trigger: boolean;
  /** 触发面: 会话草稿按会话保留(仅本机 localStorage) */
  session_draft: boolean;
  /** 反馈面: 后台会话完成主动回报(toast/通知/未读点) */
  background_completion_notify: boolean
  /** P1-4: 首页"一动手就开始"(本机作用域折叠为高级行) */
  quick_start: boolean
  /** P1-2: 账本线索来源统一标签 */
  session_origin_labels: boolean;
  /** 模型目录(数据库化模型配置): 关闭时设置页无「自定义模型」入口 */
  model_catalog: boolean;
  /** 聊天模型选择器: 关闭时输入区不渲染选择器、发送不带 model_id */
  model_chat_selector: boolean;
  tool_loading_default: "full" | "grouped";
};

export const DEFAULT_UI_FEATURES: UiFeatures = {
  failure_card: false,
  failure_approach_presets: false,
  wait_reason: false,
  completion_gate: false,
  task_notes: false,
  discovery_guide: false,
  group_collab_visibility: false,
  // 只读投影类：默认开(与后端 _is_projection_on 一致)
  task_ledger: true,
  parallel_dispatch: false,
  delivery_evidence: true,
  delivery_evidence_pointer: true,
  project_memory: false,
  ledger_worker_view: true,
  ledger_signals: false,
  queued_execution: false,
  session_input_trigger: false,
  session_draft: false,
  background_completion_notify: false,
  quick_start: false,
  session_origin_labels: true,
  model_catalog: false,
  model_chat_selector: false,
  tool_loading_default: "full",
};

export const featuresApi = {
  /** 获取前端功能开关（需登录；失败由调用方静默回落） */
  getUiFeatures: (): Promise<UiFeatures> => get<UiFeatures>("/app-config/features"),
};
