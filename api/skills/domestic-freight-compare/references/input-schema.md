# 输入 JSON 结构

```json
{
  "analysis_date": "2026-09-17",
  "records": [
    {
      "record_id": "R-001",
      "subject": "运费报价A",
      "category": "任务或问题分类",
      "owner": "负责人编号A",
      "status": "处理中",
      "event_date": "2026-09-01",
      "due_date": "2026-09-10",
      "completed_date": null,
      "expected": "合同、计划、SOP或用户确认的期望值",
      "actual": "业务记录中的实际值",
      "previous_amount": 100,
      "current_amount": 125,
      "evidence": "确认记录编号",
      "source_file": "来源.xlsx",
      "source_locator": "Sheet1 第2行",
      "notes": "金额、数量、时长或比例单位"
    }
  ]
}
```

## 字段规则

- 日期使用 `YYYY-MM-DD`，未知填 `null`；`analysis_date`、`record_id`、`subject` 必填。
- `record_id` 使用脱敏稳定编号，不用姓名、手机号、房号或车牌作为唯一键。
- `expected` 必须来自合同、计划、SOP或用户明确确认的规则；没有期望值时不制造差异。
- `previous_amount`、`current_amount` 必须采用相同单位，单位写入 `notes`。
- `source_file` 与 `source_locator` 应能让人工回到原始记录；证据缺失时留空。
