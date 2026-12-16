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

import { resolveClientLocale } from "@/i18n/client";
import { translate } from "@/i18n/translate";
import type { MessageKey } from "@/i18n/types";
import type { ScheduledTask } from "@/lib/api/types";

/**
 * 星期映射: 0=周一 … 6=周日
 */
const WEEK_DAY_KEYS: readonly MessageKey[] = [
  "common.weekday.mon",
  "common.weekday.tue",
  "common.weekday.wed",
  "common.weekday.thu",
  "common.weekday.fri",
  "common.weekday.sat",
  "common.weekday.sun",
];

/**
 * 将调度策略转换为当前界面语言的描述
 *
 * @param task 定时任务
 * @returns 调度描述字符串, 如 "每天 09:20" / "每周一、三 09:00" / "cron表达式"
 */
export function scheduleDesc(task: ScheduledTask): string {
  const locale = resolveClientLocale();
  const time = task.time_of_day || "09:00";
  switch (task.schedule_type) {
    case "once":
      return task.run_at
        ? translate(locale, "automation.schedule.once", { time: formatDateTime(task.run_at) })
        : translate(locale, "automation.schedule.onceNoTime");
    case "daily":
      return translate(locale, "automation.schedule.daily", { time });
    case "weekly": {
      if (!task.weekdays?.length) return translate(locale, "automation.schedule.weeklyNoDays");
      const joiner = locale === "zh-CN" ? "、" : ", ";
      const days = task.weekdays
        .map((w) => (WEEK_DAY_KEYS[w] ? translate(locale, WEEK_DAY_KEYS[w]) : String(w)))
        .join(joiner);
      return translate(locale, "automation.schedule.weekly", { days, time });
    }
    case "monthly":
      return task.day_of_month
        ? translate(locale, "automation.schedule.monthly", { day: task.day_of_month, time })
        : translate(locale, "automation.schedule.monthlyNoDay");
    case "cron":
      return translate(locale, "automation.schedule.cron", {
        expression: task.cron_expression || translate(locale, "automation.schedule.cronUnset"),
      });
    case "webhook":
      return translate(locale, "automation.schedule.webhook");
    case "mcp_event":
      return translate(locale, "automation.schedule.mcpEvent", {
        name: task.mcp_server_name || translate(locale, "automation.schedule.mcpUnbound"),
      });
    default:
      return translate(locale, "automation.schedule.unknown");
  }
}

/**
 * 格式化时间戳为本地时间字符串
 */
export function formatDateTime(isoStr: string | null): string {
  if (!isoStr) return "-";
  try {
    const d = new Date(isoStr);
    return d.toLocaleString(resolveClientLocale(), {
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
    const locale = resolveClientLocale();
    const start = new Date(startedAt).getTime();
    const end = new Date(finishedAt).getTime();
    const seconds = Math.round((end - start) / 1000);
    if (seconds < 60) return translate(locale, "common.duration.seconds", { value: seconds });
    const minutes = Math.floor(seconds / 60);
    const remainSec = seconds % 60;
    if (minutes < 60) {
      return translate(locale, "common.duration.minutesSeconds", { minutes, seconds: remainSec });
    }
    const hours = Math.floor(minutes / 60);
    const remainMin = minutes % 60;
    return translate(locale, "common.duration.hoursMinutes", { hours, minutes: remainMin });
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
  const locale = resolveClientLocale();
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);

  const groups: { label: string; items: T[] }[] = [
    { label: translate(locale, "common.today"), items: [] },
    { label: translate(locale, "common.yesterday"), items: [] },
    { label: translate(locale, "automation.schedule.earlier"), items: [] },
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
