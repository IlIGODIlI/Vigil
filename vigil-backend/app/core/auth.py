"""Works out who is calling.

An identity is accepted from, in this order:

1. A Microsoft Entra ID token in ``Authorization: Bearer``. Its signature, issuer, audience
   and expiry are checked against Microsoft's published keys.
2. An ``X-Reviewer-Login`` header signed by a trusted gateway with ``REVIEWER_IDENTITY_HMAC_SECRET``.
3. An unsigned ``X-Reviewer-Login`` header, but only when ``ALLOW_UNVERIFIED_REVIEWER`` is on.
   Anyone can claim any name that way, so it is for local development only.
"""
import asyncio
import hashlib
import hmac
import time
from functools import lru_cache
from typing import Annotated, Optional

import jwt
from fastapi import Header

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableException, UnauthorizedException
from app.core.logging_config import logger


class ReviewerContext:
    """
    Represents the authenticated reviewer making a verification decision.

    Attributes:
        login: The reviewer's login identifier (e.g. GitHub login).
        user_id: Optional internal Vigil user UUID string.
    """

    def __init__(self, login: str, user_id: Optional[str] = None):
        self.login = login
        self.user_id = user_id

    def __repr__(self) -> str:  # pragma: no cover
        return f"ReviewerContext(login={self.login!r}, user_id={self.user_id!r})"


@lru_cache
def _entra_keys(tenant_id: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys", timeout=10)


def _read_entra_token(token: str) -> ReviewerContext:
    tenant = settings.ENTRA_TENANT_ID
    try:
        claims = jwt.decode(
            token,
            _entra_keys(tenant).get_signing_key_from_jwt(token).key,
            algorithms=["RS256"],
            audience=settings.ENTRA_CLIENT_ID,
            issuer=f"https://login.microsoftonline.com/{tenant}/v2.0",
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        logger.error("Could not load the Microsoft signing keys")
        raise ServiceUnavailableException("Sign-in cannot be checked right now") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedException("The sign-in token is invalid or has expired") from exc
    # The object id never changes, but a readable name is what reviewers expect to see
    login = claims.get("preferred_username") or claims.get("email") or claims.get("oid") or claims["sub"]
    return ReviewerContext(login=login, user_id=claims.get("oid"))


def _read_signed_header(login: str, signature: str, timestamp: str) -> ReviewerContext:
    secret = settings.REVIEWER_IDENTITY_HMAC_SECRET
    if len(secret.encode("utf-8")) < 32 or not login or not signature or not timestamp:
        raise UnauthorizedException("A gateway-verified reviewer identity is required")
    if not timestamp.isdecimal() or abs(int(time.time()) - int(timestamp)) > 300:
        raise UnauthorizedException("Reviewer identity signature has expired")
    signed_content = f"{login.casefold()}:{timestamp}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise UnauthorizedException("Reviewer identity signature is invalid")
    return ReviewerContext(login=login)


async def get_verified_reviewer(
    x_reviewer_login: Annotated[Optional[str], Header(alias="X-Reviewer-Login")] = None,
    x_reviewer_signature: Annotated[Optional[str], Header(alias="X-Reviewer-Signature")] = None,
    x_reviewer_timestamp: Annotated[Optional[str], Header(alias="X-Reviewer-Timestamp")] = None,
    authorization: Annotated[Optional[str], Header(alias="Authorization")] = None,
) -> ReviewerContext:
    """An identity that has been proven, by Microsoft or by the trusted gateway."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and settings.ENTRA_TENANT_ID and settings.ENTRA_CLIENT_ID:
        return await asyncio.to_thread(_read_entra_token, token.strip())  # may fetch keys
    return _read_signed_header(
        (x_reviewer_login or "").strip(),
        (x_reviewer_signature or "").strip().lower(),
        (x_reviewer_timestamp or "").strip(),
    )


async def get_current_reviewer(
    x_reviewer_login: Annotated[Optional[str], Header(alias="X-Reviewer-Login")] = None,
    x_reviewer_signature: Annotated[Optional[str], Header(alias="X-Reviewer-Signature")] = None,
    x_reviewer_timestamp: Annotated[Optional[str], Header(alias="X-Reviewer-Timestamp")] = None,
    authorization: Annotated[Optional[str], Header(alias="Authorization")] = None,
) -> ReviewerContext:
    """The caller. Unsigned names are only believed in development mode."""
    login = (x_reviewer_login or "").strip()
    if settings.ALLOW_UNVERIFIED_REVIEWER and login:
        return ReviewerContext(login=login)
    return await get_verified_reviewer(x_reviewer_login, x_reviewer_signature, x_reviewer_timestamp, authorization)
