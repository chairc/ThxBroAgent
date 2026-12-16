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

"""销毁计时器的未启用、续时和取消行为测试"""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.services import supervisor


@pytest.mark.asyncio
async def test_extend_requires_active_timeout() -> None:
    """只有显式激活的倒计时可以续时，重复取消不重新挂载计时器"""
    settings = SimpleNamespace(server_timeout_minutes=None)
    with (
        patch.object(supervisor, "get_settings", return_value=settings),
        patch.object(supervisor.SupervisorService, "_connect_rpc"),
        patch.object(supervisor.SupervisorService, "_setup_timer") as setup,
    ):
        service = supervisor.SupervisorService()
        initial = await service.extend_timeout(3)
        assert initial.status == "no_timeout_active" and not initial.active
        setup.assert_not_called()
        await service.activate_timeout(5)
        extended = await service.extend_timeout(3)
        assert extended.active and extended.timeout_minutes == 8
        assert (await service.cancel_timeout()).status == "timeout_cancelled"
        again = await service.cancel_timeout()
        assert again.status == "no_timeout_active" and not again.active
        assert await service.extend_timeout(1) == initial
        assert service.shutdown_time is None and setup.call_count == 2
