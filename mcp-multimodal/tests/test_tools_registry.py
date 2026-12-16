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

from mcp_multimodal.tools import register_all_tools
from mcp_multimodal.tools.base import ToolDependencies


class FakeMCP:
    def __init__(self) -> None:
        self.names = []

    def tool(self):
        def decorator(fn):
            self.names.append(fn.__name__)
            return fn

        return decorator


def test_register_all_tools_registers_all_registrars() -> None:
    mcp = FakeMCP()
    deps = ToolDependencies(client=object(), screenshot=object())

    count = register_all_tools(mcp, deps)

    assert count == 8
    assert set(mcp.names) == {
        "vl_image_understand",
        "webpage_visual_analyse",
        "ocr_extract",
        "asr_speech2text",
        "video_analyse",
        "pdf_multimodal_parse",
        "ppt_multimodal_parse",
        "image_create",
    }
