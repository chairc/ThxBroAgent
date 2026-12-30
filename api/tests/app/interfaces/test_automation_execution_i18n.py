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

"""定时任务执行记录的失败原因按请求语言渲染"""
from types import SimpleNamespace
from typing import Any, Optional

from app.core.i18n import localized
from app.interfaces.http.automation.execution_item import to_execution_item


def _execution(error: Optional[Any]) -> SimpleNamespace:
    return SimpleNamespace(
        id="e-1",
        task_id="t-1",
        task_type="scheduled",
        task_name="daily",
        session_id="s-1",
        trigger_type="manual",
        status="failed" if error else "success",
        message_snapshot="hello",
        attachments_snapshot=[],
        error=error,
        started_at=None,
        finished_at=None,
        created_at=None,
    )


def test_execution_error_follows_request_locale() -> None:
    source = localized("The execution lease expired, so the run was marked as orphaned")

    assert to_execution_item(_execution(source), "zh-CN").error == "执行租约已过期, 判定为孤儿任务"
    assert to_execution_item(_execution(source), "en-US").error.startswith(
        "The execution lease expired",
    )


def test_execution_without_error_stays_none() -> None:
    assert to_execution_item(_execution(None), "zh-CN").error is None
