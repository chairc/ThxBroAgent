import type { ScheduledTask } from "@/lib/api/types";

/**
 * 星期映射: 0=周一 … 6=周日
 */
const WEEKDAY_NAMES = ["一", "二", "三", "四", "五", "六", "日"];

/**
 * 将调度策略转换为中文描述
 *
 * @param task 定时任务
 * @returns 调度描述字符串, 如 "每天 09:20" / "每周一、三 09:00" / "cron表达式"
 */
export function scheduleDesc(task: ScheduledTask): string {
  const time = task.time_of_day || "09:00";
  switch (task.schedule_type) {
    case "once":
      return task.run_at ? `一次性 ${formatDateTime(task.run_at)}` : "一次性(未设置时间)";
    case "daily":
      return `每天 ${time}`;
    case "weekly":
      if (!task.weekdays?.length) return "每周(未设置星期)";
      const days = task.weekdays.map((w) => `周${WEEKDAY_NAMES[w] || w}`).join("、");
      return `每${days} ${time}`;
    case "monthly":
      return task.day_of_month ? `每月${task.day_of_month}日 ${time}` : "每月(未设置日期)";
    case "cron":
      return `cron: ${task.cron_expression || "(未设置)"}`;
    case "webhook":
      return "外部事件触发(Webhook)";
    case "mcp_event":
      return `MCP服务事件(${task.mcp_server_name || "未绑定服务"})`;
    default:
      return "未知调度";
  }
}

/**
 * 格式化时间戳为本地时间字符串
 */
export function formatDateTime(isoStr: string | null): string {
  if (!isoStr) return "-";
  try {
    const d = new Date(isoStr);
    return d.toLocaleString("zh-CN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return isoStr;
  }
}

/**
 * 计算执行耗时(秒)
 */
export function durationText(startedAt: string | null, finishedAt: string | null): string {
  if (!startedAt || !finishedAt) return "-";
  try {
    const start = new Date(startedAt).getTime();
    const end = new Date(finishedAt).getTime();
    const seconds = Math.round((end - start) / 1000);
    if (seconds < 60) return `${seconds}秒`;
    const minutes = Math.floor(seconds / 60);
    const remainSec = seconds % 60;
    if (minutes < 60) return `${minutes}分${remainSec}秒`;
    const hours = Math.floor(minutes / 60);
    const remainMin = minutes % 60;
    return `${hours}小时${remainMin}分`;
  } catch {
    return "-";
  }
}

/**
 * 执行记录变更事件名(跨视图同步: 删除后通知其他视图刷新)
 */
export const TASK_EXECUTION_CHANGED_EVENT = 'task-execution:changed'

/**
 * 派发执行记录变更事件
 *
 * 在任意视图删除执行记录后调用, 其他挂载的执行历史视图监听该事件并刷新数据。
 * 使用 window CustomEvent 实现跨组件树通信, 避免引入全局状态管理依赖。
 */
export function dispatchExecutionChanged(): void {
  window.dispatchEvent(new CustomEvent(TASK_EXECUTION_CHANGED_EVENT))
}

/**
 * 按日期分组执行历史(今天/昨天/更早)
 */
export function groupByDate<T extends { started_at: string | null }>(
  executions: T[],
): { label: string; items: T[] }[] {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);

  const groups: { label: string; items: T[] }[] = [
    { label: "今天", items: [] },
    { label: "昨天", items: [] },
    { label: "更早", items: [] },
  ];

  for (const exec of executions) {
    if (!exec.started_at) {
      groups[2].items.push(exec);
      continue;
    }
    const d = new Date(exec.started_at);
    d.setHours(0, 0, 0, 0);
    if (d.getTime() === today.getTime()) {
      groups[0].items.push(exec);
    } else if (d.getTime() === yesterday.getTime()) {
      groups[1].items.push(exec);
    } else {
      groups[2].items.push(exec);
    }
  }

  return groups.filter((g) => g.items.length > 0);
}
