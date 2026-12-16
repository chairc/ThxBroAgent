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

"""文件名处理工具 - 统一处理文件名的编码、解码和格式化，支持中文文件名"""
import re
import urllib.parse


class FilenameUtils:
    """文件名工具类
    """

    @staticmethod
    def fix_encoding(filename: str) -> str:
        """修复编码

        Args:
            filename: 文件名
        """
        if not filename:
            return filename
        try:
            raw = filename.encode("latin-1")
            try:
                decoded = raw.decode("utf-8")
                return decoded
            except UnicodeDecodeError:
                pass
            try:
                decoded = raw.decode("gbk")
                return decoded
            except UnicodeDecodeError:
                pass
            try:
                decoded = raw.decode("gb18030")
                return decoded
            except UnicodeDecodeError:
                pass
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        return filename

    @staticmethod
    def decode_filename(filename: str) -> str:
        """解码文件名

        Args:
            filename: 文件名
        """
        if not filename:
            return filename
        try:
            return urllib.parse.unquote(filename)
        except Exception:
            return filename

    @staticmethod
    def encode_filename_for_download(filename: str) -> str:
        """编码用于下载的文件名

        Args:
            filename: 文件名
        """
        if not filename:
            return filename
        return urllib.parse.quote(filename)

    @staticmethod
    def sanitize_filename(filename: str, replacement: str = "_") -> str:
        """清洗文件名

        Args:
            filename: 文件名
            replacement: 替换值
        """
        if not filename:
            return filename
        illegal_chars = r'[<>:"/\\|?*\x00-\x1f]'
        sanitized = re.sub(illegal_chars, replacement, filename)
        sanitized = re.sub(r"_+", "_", sanitized)
        sanitized = sanitized.strip("._")
        return sanitized

    @staticmethod
    def normalize_filename(filename: str) -> str:
        """规范化文件名

        Args:
            filename: 文件名
        """
        if not filename:
            return filename
        fixed = FilenameUtils.fix_encoding(filename)
        decoded = FilenameUtils.decode_filename(fixed)
        return FilenameUtils.sanitize_filename(decoded)

    @staticmethod
    def split_extension(filename: str) -> tuple:
        """拆分扩展名

        Args:
            filename: 文件名
        """
        if not filename:
            return ("", "")
        if "." in filename:
            parts = filename.rsplit(".", 1)
            return (parts[0], "." + parts[1])
        return (filename, "")

    @staticmethod
    def get_display_filename(filename: str, max_length: int = 40) -> str:
        """获取展示用文件名

        Args:
            filename: 文件名
            max_length: 最大长度
        """
        if not filename:
            return filename
        decoded = FilenameUtils.decode_filename(filename)
        if len(decoded) <= max_length:
            return decoded
        name, ext = FilenameUtils.split_extension(decoded)
        available_length = max_length - len(ext) - 3
        if available_length > 0:
            return name[:available_length] + "..." + ext
        return decoded[: max_length - 3] + "..."


class OSSExtensionMapper:
    """OSS 扩展名映射器
    """

    ALLOWED_EXTENSIONS = frozenset({
        ".bmp", ".gif", ".jpg", ".jpeg", ".png", ".doc", ".docx",
        ".xls", ".xlsx", ".ppt", ".pptx", ".html", ".htm", ".txt",
        ".rar", ".zip", ".gz", ".bz2", ".apk", ".xml", ".edi",
        ".pms", ".pdf", ".swf", ".flv", ".mp3", ".wav", ".wma",
        ".wmv", ".mid", ".avi", ".mpg", ".asf", ".rm", ".rmvb",
        ".mp4", ".webm", ".ogg", ".json", ".conf", ".blob",
    })

    EXTENSION_MAPPING = {
        ".md": ".txt",
        ".markdown": ".txt",
        ".py": ".txt",
        ".js": ".txt",
        ".ts": ".txt",
        ".css": ".txt",
        ".yaml": ".txt",
        ".yml": ".txt",
        ".toml": ".txt",
        ".ini": ".txt",
        ".cfg": ".txt",
        ".log": ".txt",
        ".sh": ".txt",
        ".bat": ".txt",
        ".sql": ".txt",
        ".r": ".txt",
        ".c": ".txt",
        ".cpp": ".txt",
        ".h": ".txt",
        ".java": ".txt",
        ".rb": ".txt",
        ".go": ".txt",
        ".rs": ".txt",
        ".swift": ".txt",
        ".kt": ".txt",
        ".scala": ".txt",
        ".tsv": ".txt",
        ".rtf": ".txt",
        ".svg": ".xml",
        ".graphql": ".txt",
        ".proto": ".txt",
        ".dockerfile": ".txt",
        ".env": ".txt",
        ".gitignore": ".txt",
        ".properties": ".txt",
        ".ipynb": ".json",
        ".tex": ".txt",
        ".ps1": ".txt",
    }

    @classmethod
    def map_extension(cls, ext: str) -> str:
        """映射扩展名

        Args:
            ext: 扩展名
        """
        ext_lower = ext.lower()
        if ext_lower in cls.ALLOWED_EXTENSIONS:
            return ext_lower
        mapped = cls.EXTENSION_MAPPING.get(ext_lower)
        if mapped:
            return mapped
        return ".txt"

    @classmethod
    def is_extension_allowed(cls, ext: str) -> bool:
        """判断扩展名是否允许

        Args:
            ext: 扩展名
        """
        return ext.lower() in cls.ALLOWED_EXTENSIONS