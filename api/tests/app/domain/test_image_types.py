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

"""图片格式判定纯函数下沉后的回归测试。"""
from app.domain.files.media.image_types import (
    LLM_SAFE_IMAGE_MIME_TYPES,
    is_llm_safe_image_mime,
    is_supported_image,
)
from app.infrastructure.external.image.image_compressor import (
    is_llm_safe_image_mime as infra_is_llm_safe_image_mime,
    is_supported_image as infra_is_supported_image,
)


def test_supported_image_by_extension_and_mime() -> None:
    """扩展名与 MIME 两条放行路径保持一致"""
    assert is_supported_image("photo.PNG") is True
    assert is_supported_image("photo.jpeg") is True
    assert is_supported_image("noext", "image/webp") is True


def test_svg_and_text_are_rejected() -> None:
    """SVG 等矢量/文本伪图片必须拒绝"""
    assert is_supported_image("diagram.svg") is False
    assert is_supported_image("diagram", "image/svg+xml") is False
    assert is_supported_image("notes.txt") is False


def test_llm_safe_mime_whitelist() -> None:
    """MIME 白名单大小写无关，非白名单拒绝"""
    assert is_llm_safe_image_mime("IMAGE/PNG") is True
    assert is_llm_safe_image_mime("image/svg+xml") is False
    assert is_llm_safe_image_mime("") is False
    assert "image/jpeg" in LLM_SAFE_IMAGE_MIME_TYPES


def test_infrastructure_reexports_domain_functions() -> None:
    """基础设施模块再导出同一函数对象，外部调用点保持兼容"""
    assert infra_is_supported_image is is_supported_image
    assert infra_is_llm_safe_image_mime is is_llm_safe_image_mime
