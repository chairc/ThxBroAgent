# prompts/registry

提示词包登记与中文源哈希锁：按工作语言选择 `PromptPack`，并强制中文母版与英文包同步。

## 目录结构

```text
registry/
├── __init__.py           # 包入口
├── packs.py              # PromptPack、PROMPT_PACKS、get_prompt_pack、localize_assistive_prompt
├── manifest.py           # 中文源哈希锁：收集 _ZH 单元、计算哈希、刷新基线
└── prompt_manifest.json  # 中文源哈希基线（由 manifest --sync 生成，勿手改）
```

## 模块职责

| 模块 | 职责 |
| --- | --- |
| `packs.py` | 按工作语言登记提示词包：`zh` 用 `prompts/zh`，其余语言用 `prompts/en`；`localize_assistive_prompt()` 为记忆/例程/技能蒸馏补语言块 |
| `manifest.py` | 收集中文母版（`prompts/zh`）与全部 `_ZH` 片段，计算并校验哈希；中文改动未同步英文时门禁失败 |
| `prompt_manifest.json` | 哈希基线数据，仅通过 `manifest --sync` 更新 |

## 使用约定

```python
from app.domain.agents.prompts.registry.packs import get_prompt_pack
```

```bash
cd api
# 校验中文母版是否已同步英文
python -m app.domain.agents.prompts.registry.manifest
# 英文同步完成后刷新基线
python -m app.domain.agents.prompts.registry.manifest --sync
```

- 新增语言包：在 `PROMPT_PACKS` 登记，并在 `prompts/<lang>/` 提供同结构模板。
- 修改中文母版或 `_ZH` 片段后：先同步 `_EN`，再执行 `--sync`。

## 验证

```bash
cd api
python -m pytest tests/app/domain/test_prompt_packs.py tests/app/domain/test_prompt_pack_parity.py tests/app/domain/test_prompt_pack_selection.py -q
```

## 相关

- 上级结构：[prompts/README.md](../README.md)
