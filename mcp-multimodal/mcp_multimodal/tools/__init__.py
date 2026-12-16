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

from .base import ToolDependencies
from .image_understand import register_image_understand
from .browser_image import register_browser_image
from .ocr_extract import register_ocr_extract
from .speech2text import register_speech2text
from .video_analyse import register_video_analyse
from .pdf_parse import register_pdf_parse
from .ppt_parse import register_ppt_parse
from .image_create import register_image_create

ALL_TOOL_REGISTRARS = [
    register_image_understand,
    register_browser_image,
    register_ocr_extract,
    register_speech2text,
    register_video_analyse,
    register_pdf_parse,
    register_ppt_parse,
    register_image_create,
]


def register_all_tools(mcp, deps: ToolDependencies) -> int:
    """向 FastMCP 注册全部工具，返回注册数量。

    各注册器使用统一签名 ``(mcp, deps)``，依赖差异由 ``ToolDependencies`` 承载，
    不再按工具身份做特殊分支。

    Args:
        mcp: FastMCP 实例
        deps: 工具共享依赖（BigModel 客户端与截图服务）

    Returns:
        注册的工具数量
    """
    for registrar in ALL_TOOL_REGISTRARS:
        registrar(mcp, deps)
    return len(ALL_TOOL_REGISTRARS)
