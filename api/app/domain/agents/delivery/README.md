# domain/agents/delivery

完成核对、交付验收、JSON 清洗与失败指引。

## 目录结构

```text
delivery/
├── __init__.py  # 包入口
├── batch_verifier.py  # 批量任务完整性校验(Batch 32 / + Batch 39 英文量词/合并引导)
├── completion_gate.py  # U3 完成核对（warn）：汇总"是否还有未完成项"
├── deliverable_validator.py  # 最终交付验收器——交付防线单一入口(从补丁式到设计式)
├── deliverable_verifier.py  # 交付验证环核验器(Q2): 计划验收判据的机器核验(吸收Super-Agent投机执行精神)
├── delivery_json_sanitizer.py  # 最终答复交付JSON泄漏清洗与载荷恢复
├── failure_guidance.py  # U1 统一失败卡片的文案与动作映射（纯函数，无 IO）
└── tool_call_verifier.py  # 工具调用强制校验模块(三层判定引擎)
```

## 模块与入口

| 文件 | 职责 |
| --- | --- |
| `batch_verifier.py` | 批量任务完整性校验(Batch 32 / + Batch 39 英文量词/合并引导)；`get_consolidation_guidance(..., language)` 与 `verify_batch_completeness(step, language)` 中英输出 |
| `tool_call_verifier.py` | 工具调用强制校验模块(三层判定引擎)；`build_missing_tool_error(..., language)` 中英输出 |
| `completion_gate.py` | U3 完成核对（warn）：汇总"是否还有未完成项" |
| `deliverable_validator.py` | 最终交付验收器——交付防线单一入口(从补丁式到设计式) |
| `deliverable_verifier.py` | 交付验证环核验器(Q2): 计划验收判据的机器核验(吸收Super-Agent投机执行精神) |
| `delivery_json_sanitizer.py` | 最终答复交付JSON泄漏清洗与载荷恢复 |
| `failure_guidance.py` | U1 统一失败卡片的文案与动作映射（纯函数，无 IO）；`build_guidance`/`apply_guidance` 按 `language` 中英输出，缺省取当前执行上下文语言；`inbound_suggestion(..., language)` 按调用方请求语言返回 A2A 入站中英提示，未传时保持中文 |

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
