# 浏览器适配器测试

## 目录内容

| 文件 | 覆盖点 |
| --- | --- |
| `test_playwright_click.py` | 浏览器点击异步路径：ref 成功点击与导航信息、过期 ref 刷新重试与失败提示、禁用元素、遮挡消除重试、text 分支与坐标点击 |

测试使用最小页面替身注入点击协作者，不依赖真实 Playwright 浏览器进程。

## 验证

```bash
cd api
python -m pytest tests/app/infrastructure/external/browser -q
```
