from fastapi import APIRouter

from app.core.config import get_settings
from app.core.security import issue_demo_token
from app.schemas.auth import TokenRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/token", response_model=TokenResponse)
def token(request: TokenRequest) -> TokenResponse:
    """Stand-in for a SMART on FHIR token-endpoint exchange. See
    `app/core/security.py` module docstring for what's simplified here."""
    access_token = issue_demo_token(request.client_id, request.client_secret)
    return TokenResponse(
        access_token=access_token,
        expires_in=settings.jwt_expire_minutes * 60,
        scope=settings.smart_scopes,
    )
