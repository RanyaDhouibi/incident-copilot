from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import ApiKey


class ApiKeyRepository:
    """Stores the API keys by hash. Like the others, it never commits."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, name: str, role: str, key_hash: str) -> ApiKey:
        key = ApiKey(name=name, role=role, key_hash=key_hash)
        self.session.add(key)
        self.session.flush()
        return key

    def find_active(self, key_hash: str) -> ApiKey | None:
        """Return the key with this hash, unless it was revoked."""
        statement = select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
        return self.session.scalars(statement).first()

    def revoke(self, key_id: int) -> str:
        """Revoke a key. Return "revoked", "already_revoked" or "not_found"."""
        key = self.session.get(ApiKey, key_id)
        if key is None:
            return "not_found"
        if key.revoked_at is not None:
            return "already_revoked"
        key.revoked_at = datetime.now(UTC)
        self.session.flush()
        return "revoked"

    def list_all(self) -> list[ApiKey]:
        return list(self.session.scalars(select(ApiKey).order_by(ApiKey.id)))
