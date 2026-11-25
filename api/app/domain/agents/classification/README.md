# domain/agents/classification

查询意图、任务类型与技能提炼分类器。

## 目录结构

```text
classification/
├── __init__.py  # 包入口
├── query_intent_classifier.py  # 查询意图分类器(简单问题快速通道)
├── skill_extract_judge.py  # 技能提炼建议判定
└── task_type_classifier.py  # 任务类型分类器(Batch 39 / 方向2: 工具调用预算精细化, Batch 40 / 方向4: LLM 增强)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `query_intent_classifier.py` | 查询意图分类器(简单问题快速通道) |
| `skill_extract_judge.py` | 技能提炼建议判定 |
| `task_type_classifier.py` | 任务类型分类器(Batch 39 / 方向2: 工具调用预算精细化, Batch 40 / 方向4: LLM 增强) |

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
