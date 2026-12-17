# 英文提示词包（en）

`../zh/` 中文母版的逐段英文改写，不增删规则；由 `resolve_prompt_pack` / `PROMPT_PACKS` 按工作语言选择。

## 目录内容

| 文件 | 对应中文母版 | 职责 |
| --- | --- | --- |
| `__init__.py` | — | 包入口与提示词导出 |
| `system.py` | `../zh/system.py` | 系统提示词核心 |
| `planner.py` | `../zh/planner.py` | 规划阶段提示词 |
| `react.py` | `../zh/react.py` | 执行阶段提示词 |

## 约束

- 中文是唯一母版：中文改动必须同提交同步本目录，并执行 `python -m app.domain.agents.prompts.registry.manifest --sync` 刷新哈希基线；未同步时门禁失败。
- `REPLY_LANGUAGE_MODE=off` 时固定使用中文包、不注入语言块，输出与改造前逐字一致。
- 机器契约标记（如 `[系统提示]`、`[执行面更新]`、`[附件技能提示: ]`）保持中文原样，不在此翻译。

## 验证

```bash
cd api
python -m pytest tests/app/domain/test_prompt_pack_parity.py -q
python -m app.domain.agents.prompts.registry.manifest
```
