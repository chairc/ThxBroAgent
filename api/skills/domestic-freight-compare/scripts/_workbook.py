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

"""Small standard-library XLSX writer shared inside one packaged Skill."""

import html
import json
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def text(value):
    if value is None:
        return ""
    value = str(value).strip()
    if value.startswith(("=", "+", "-", "@")):
        value = "'" + value
    return value


def number(value, field, errors, required=False, minimum=None):
    if value in (None, ""):
        if required:
            errors.append("%s 必填" % field)
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        errors.append("%s 必须是有限数值" % field)
        return None
    result = float(value)
    if minimum is not None and result < minimum:
        errors.append("%s 不能小于 %s" % (field, minimum))
    return result


def date_text(value, field, errors, required=False):
    value = text(value)
    if not value:
        if required:
            errors.append("%s 必填" % field)
        return ""
    if not DATE_RE.match(value):
        errors.append("%s 必须是 YYYY-MM-DD" % field)
        return value
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        errors.append("%s 不是有效日期" % field)
    return value


def as_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date() if value else None


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("无法读取输入 JSON：%s" % exc)
    if not isinstance(data, dict):
        raise ValueError("输入 JSON 顶层必须是对象")
    return data


def col_name(index):
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def cell_xml(row, col, value, style=0):
    ref = "%s%d" % (col_name(col), row)
    if isinstance(value, bool):
        return '<c r="%s" s="%d" t="b"><v>%d</v></c>' % (ref, style, int(value))
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
        return '<c r="%s" s="%d"><v>%s</v></c>' % (ref, style, format(float(value), ".12g"))
    escaped = html.escape(text(value), quote=True)
    return '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, escaped)


def sheet_xml(rows, widths=None):
    widths = widths or []
    max_cols = max([len(r) for r in rows] or [1])
    dimension = "A1:%s%d" % (col_name(max_cols), max(len(rows), 1))
    cols = ""
    for index in range(1, max_cols + 1):
        width = widths[index - 1] if index <= len(widths) else 18
        cols += '<col min="%d" max="%d" width="%s" customWidth="1"/>' % (index, index, width)
    body = []
    for r_idx, values in enumerate(rows, start=1):
        style = 1 if r_idx == 1 else 0
        cells = "".join(cell_xml(r_idx, c_idx, value, style) for c_idx, value in enumerate(values, start=1))
        body.append('<row r="%d">%s</row>' % (r_idx, cells))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<dimension ref="%s"/><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
            '<cols>%s</cols><sheetData>%s</sheetData><autoFilter ref="%s"/>'
            '</worksheet>') % (dimension, cols, "".join(body), dimension)


def workbook_xml(names):
    sheets = "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' %
                     (html.escape(name, quote=True), i, i) for i, name in enumerate(names, start=1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>%s</sheets></workbook>') % sheets


def rels_xml(count):
    rels = "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i) for i in range(1, count + 1))
    rels += '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' % (count + 1)
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % rels


def content_types_xml(count):
    overrides = "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i for i in range(1, count + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '%s</Types>') % overrides


ROOT_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
             '</Relationships>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Arial"/></font></fonts>'
          '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF17365D"/><bgColor indexed="64"/></patternFill></fill></fills>'
          '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs>'
          '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
          '</styleSheet>')


def write_xlsx(path, sheets):
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    names = [item[0] for item in sheets]
    with zipfile.ZipFile(str(output), "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types_xml(len(sheets)))
        archive.writestr("_rels/.rels", ROOT_RELS)
        archive.writestr("xl/workbook.xml", workbook_xml(names))
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml(len(sheets)))
        archive.writestr("xl/styles.xml", STYLES)
        for index, (_, rows, widths) in enumerate(sheets, start=1):
            archive.writestr("xl/worksheets/sheet%d.xml" % index, sheet_xml(rows, widths))
    return output


def emit(summary):
    print(json.dumps(summary, ensure_ascii=False, separators=(",", ":")))
