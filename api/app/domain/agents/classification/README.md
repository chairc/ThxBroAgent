# domain/agents/classification

查询意图、任务类型与技能提炼分类器。

## 目录结构

```text
classification/
├── __init__.py  # 包入口
├── query_intent_classifier.py  # 查询意图分类器(简单问题快速通道, 中英关键词并列)
├── skill_extract_judge.py  # 技能提炼建议判定
└── task_type_classifier.py  # 任务类型分类器(Batch 39 / 方向2: 工具调用预算精细化, Batch 40 / 方向4: LLM 增强)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `query_intent_classifier.py` | 查询意图分类器(简单问题快速通道)；关键词规则中英双语并列：中文子串匹配 + 英文词边界匹配，URL/文件硬信号语言无关 |
| `skill_extract_judge.py` | 技能提炼建议判定 |
| `task_type_classifier.py` | 任务类型分类器(Batch 39 / 方向2: 工具调用预算精细化, Batch 40 / 方向4: LLM 增强) |

> 语言：LLM 判定提示词（查询意图 / 任务类型 / 技能提炼建议）均按输入文本语言选择 `_ZH` / `_EN`；`REPLY_LANGUAGE_MODE=off` 固定中文母版，关键词快路径与分类结果不变。

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../README.md)
- 上层包：[domain/agents/README.md](../README.md)
