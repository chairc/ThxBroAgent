"""Administrative SMTP configuration routes."""
from fastapi import APIRouter, Depends

from app.application.admin.settings.email_service import EmailConfigurationService
from app.bootstrap.wiring.config import get_email_configuration_service
from app.domain.identity.models.user import User
from app.interfaces.http.dependencies import require_admin, require_super_admin
from app.interfaces.schemas.admin.email_config import EmailConfigResponse, EmailConfigUpdateRequest
from app.interfaces.schemas.base import Response

admin_router = APIRouter(prefix="/admin", tags=["系统管理"])


@admin_router.get("/email-config", response_model=Response[EmailConfigResponse])
async def get_email_config(
        service: EmailConfigurationService = Depends(get_email_configuration_service),
        _admin: User = Depends(require_admin),
) -> Response[EmailConfigResponse]:
    """Read SMTP settings with the password represented only as a boolean."""
    return Response.success(data=EmailConfigResponse.model_validate(await service.get_config()))


@admin_router.put("/email-config", response_model=Response[EmailConfigResponse])
async def update_email_config(
        request: EmailConfigUpdateRequest,
        service: EmailConfigurationService = Depends(get_email_configuration_service),
        super_admin: User = Depends(require_super_admin),
) -> Response[EmailConfigResponse]:
    """Update SMTP configuration; only super administrators may write."""
    values = request.model_dump()
    values["password"] = request.password.get_secret_value()
    updated = await service.update_config(values, updated_by=super_admin.id)
    return Response.success(msg="Email configuration saved", data=EmailConfigResponse.model_validate(updated))


@admin_router.post("/email-config/test", response_model=Response[dict])
async def send_test_email(
        service: EmailConfigurationService = Depends(get_email_configuration_service),
        super_admin: User = Depends(require_super_admin),
) -> Response[dict]:
    """Send a test message only to the current super-admin's verified email."""
    await service.send_test(super_admin.id)
    return Response.success(msg="Test email sent", data={"sent": True})
