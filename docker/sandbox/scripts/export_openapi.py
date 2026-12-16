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

"""
@File    : export_openapi.py
沙箱OpenAPI契约导出脚本(S3.1 契约治理)

以 sandbox FastAPI 应用的 Pydantic schemas 为唯一事实源,导出 openapi.json
入库作为跨仓库契约快照:
- api 侧契约测试(test_sandbox_api_contract.py)以此为基准校验
  DockerSandbox 调用的端点路径/方法是否存在,阻断静默破坏性变更
- 修改任何端点/请求响应结构后必须重新执行本脚本提交快照

用法(项目根目录):
    uv run --with fastapi --with pydantic --with pydantic-settings \
        --with python-multipart --with prometheus-client \
        python scripts/export_openapi.py
"""
import json
import os
import sys

# 支持从任意CWD执行: 将项目根(sandbox/)加入sys.path
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from app.main import app  # noqa: E402

_OUTPUT_PATH = os.path.join(_PROJECT_ROOT, "openapi.json")


def main() -> None:
    """导出OpenAPI契约快照到项目根目录的openapi.json"""
    spec = app.openapi()
    with open(_OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)
        f.write("\n")
    paths = spec.get("paths", {})
    endpoints = sum(
        1 for ops in paths.values() for method in ops if method in ("get", "post", "put", "delete")
    )
    print(f"OpenAPI契约已导出: {_OUTPUT_PATH}")
    print(f"路径数: {len(paths)}, 端点数: {endpoints}")


if __name__ == "__main__":
    main()
