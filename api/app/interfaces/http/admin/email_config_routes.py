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

"""Administrative SMTP configuration routes."""
from fastapi import APIRouter, Depends

from app.application.admin.settings.email_service import EmailConfigurationService
from app.bootstrap.wiring.config import get_email_configuration_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import get_current_user
from app.interfaces.schemas.admin.email_config import EmailConfigResponse, EmailConfigUpdateRequest
from app.interfaces.schemas.base import Response

admin_router = APIRouter(prefix="/admin", tags=["系统管理"])


@admin_router.get("/email-config", response_model=Response[EmailConfigResponse])
async def get_email_config(
        service: EmailConfigurationService = Depends(get_email_configuration_service),
) -> Response[EmailConfigResponse]:
    """Read SMTP settings with the password represented only as a boolean."""
    return Response.success(data=EmailConfigResponse.model_validate(await service.get_config()))


@admin_router.put("/email-config", response_model=Response[EmailConfigResponse])
async def update_email_config(
        request: EmailConfigUpdateRequest,
        service: EmailConfigurationService = Depends(get_email_configuration_service),
        current_user: User = Depends(get_current_user),
) -> Response[EmailConfigResponse]:
    """Update SMTP configuration; only super administrators may write."""
    values = request.model_dump()
    values["password"] = request.password.get_secret_value()
    updated = await service.update_config(values, updated_by=current_user.id)
    return Response.success(msg="Email configuration saved", data=EmailConfigResponse.model_validate(updated))


@admin_router.post("/email-config/test", response_model=Response[dict])
async def send_test_email(
        service: EmailConfigurationService = Depends(get_email_configuration_service),
        current_user: User = Depends(get_current_user),
) -> Response[dict]:
    """Send a test message only to the current super-admin's verified email."""
    await service.send_test(current_user.id)
    return Response.success(msg="Test email sent", data={"sent": True})
