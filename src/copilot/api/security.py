"""API key authentication and roles. The key travels in the X-API-Key header."""

import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from copilot.db.models import ApiKey
from copilot.db.session import get_db
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import hash_key

logger = logging.getLogger(__name__)

# auto_error is off so that a missing key gets our own 401, the same as an unknown one.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# A role allows what the roles below it allow: an admin can do everything a reader can.
ROLE_LEVEL = {"reader": 1, "admin": 2}


def authenticate(
    key: Annotated[str | None, Security(api_key_header)],
    db: Annotated[Session, Depends(get_db)],
) -> ApiKey:
    """Return the active key sent with the request, or answer 401."""
    found = ApiKeyRepository(db).find_active(hash_key(key)) if key else None
    if found is None:
        # Same answer for a missing, unknown or revoked key: do not tell which one it was.
        logger.warning("Request refused: missing, unknown or revoked API key")
        raise HTTPException(
            status_code=401,
            detail="Missing, unknown or revoked API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return found


def require_role(minimum: str) -> Callable[[ApiKey], ApiKey]:
    """Build a dependency that answers 403 when the role of the key is below `minimum`."""

    def check(key: Annotated[ApiKey, Depends(authenticate)]) -> ApiKey:
        if ROLE_LEVEL[key.role] < ROLE_LEVEL[minimum]:
            logger.warning(
                "Request refused: key #%s has the role %s, %s is needed", key.id, key.role, minimum
            )
            raise HTTPException(status_code=403, detail="This key does not allow this action")
        return key

    return check


require_reader = require_role("reader")
require_admin = require_role("admin")
