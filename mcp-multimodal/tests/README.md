# 测试

`mcp-multimodal` 的回归测试，全部为纯本地测试，不访问网络、不启动 Playwright。

```bash
cd mcp-multimodal
python -m pytest -q
```

覆盖范围：

- `test_config.py`：默认配置、YAML 加载、环境变量覆盖
- `test_file_source.py`：URL 判定与页码区间解析
- `test_tool_response.py`：统一错误响应结构
- `test_tools_registry.py`：8 个工具注册与不再特判 `browser_image`
- `test_app.py`：`/health` 健康检查
- `test_imports.py`：全包导入冒烟
