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

import pytest

from mcp_multimodal.infrastructure.file_source import is_url, parse_page_range


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("http://example.com/a.pdf", True),
        ("https://example.com/a.pdf", True),
        ("ftp://example.com/a.pdf", False),
        ("/local/a.pdf", False),
        ("", False),
    ],
)
def test_is_url(source: str, expected: bool) -> None:
    assert is_url(source) is expected


def test_default_window_uses_max_pages() -> None:
    assert parse_page_range("", 100, 20) == (0, 20)
    assert parse_page_range("", 5, 20) == (0, 5)


def test_single_page() -> None:
    assert parse_page_range("3", 100, 20) == (2, 3)


def test_closed_range() -> None:
    assert parse_page_range("2-6", 100, 20) == (1, 6)


def test_open_ended_range() -> None:
    assert parse_page_range("3-", 100, 20) == (2, 22)


def test_reversed_range_is_swapped() -> None:
    assert parse_page_range("6-2", 100, 20) == (1, 6)


def test_max_pages_cap() -> None:
    assert parse_page_range("2-100", 10, 3) == (1, 4)


def test_zero_page_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_page_range("0", 10, 5)


def test_start_beyond_document_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_page_range("11-12", 10, 5)


def test_invalid_syntax_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_page_range("abc", 10, 5)
