/**
 * 把任务推迟到当前 effect 同步阶段之后执行
 *
 * `react-hooks/set-state-in-effect` 要求 effect 内不得同步 setState：加载函数即便以
 * `await` 开头，直接调用仍会被判定为同步级联渲染。推迟到微任务后，首帧渲染完成再
 * 发起请求，用户可见行为与直接调用一致。
 *
 * Args:
 *   task: 待执行任务，可以是返回 Promise 的加载函数
 */
export function deferTask(task: () => void | Promise<void>): void {
  void Promise.resolve().then(task)
}
