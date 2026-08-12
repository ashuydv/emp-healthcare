"""SMART-on-FHIR-shaped auth, simplified for a portfolio demo.

WHAT THIS IS
------------
A real SMART on FHIR "EHR launch" or "standalone launch" flow looks like:

  1. EHR (or app) redirects to the authorization endpoint with
     `client_id`, `scope` (e.g. "patient/*.read launch"), `redirect_uri`,
     and a `launch` token identifying the EHR context.
  2. User authenticates + approves scopes at the authorization server.
  3. Authorization server redirects back with a `code`.
  4. App exchanges the `code` at the token endpoint for an access token
     (and often an `id_token` carrying `fhirUser`, plus a `patient`
     context claim telling the app which patient was launched).
  5. App attaches `Authorization: Bearer <access_token>` to every FHIR
     call, and the token's scopes gate which resources/operations are
     allowed.

WHAT'S SIMPLIFIED HERE
-----------------------
- There is no real authorization server or `/authorize` + `/token`
  redirect dance. `POST /auth/token` below issues a JWT directly from a
  hardcoded demo client_id/secret pair, standing in for step 4 above.
- The JWT is shaped like what a SMART access token implies (subject,
  scopes, client_id, expiry) so downstream code (`get_current_user`,
  scope checks) is structured the way it would be against a real
  authorization server — swapping in a real OAuth2/OIDC provider later
  is a matter of replacing `issue_demo_token` with a real token exchange,
  not restructuring the request pipeline.
- Scope enforcement is minimal (presence check), not the full SMART scope
  grammar (`patient/Observation.rs?category=...`).

WHAT A PRODUCTION HIPAA-COMPLIANT VERSION WOULD ADD
----------------------------------------------------
- A real authorization server (e.g. Keycloak, Auth0, or the EHR vendor's
  own SMART launch endpoint for Epic/Cerner) — never hand-rolled token
  issuance.
- Short-lived access tokens + refresh token rotation, and token
  revocation on logout / session timeout.
- Per-user, per-role RBAC (clinician vs. front-desk vs. admin) rather
  than a single demo client.
- Full audit logging of every access to patient data (who, when, which
  resource, from where) — required under HIPAA's audit control
  standard (45 CFR 164.312(b)).
- Encryption at rest for the database and backups, and TLS everywhere
  in transit (already assumed here, but worth stating explicitly).
- Infrastructure covered by a Business Associate Agreement (BAA) with
  the cloud provider, and network isolation (VPC, no public DB access).
- MFA for clinician login, session idle timeout, break-glass access
  procedures for emergencies.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

_bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser:
    """Minimal stand-in for a SMART-launched clinical user context."""

    def __init__(self, subject: str, client_id: str, scopes: list[str]) -> None:
        self.subject = subject
        self.client_id = client_id
        self.scopes = scopes

    def has_scope(self, required: str) -> bool:
        return required in self.scopes or "patient/*.read" in self.scopes


def issue_demo_token(client_id: str, client_secret: str) -> str:
    """Stand-in for a SMART token-endpoint exchange.

    In production this function would not exist — the app would redirect
    to `settings.smart_token_endpoint` and exchange an authorization code.
    """
    if client_id != settings.smart_client_id or client_secret != "demo-secret":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid client credentials",
        )

    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": "demo-clinician",
        "client_id": client_id,
        "scope": settings.smart_scopes,
        "exp": expire,
        "iat": now,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError:
        logger.warning("auth.invalid_token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scopes = payload.get("scope", "").split()
    return AuthenticatedUser(
        subject=payload.get("sub", "unknown"),
        client_id=payload.get("client_id", "unknown"),
        scopes=scopes,
    )


def require_scope(required_scope: str):
    def _checker(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if not user.has_scope(required_scope):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required scope: {required_scope}",
            )
        return user

    return _checker
