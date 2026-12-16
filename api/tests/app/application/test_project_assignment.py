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

"""项目移动和删除应在同一个工作单元内锁定目标"""

from unittest.mock import AsyncMock, Mock

import pytest

from app.application.projects.service import ProjectService
from app.domain.projects.models.project import Project


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["move", "delete", "rename"])
async def test_project_mutations_lock_in_writing_transaction(operation: str) -> None:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    uow.project.get_by_id.return_value = Project(id="p", name="demo", user_id="u")
    uow.session.get_by_id.return_value = Mock(user_id="u")
    factory = Mock(return_value=uow)
    service = ProjectService(factory)
    if operation == "move":
        await service.assign_session("u", "s", "p")
        uow.session.update_project_id.assert_awaited_once_with("s", "p")
    elif operation == "rename":
        await service.rename_project("u", "p", "next")
        uow.project.save.assert_awaited_once()
    else:
        await service.delete_project("u", "p")
        uow.session.remove_project_from_sessions.assert_awaited_once_with("p")
    factory.assert_called_once()
    uow.project.get_by_id.assert_awaited_once_with("p", for_update=True)
