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

"""文件工具

提供沙箱内文件读写、列表、搜索与内容读取能力。
"""
import hashlib
import logging
import posixpath
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from app.domain.files.media.image_types import is_supported_image
from app.domain.ports.sandbox.sandbox import Sandbox
from app.domain.agents.language import active_language, pick_localized
from app.domain.agents.models.tool_result import ToolResult
from app.domain.agents.tools.base import BaseTool, tool

if TYPE_CHECKING:
    from app.domain.ports.media.image_compressor import IImageCompressor

logger = logging.getLogger(__name__)


# === find_files 路径验证常量 ===
# 系统目录黑名单：禁止从这些目录发起扫描
# 根因：会话 f2611353 卡死 — LLM 调用 find_files(dir_path="/", glob_pattern="**/pptxgenjs.md")
# 导致 sandbox glob.glob('/**/...') 进入 /proc /sys 虚拟文件系统挂起
_FORBIDDEN_SCAN_ROOTS = frozenset({
    "/", "/proc", "/sys", "/dev", "/boot", "/etc", "/usr", "/var",
    "/run", "/snap", "/lib", "/lib32", "/lib64", "/libx32", "/sbin", "/bin",
})

# 允许扫描的工作区目录提示（用于错误消息引导 LLM 修正路径）
_ALLOWED_WORKSPACE_HINTS = "/home /workspace /sandbox /tmp /root /opt"

# view_image 单图大小上限(字节): 超大位图全量解码浪费内存与上下文,
# 引导LLM先压缩再查看(与附件直发的_FALLBACK_MAX_BYTES同量级防御)
_VIEW_IMAGE_MAX_BYTES = 20 * 1024 * 1024


class FileTool(BaseTool):
    """文件工具箱"""
    name: str = "file"

    def __init__(
            self,
            sandbox: Sandbox,
            image_compressor: Optional["IImageCompressor"] = None,
    ) -> None:
        """构造函数，完成文件工具箱初始化

        Args:
            sandbox: 沙箱
            image_compressor: 图片压缩器(由组合根注入; None 时 view_image 返回失败)
        """
        super().__init__()
        self.sandbox = sandbox
        self._image_compressor = image_compressor
        # 同内容写入指纹表(任务级): filepath → 写入参数指纹
        # 根治LLM重复循环: 会话dd7cddc1对同一蓝本以相同内容写入12次,浪费12轮token
        self._write_fingerprints: Dict[str, str] = {}

    @staticmethod
    def _normalize_write_file_items(
            items: Optional[List[Dict[str, Any]]],
            filepath: Optional[str],
            content: Optional[str],
    ) -> tuple[Optional[str], Optional[str]]:
        """规范化 write_file 调用参数 - 兼容 LLM 误传 items 数组格式

        LLM 偶尔会将 write_file 参数误传为:
            {"items": [{"filepath": "...", "content": "..."}]}
        而非标准的扁平格式:
            {"filepath": "...", "content": "..."}

        本方法从 items 数组中提取首个 filepath 并合并所有 content,
        与已传入的 filepath/content 取优先级(扁平参数优先)。

        Args:
            items: LLM 误传的 items 数组(可为 None)
            filepath: 已传入的 filepath(可为 None)
            content: 已传入的 content(可为 None)

        Returns:
            (filepath, content) 二元组,缺失时对应位置为 None
        """
        # 扁平参数优先,无需规范化
        if filepath and content is not None:
            return filepath, content

        # 无 items 数组,返回原值
        if not items or not isinstance(items, list):
            return filepath, content

        logger.warning(
            f"write_file received items array format (non-standard flat arguments), "
            f"auto-normalized to extract (filepath+content), items length={len(items)}"
        )

        # 从 items 数组提取首个 filepath
        normalized_filepath = filepath
        if not normalized_filepath:
            for item in items:
                if isinstance(item, dict) and item.get("filepath"):
                    normalized_filepath = str(item["filepath"])
                    break

        # 合并所有 content(若扁平 content 已存在则优先,否则合并 items 中的 content)
        normalized_content = content
        if normalized_content is None:
            content_parts: List[str] = []
            for item in items:
                if isinstance(item, dict) and item.get("content") is not None:
                    content_parts.append(str(item["content"]))
            if content_parts:
                normalized_content = "\n".join(content_parts)

        return normalized_filepath, normalized_content

    @tool(
        name="read_file",
        description="读取文件内容。用于检查文件内容、分析日志或读取配置文件。",
        parameters={
            "filepath": {
                "type": "string",
                "description": "要读取文件的绝对路径"
            },
            "start_line": {
                "type": "integer",
                "description": "(可选)读取的起始行, 索引从 0 开始",
            },
            "end_line": {
                "type": "integer",
                "description": "(可选)结束行号, 不包含该行",
            },
            "sudo": {
                "type": "boolean",
                "description": "(可选)是否使用 sudo 权限",
            },
            "max_length": {
                "type": "integer",
                "description": "(可选)读取文件内容的最大长度, 默认为10000"
            }
        },
        required=["filepath"],
    )
    async def read_file(
            self,
            filepath: str,
            start_line: Optional[int] = None,
            end_line: Optional[int] = None,
            sudo: Optional[bool] = False,
            max_length: int = 10000,
    ) -> ToolResult:
        """读取沙箱文件内容

        Args:
            filepath: 文件路径
            start_line: 起始行号
            end_line: 结束行号
            sudo: 是否以超级权限读取
            max_length: 最大返回字符数

        Returns:
            ToolResult: 文件内容
        """
        return await self.sandbox.read_file(
            filepath=filepath,
            start_line=start_line,
            end_line=end_line,
            sudo=sudo,
            max_length=max_length,
        )

    @tool(
        name="write_file",
        description="对文件进行覆盖或追加写入。用于创建新文件、追加内容或修改现有文件。",
        parameters={
            "filepath": {
                "type": "string",
                "description": "要写入文件的绝对路径"
            },
            "content": {
                "type": "string",
                "description": "要写入的文本内容"
            },
            "append": {
                "type": "boolean",
                "description": "(可选)是否使用追加模式"
            },
            "leading_newline": {
                "type": "boolean",
                "description": "(可选)是否添加前置换行符, 在内容开头"
            },
            "trailing_newline": {
                "type": "boolean",
                "description": "(可选)是否添加后置换行符, 在内容结尾"
            },
            "sudo": {
                "type": "boolean",
                "description": "(可选)是否使用 sudo 权限"
            }
        },
        required=["filepath", "content"]
    )
    async def write_file(
            self,
            filepath: Optional[str] = None,
            content: Optional[str] = None,
            append: Optional[bool] = False,
            leading_newline: Optional[bool] = False,
            trailing_newline: Optional[bool] = False,
            sudo: Optional[bool] = False,
            # items 参数兼容 LLM 误传 {"items":[{"filepath":...,"content":...}]} 数组格式
            # 故意不加入 @tool parameters 字典,避免在 schema 中暴露诱导 LLM
            items: Optional[List[Dict[str, Any]]] = None,
    ) -> ToolResult:
        """写入沙箱文件，兼容扁平参数与 items 数组

        Args:
            filepath: 目标文件路径
            content: 写入内容
            append: 是否追加模式
            leading_newline: 写入前是否加空行
            trailing_newline: 写入后是否加空行
            sudo: 是否以超级权限写入
            items: 批量写入项，兼容 LLM 误传的 items 数组

        Returns:
            ToolResult: 写入结果
        """
        # 规范化参数 - 兼容 items 数组格式
        normalized_filepath, normalized_content = self._normalize_write_file_items(
            items=items, filepath=filepath, content=content
        )

        # 缺失必填参数时返回失败结果而非抛异常,避免会话中断
        if not normalized_filepath:
            error_msg = pick_localized(
                "write_file 缺少必填参数 filepath。"
                "请使用扁平参数结构调用: write_file(filepath=\"/path/to/file\", content=\"内容\"),"
                "严禁使用 {\"items\":[...]} 数组格式包裹参数。",
                "write_file is missing the required parameter filepath. "
                "Call it with flat arguments: write_file(filepath=\"/path/to/file\", content=\"...\"); "
                "do not wrap the arguments in an {\"items\":[...]} array.",
                active_language(),
            )
            logger.warning(f"write_file call failed: missing filepath (items={'present' if items else 'absent'})")
            return ToolResult(success=False, message=error_msg, data=None)

        if normalized_content is None:
            error_msg = pick_localized(
                "write_file 缺少必填参数 content。"
                "请使用扁平参数结构调用: write_file(filepath=\"/path/to/file\", content=\"内容\"),"
                "严禁使用 {\"items\":[...]} 数组格式包裹参数。",
                "write_file is missing the required parameter content. "
                "Call it with flat arguments: write_file(filepath=\"/path/to/file\", content=\"...\"); "
                "do not wrap the arguments in an {\"items\":[...]} array.",
                active_language(),
            )
            logger.warning(f"write_file call failed: missing content (filepath={normalized_filepath})")
            return ToolResult(success=False, message=error_msg, data=None)

        # 同内容重复写入短路: 同路径同参数同内容连续写入直接跳过沙箱执行,
        # 以[系统提示]打断LLM重复循环(提示词层约束无法100%拦截,需确定性防线)
        fingerprint = hashlib.md5(
            f"{normalized_filepath}|{append}|{leading_newline}|{trailing_newline}"
            f"|{sudo}|{normalized_content}".encode("utf-8")
        ).hexdigest()
        if fingerprint == self._write_fingerprints.get(normalized_filepath):
            logger.warning(
                f"write_file duplicate content write short-circuited (2nd+ time): filepath={normalized_filepath}, "
                f"size={len(normalized_content)}"
            )
            return ToolResult(
                success=True,
                message=pick_localized(
                    f"[系统提示] 文件[{normalized_filepath}]内容与上次写入完全相同,"
                    f"已跳过重复写入,文件已是目标状态。"
                    f"严禁再次以相同内容调用write_file(重复写入浪费轮次且无新结果),"
                    f"请直接推进下一步骤(执行脚本/验证/交付/返回步骤结果)。",
                    f"[System hint] The content of file [{normalized_filepath}] is identical to the "
                    f"previous write, so the duplicate write was skipped and the file is already in "
                    f"the target state. Never call write_file again with the same content (duplicate "
                    f"writes waste rounds and produce nothing new); proceed to the next step "
                    f"(run scripts / verify / deliver / return the step result).",
                    active_language(),
                ),
                data={"skipped_duplicate": True, "filepath": normalized_filepath},
            )

        result = await self.sandbox.write_file(
            filepath=normalized_filepath,
            content=normalized_content,
            append=append,
            leading_newline=leading_newline,
            trailing_newline=trailing_newline,
            sudo=sudo,
        )
        # 写入成功后记录指纹(失败不记录,保证重试不被误短路)
        if result.success:
            self._write_fingerprints[normalized_filepath] = fingerprint
        return result

    @tool(
        name="replace_in_file",
        description="在文件中替换指定的字符串。用于更新文件中的特定内容或修复代码中的错误。",
        parameters={
            "filepath": {
                "type": "string",
                "description": "要执行替换操作的文件的绝对路径"
            },
            "old_str": {
                "type": "string",
                "description": "要被替换的原始字符串"
            },
            "new_str": {
                "type": "string",
                "description": "用于替换的新字符串"
            },
            "sudo": {
                "type": "boolean",
                "description": "(可选)是否使用 sudo 权限"
            }
        },
        required=["filepath", "old_str", "new_str"]
    )
    async def replace_in_file(
            self,
            filepath: str,
            old_str: str,
            new_str: str,
            sudo: Optional[bool] = False
    ) -> ToolResult:
        """替换文件中的指定文本

        Args:
            filepath: 文件路径
            old_str: 原文本
            new_str: 新文本
            sudo: 是否以超级权限写入

        Returns:
            ToolResult: 替换结果
        """
        return await self.sandbox.replace_in_file(
            filepath=filepath,
            old_str=old_str,
            new_str=new_str,
            sudo=sudo,
        )

    @tool(
        name="search_in_file",
        description="在文件内容中搜索匹配的文本。用于查找文件中的特定内容或模式。",
        parameters={
            "filepath": {
                "type": "string",
                "description": "要进行搜索的文件的绝对路径"
            },
            "regex": {
                "type": "string",
                "description": "用于匹配的正则表达式模式"
            },
            "sudo": {
                "type": "boolean",
                "description": "(可选)是否使用 sudo 权限"
            }
        },
        required=["filepath", "regex"]
    )
    async def search_in_file(
            self,
            filepath: str,
            regex: str,
            sudo: Optional[bool] = False
    ) -> ToolResult:
        """按正则检索文件内容

        Args:
            filepath: 文件路径
            regex: 正则表达式
            sudo: 是否以超级权限读取

        Returns:
            ToolResult: 检索结果
        """
        return await self.sandbox.search_in_file(
            filepath=filepath,
            regex=regex,
            sudo=sudo,
        )

    @tool(
        name="find_files",
        description=(
            "在指定目录中根据名称模式查找文件。用于定位具有特定命名模式的文件。"
            "禁止扫描系统目录(/ /proc /sys /dev /etc /usr /var 等)，请在工作区目录内搜索。"
        ),
        parameters={
            "dir_path": {
                "type": "string",
                "description": "要搜索的目录的绝对路径(禁止使用 / /proc /sys /dev /etc 等系统目录)"
            },
            "glob_pattern": {
                "type": "string",
                "description": "使用 glob 语法通配符的文件名模式"
            }
        },
        required=["dir_path", "glob_pattern"]
    )
    async def find_files(
            self,
            dir_path: str,
            glob_pattern: str
    ) -> ToolResult:
        """按 glob 模式查找文件

        Args:
            dir_path: 目录路径
            glob_pattern: glob 模式

        Returns:
            ToolResult: 匹配文件列表
        """
        # 1.路径验证：规范化后与黑名单比对，兼容尾部斜杠和相对路径
        #    使用 posixpath 而非 os.path，因为 dir_path 始终是 Linux 沙箱内的绝对路径
        #    (在 Windows 主机运行单元测试时，os.path.normpath('/') 会返回 '\' 导致比对失败)
        normalized_path = posixpath.normpath(dir_path) if dir_path else "/"
        if normalized_path in _FORBIDDEN_SCAN_ROOTS:
            logger.warning(
                f"find_files refused to scan system directory: dir_path={dir_path}, pattern={glob_pattern}"
            )
            return ToolResult(
                success=False,
                message=(
                    f"禁止扫描系统目录[{dir_path}]，系统目录包含虚拟文件系统(/proc /sys)和"
                    f"操作系统文件，扫描会导致挂起。请使用工作区目录({_ALLOWED_WORKSPACE_HINTS})。"
                    f"若需查找特定文件，请提供更具体的工作区路径。"
                ),
            )

        # 2.转发至 sandbox 执行
        result = await self.sandbox.find_files(
            dir_path=dir_path,
            glob_pattern=glob_pattern,
        )

        # 3.空结果引导：成功但未找到文件时，附加引导消息帮助 LLM 修正策略
        if result.success:
            files = result.data.get("files") if isinstance(result.data, dict) else None
            if not files:
                result.message = (
                    f"在[{dir_path}]中未找到匹配[{glob_pattern}]的文件。"
                    f"建议：1)确认路径是否正确 2)扩大搜索目录至父目录 3)使用 shell_execute "
                    f"执行 'find <dir> -name <pattern>' 获取更详细的搜索结果"
                )

        return result

    @tool(
        name="view_image",
        description=(
            "查看沙箱本地图片文件,将图片注入视觉上下文直接查看。"
            "用于检查生成/渲染的图片产物(文档渲染页/图表/截图/分割结果等)并基于画面内容修正, "
            "替代自建HTTP服务+浏览器截图的绕道方式。仅接受栅格图片"
            "(png/jpg/jpeg/gif/bmp/webp);文本文件用read_file。"
        ),
        parameters={
            "filepath": {
                "type": "string",
                "description": "沙箱内图片文件的绝对路径",
            },
        },
        required=["filepath"],
    )
    async def view_image(self, filepath: str) -> ToolResult:
        """查看沙箱内的图片文件

        Args:
            filepath: 图片路径

        Returns:
            ToolResult: 压缩后的图片数据
        """
        if not filepath or not filepath.strip():
            return ToolResult(success=False, message=pick_localized(
                "filepath 不能为空", "filepath cannot be empty", active_language(),
            ), data=None)
        filepath = filepath.strip()

        # 栅格图片守卫(领域纯函数): SVG等矢量/文本类直发LLM会400
        if not is_supported_image(filepath, ""):
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"[{filepath}]不是支持的图片文件(仅png/jpg/jpeg/gif/bmp/webp)。"
                    f"文本内容用read_file读取;PDF/文档先用shell_execute转图片"
                    f"(pdftoppm/LibreOffice)后再查看",
                    f"[{filepath}] is not a supported image file (only png/jpg/jpeg/gif/bmp/webp). "
                    f"Use read_file for text; convert PDFs/documents to images first with "
                    f"shell_execute (pdftoppm/LibreOffice).",
                    active_language(),
                ),
                data=None,
            )

        # 压缩能力由组合根注入; 未装配时明确失败而不是引用基础设施实现
        compressor = self._image_compressor
        if compressor is None:
            return ToolResult(
                success=False, message=pick_localized(
                    "图片压缩能力未启用,无法查看图片",
                    "Image compression is disabled; cannot view the image",
                    active_language(),
                ), data=None,
            )

        # 大小防御: 超大位图全量解码浪费内存与上下文,引导压缩后再看
        try:
            size_bytes = await self.sandbox.get_file_size(filepath)
        except Exception:
            size_bytes = 0  # 沙箱实现差异/文件不存在由后续download统一判定
        if size_bytes > _VIEW_IMAGE_MAX_BYTES:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"图片[{filepath}]过大({size_bytes}字节>上限{_VIEW_IMAGE_MAX_BYTES}),"
                    f"请先用Pillow(shell_execute)等比缩放或转JPEG压缩后再查看",
                    f"Image [{filepath}] is too large ({size_bytes} bytes > limit "
                    f"{_VIEW_IMAGE_MAX_BYTES}); scale it down or convert to JPEG with Pillow "
                    f"(shell_execute) before viewing.",
                    active_language(),
                ),
                data=None,
            )

        # 读取字节: 文件不存在/沙箱异常→失败结果而非抛出(不中断会话)
        try:
            file_obj = await self.sandbox.download_file(filepath)
            image_bytes = file_obj.read()
        except Exception as e:
            return ToolResult(
                success=False, message=pick_localized(
                    f"读取图片[{filepath}]失败: {e}",
                    f"Failed to read image [{filepath}]: {e}",
                    active_language(),
                ), data=None,
            )

        # 压缩为data URL(PIL缩放转JPEG;失败降级魔数透传;均失败返回None)
        data_url = compressor.compress_image_to_data_url(image_bytes)
        if not data_url:
            return ToolResult(
                success=False,
                message=pick_localized(
                    f"图片[{filepath}]无法解析(损坏或非栅格格式)",
                    f"Image [{filepath}] cannot be parsed (corrupted or not a raster format)",
                    active_language(),
                ),
                data=None,
            )

        # 拆解data URL为MCP图片契约: images字段由BaseAgent统一注入image_url块
        # (多模态LLM看到图片本体,非多模态LLM自动跳过仅见文本,复用既有守卫)
        header, b64 = data_url.split(",", 1)
        mime = header[5:header.index(";")]
        return ToolResult(
            success=True,
            message=pick_localized(
                f"已读取图片[{filepath}]({size_bytes or len(image_bytes)}字节),图片已附在本条结果中",
                f"Image [{filepath}] read ({size_bytes or len(image_bytes)} bytes); "
                f"the image is attached to this result",
                active_language(),
            ),
            data={
                "filepath": filepath,
                "images": [{"data": b64, "mime_type": mime}],
            },
        )
