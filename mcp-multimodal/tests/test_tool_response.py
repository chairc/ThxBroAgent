import json

from mcp_multimodal.core.tool_response import error_response


def test_error_response_shape() -> None:
    payload = error_response("下载失败")

    assert json.loads(payload) == {"error": "下载失败"}
    assert "\\u" not in payload
