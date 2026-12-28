# 浏览器适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_playwright_click.py` | 浏览器点击异步路径：ref 成功点击与导航信息、过期 ref 刷新重试与失败提示、禁用元素、遮挡消除重试、text 分支与坐标点击 |
| `test_playwright_interaction_actions.py` | 浏览器交互剩余职责：索引/语义/XPath 与文本四级定位回退、祖先攀升与缓存刷新、输入三级策略与参数分支/错误映射、下拉四级容错、滚动目标与弹窗优先/窗口回退、控制台 JS 包装/超时/错误映射、基础动作日志与取消释放锁 |

测试使用最小页面替身注入点击协作者，不依赖真实 Playwright 浏览器进程。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/browser -q
```
