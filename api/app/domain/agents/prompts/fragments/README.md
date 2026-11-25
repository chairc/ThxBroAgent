# domain/agents/prompts/fragments

提示词公共片段：附件、自动化、数据工具、交付、执行、技能、看门狗。

## 目录结构

```text
fragments/
├── __init__.py  # 包入口
├── attachments.py  # 附件处理提示词片段：扩展名映射、图片决策树、并行去重与技能优先级。
├── automation.py  # 自动化片段：Webhook 语义过滤与例行流程提取。
├── data_tools.py  # 数据处理与工具使用片段：字体、数据完整性、截断、压缩恢复与失败升级。
├── delivery.py  # 交付类提示词片段：自检、格式与工艺规范、交付未收口项、验收标准与期望对齐。
├── execution.py  # 执行类提示词片段：持久化、部分完成、异步决策、预算、工具选择与步骤措辞。
├── skills.py  # 技能相关片段：匹配评估、优先级与技能沉淀提取。
└── watchdog.py  # 看门狗片段：评估、纠偏、重规划、降级与终止通知模板。
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `attachments.py` | 附件处理提示词片段：扩展名映射、图片决策树、并行去重与技能优先级。 |
| `automation.py` | 自动化片段：Webhook 语义过滤与例行流程提取。 |
| `data_tools.py` | 数据处理与工具使用片段：字体、数据完整性、截断、压缩恢复与失败升级。 |
| `delivery.py` | 交付类提示词片段：自检、格式与工艺规范、交付未收口项、验收标准与期望对齐。 |
| `execution.py` | 执行类提示词片段：持久化、部分完成、异步决策、预算、工具选择与步骤措辞。 |
| `skills.py` | 技能相关片段：匹配评估、优先级与技能沉淀提取。 |
| `watchdog.py` | 看门狗片段：评估、纠偏、重规划、降级与终止通知模板。 |

## 依赖与边界

- 依赖只能向内：不得 import `application` / `interfaces` / `infrastructure` / `bootstrap`。
- 跨层能力通过 `app/domain/ports` 的 Protocol 获取；实现由组合根注入。

## 验证

```bash
cd api
python -m pytest -q
```

## 相关

- 上级结构：[api/app/README.md](../../../../README.md)
- 上层包：[domain/agents/prompts/README.md](../README.md)
