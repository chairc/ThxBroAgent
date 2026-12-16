#!/usr/bin/env python3
# Copyright 2026 ThxBro Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Build a traceable authorized industry operational audit workbook."""
import argparse
import sys
from collections import Counter
from datetime import datetime
from _workbook import date_text, emit, load, number, text, write_xlsx

CONFIG = {'main_sheet': '报价对比', 'subject_label': '运费报价', 'modes': ['mismatch', 'duplicate', 'missing'], 'threshold': 5, 'boundary': '只做授权行业资料复核，不替企业执行操作或作高风险决定'}

def as_day(value):
    return datetime.strptime(value, "%Y-%m-%d").date() if value else None

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        data = load(args.input)
        errors = []
        day = date_text(data.get("analysis_date"), "analysis_date", errors, required=True)
        raw = data.get("records")
        if not isinstance(raw, list) or not raw:
            errors.append("records 必须是非空数组")
            raw = []
        records = []
        for index, item in enumerate(raw, 1):
            if not isinstance(item, dict):
                errors.append("records[%d] 必须是对象" % index)
                continue
            ctx = "records[%d]" % index
            record = {
                "record_id": text(item.get("record_id")), "subject": text(item.get("subject")),
                "category": text(item.get("category")), "owner": text(item.get("owner")),
                "status": text(item.get("status")), "event_date": date_text(item.get("event_date"), ctx + ".event_date", errors),
                "due_date": date_text(item.get("due_date"), ctx + ".due_date", errors),
                "completed_date": date_text(item.get("completed_date"), ctx + ".completed_date", errors),
                "expected": text(item.get("expected")), "actual": text(item.get("actual")),
                "current_amount": number(item.get("current_amount"), ctx + ".current_amount", errors),
                "previous_amount": number(item.get("previous_amount"), ctx + ".previous_amount", errors),
                "evidence": text(item.get("evidence")), "source_file": text(item.get("source_file")),
                "source_locator": text(item.get("source_locator")), "notes": text(item.get("notes")),
            }
            if not record["record_id"]: errors.append(ctx + ".record_id 必填")
            if not record["subject"]: errors.append(ctx + ".subject 必填")
            records.append(record)
        if errors: raise ValueError("；".join(errors))

        issues, pending, sources, results = [], [], [], []
        ids = Counter(r["record_id"] for r in records)
        subjects = Counter((r["subject"], r["category"]) for r in records)
        high = medium = low = 0
        for r in records:
            row_issues = []
            if "duplicate" in CONFIG["modes"] and (ids[r["record_id"]] > 1 or subjects[(r["subject"], r["category"])] > 1):
                row_issues.append(("R-DUP", "记录编号或对象分类重复", "中", "核对是否重复导入或属于不同周期"))
            if "missing" in CONFIG["modes"]:
                for field, label in [("category", "分类"), ("owner", "负责人"), ("status", "状态"), ("source_file", "来源文件"), ("source_locator", "来源位置")]:
                    if not r[field]: pending.append([r["record_id"], r["subject"], label + "缺失", "补充后再确认", r["source_file"], r["source_locator"]])
                if not r["evidence"]: row_issues.append(("R-EVD", "缺少完成或判断凭证", "中", "补充可回查的确认记录"))
            if "overdue" in CONFIG["modes"] and r["due_date"] and r["status"] not in ("已完成", "已关闭", "取消") and as_day(r["due_date"]) < as_day(day):
                row_issues.append(("R-DUE", "到期仍未完成", "高", "由负责人确认状态和新期限"))
            if "mismatch" in CONFIG["modes"] and r["expected"] and r["actual"] and r["expected"] != r["actual"]:
                row_issues.append(("R-MAT", "期望值与实际值不一致", "高", "回查两侧来源，不自动认定责任"))
            delta = None
            if "delta" in CONFIG["modes"] and r["current_amount"] is not None and r["previous_amount"] is not None:
                if r["previous_amount"] == 0:
                    if r["current_amount"] != 0: row_issues.append(("R-DEL", "上期为零，本期出现数值", "中", "补充新增原因和批准凭证"))
                else:
                    delta = round((r["current_amount"] - r["previous_amount"]) / abs(r["previous_amount"]) * 100, 4)
                    if abs(delta) >= CONFIG["threshold"]: row_issues.append(("R-DEL", "环比变化达到 %.2f%%" % abs(delta), "中", "补充变化原因和对应凭证"))
            if "date" in CONFIG["modes"] and r["event_date"] and r["completed_date"] and as_day(r["completed_date"]) < as_day(r["event_date"]):
                row_issues.append(("R-DAT", "完成日期早于事件日期", "高", "修正日期或补充跨期说明"))
            for rule, issue, priority, action in row_issues:
                issues.append([r["record_id"], r["subject"], rule, issue, priority, action, r["source_file"], r["source_locator"]])
                if priority == "高": high += 1
                elif priority == "中": medium += 1
                else: low += 1
            results.append([r["record_id"], r["subject"], r["category"], r["owner"], r["status"], r["due_date"], r["expected"], r["actual"], r["previous_amount"], r["current_amount"], delta, len(row_issues)])
            sources.append([r["record_id"], r["subject"], r["source_file"], r["source_locator"], r["evidence"], r["notes"]])

        sheets = [
            ("概览", [["指标", "结果", "口径"], ["分析日期", day, "用户输入"], [CONFIG["subject_label"] + "数", len(records), "records"], ["高/中/低问题", "%d/%d/%d" % (high, medium, low), "固定规则"], ["待确认项", len(pending), "缺失字段"], ["边界", CONFIG["boundary"], "不替用户作高风险决定"]], [24, 34, 70]),
            (CONFIG["main_sheet"], [["记录编号", CONFIG["subject_label"], "分类", "负责人", "状态", "到期日", "期望值", "实际值", "上期数值", "本期数值", "环比%", "问题数"]] + results, [16, 24, 18, 16, 14, 12, 20, 20, 14, 14, 12, 10]),
            ("问题清单", [["记录编号", CONFIG["subject_label"], "规则", "问题", "优先级", "建议动作", "来源", "位置"]] + (issues or [["-", "-", "-", "未发现规则命中的问题", "-", "仍需人工复核", "-", "-"]]), [16, 24, 12, 30, 10, 40, 24, 20]),
            ("待确认", [["记录编号", CONFIG["subject_label"], "缺项", "建议动作", "来源", "位置"]] + (pending or [["-", "-", "未发现必填缺项", "仍需人工确认资料范围", "-", "-"]]), [16, 24, 24, 40, 24, 20]),
            ("说明与来源", [["记录编号", CONFIG["subject_label"], "来源文件", "位置", "凭证", "备注"]] + sources + [["R-DUE", "到期未完成只表示状态待跟进，不代表失职", "", "", "", ""], ["R-MAT", "差异只表示资料记录不一致，不自动认定责任", "", "", "", ""], ["R-DEL", "变化阈值为 %.2f%%，只触发解释请求" % CONFIG["threshold"], "", "", "", ""]], [16, 24, 28, 22, 34, 34]),
        ]
        output = write_xlsx(args.output, sheets)
        emit({"ok": True, "output": str(output), "records": len(records), "issues": len(issues), "pending": len(pending), "high_priority": high, "medium_priority": medium})
    except Exception as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__": main()
