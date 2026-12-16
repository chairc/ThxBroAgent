#!/usr/bin/env python
# -*- coding: utf-8 -*-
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

"""知识库二进制文档文本抽取器(Word/Excel/PPT/PDF)

设计要点:
1.OOXML(docx/xlsx/pptx)本质是ZIP+XML, 以标准库(zipfile+ElementTree)抽取文本,
  零额外依赖、确定性高; PDF使用pypdf(纯Python标准库级依赖);
2.仅面向"建立检索索引"场景: 抽取正文文本流即可, 不还原样式/表格结构;
3.所有失败路径统一抛ValueError(带人话原因), 由服务层映射为BadRequestError。
"""
import io
import re
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader

# 支持服务端抽取的二进制扩展名(小写,含点)
BINARY_EXTRACTABLE_EXTENSIONS = (".pdf", ".docx", ".xlsx", ".pptx")

# 单文件抽取的原始字节上限(防解压炸弹/超大PDF拖垮请求; 前端导入上限与此对齐,
# 抽取后的文本仍受服务层字符上限二次约束)
MAX_RAW_BYTES = 10 * 1024 * 1024

# OOXML命名空间
_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_SLIDE_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

# 连续空白压缩(段落/单元格拼接后的规范化)
_WHITESPACE_RE = re.compile(r"[ \t]+")


def is_binary_extractable(filename: str) -> bool:
    """判断文件名是否属于服务端可抽取的二进制格式

    Args:
        filename: 文件名
    """
    return filename.lower().endswith(BINARY_EXTRACTABLE_EXTENSIONS)


def extract_text(filename: str, raw: bytes) -> str:
    """按扩展名路由抽取二进制文档的纯文本

    Args:
        filename: 文件名(路由依据)
        raw: 原始文件字节

    Returns:
        抽取的纯文本(段落/行以换行拼接)

    Raises:
        ValueError: 格式不支持/文件损坏/超出大小上限
    """
    if len(raw) > MAX_RAW_BYTES:
        raise ValueError(f"文件超过{MAX_RAW_BYTES // 1024 // 1024}MB抽取上限, 请拆分后导入")
    if not raw:
        raise ValueError("文件内容为空, 无法抽取文本")

    lower = filename.lower()
    try:
        if lower.endswith(".docx"):
            text = _extract_docx(raw)
        elif lower.endswith(".xlsx"):
            text = _extract_xlsx(raw)
        elif lower.endswith(".pptx"):
            text = _extract_pptx(raw)
        elif lower.endswith(".pdf"):
            text = _extract_pdf(raw)
        else:
            raise ValueError(f"暂不支持该格式的文本抽取: {filename}")
    except ValueError:
        raise
    except zipfile.BadZipFile:
        raise ValueError(f"文件损坏或非有效的{lower[-4:].upper()}格式: {filename}")
    except Exception as e:
        raise ValueError(f"文本抽取失败({filename}): {e}")

    if not text.strip():
        raise ValueError(f"未从文件中抽取到任何文本内容: {filename}")
    return text


# ==================== OOXML通用 ====================

def _read_zip_member(zf: zipfile.ZipFile, name: str) -> str:
    """读取ZIP成员并解码XML( OOXML统一UTF-8)"""
    with zf.open(name) as f:
        return f.read().decode("utf-8", errors="replace")


def _para_text(elem, text_tag: str) -> str:
    """聚合段落元素下所有文本子节点为一段(保留词间空格语义交给原文)"""
    return "".join(t.text or "" for t in elem.iter(text_tag))


# ==================== Word (.docx) ====================

def _extract_docx(raw: bytes) -> str:
    """抽取Word正文: word/document.xml的w:p段落 → w:t文本节点"""
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        xml = _read_zip_member(zf, "word/document.xml")
    root = ElementTree.fromstring(xml)
    paragraphs = []
    for p in root.iter(f"{_WORD_NS}p"):
        line = _para_text(p, f"{_WORD_NS}t").strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


# ==================== Excel (.xlsx) ====================

def _extract_xlsx(raw: bytes) -> str:
    """抽取Excel: 共享字符串表 + 各工作表的单元格值, 行以制表符拼接"""
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = zf.namelist()
        # 1.共享字符串表(单元格类型s的值存索引, 文本集中在此)
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ElementTree.fromstring(_read_zip_member(zf, "xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(f"{_SHEET_NS}t")) for si in root]
        # 2.各工作表: 行→单元格(v为内联值或共享串索引)
        lines = []
        for name in sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            lines.append(f"[{name.rsplit('/', 1)[-1]}]")
            root = ElementTree.fromstring(_read_zip_member(zf, name))
            for row in root.iter(f"{_SHEET_NS}row"):
                cells = []
                for c in row.iter(f"{_SHEET_NS}c"):
                    v = c.find(f"{_SHEET_NS}v")
                    if v is None or v.text is None:
                        continue
                    if c.get("t") == "s":  # 共享字符串索引
                        idx = int(v.text)
                        cells.append(shared[idx] if idx < len(shared) else "")
                    else:  # 内联数值/公式结果
                        cells.append(v.text)
                if any(cell.strip() for cell in cells):
                    lines.append(_WHITESPACE_RE.sub(" ", "\t".join(cells)).strip())
    return "\n".join(lines)


# ==================== PowerPoint (.pptx) ====================

def _extract_pptx(raw: bytes) -> str:
    """抽取PPT: 各幻灯片页的a:t文本节点, 按页分块"""
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        slide_names = sorted(
            n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
        )
        blocks = []
        for i, name in enumerate(slide_names, start=1):
            root = ElementTree.fromstring(_read_zip_member(zf, name))
            lines = [
                t.text.strip()
                for t in root.iter(f"{_SLIDE_NS}t")
                if t.text and t.text.strip()
            ]
            if lines:
                blocks.append(f"[第{i}页]\n" + "\n".join(lines))
    return "\n".join(blocks)


# ==================== PDF ====================

def _extract_pdf(raw: bytes) -> str:
    """抽取PDF各页文本(pypdf, 纯Python实现)"""
    reader = PdfReader(io.BytesIO(raw))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"[第{i}页]\n{text}")
    return "\n".join(pages)