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
