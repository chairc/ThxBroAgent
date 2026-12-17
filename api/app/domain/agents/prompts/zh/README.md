# 中文提示词包（zh）

提示词的唯一母版；英文包 `../en/` 按本目录逐段改写。由 `resolve_prompt_pack` / `PROMPT_PACKS` 按工作语言选择。

## 目录内容

| 文件 | 职责 |
| --- | --- |
| `__init__.py` | 包入口与提示词导出 |
| `system.py` | 系统提示词核心（公共约束 + 品牌/创建方来自配置） |
| `planner.py` | 规划阶段提示词 |
| `react.py` | 执行阶段提示词 |

## 约束

- 修改本目录后必须同提交同步 `../en/`，并执行 `python -m app.domain.agents.prompts.registry.manifest --sync` 刷新哈希基线。
- 公共片段放 `../fragments/`，按类别维护中英成对常量；规划器不加载执行期扩展片段。
- 提示词正文不写批次号、会话 ID、代码常量名等开发噪声。

## 验证

```bash
cd api
python -m pytest tests/app/domain/test_prompt_pack_parity.py -q
python -m app.domain.agents.prompts.registry.manifest
```
