import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, User


def log_action(
    session: AsyncSession,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    data: dict | None = None,
) -> None:
    """Adds an audit row to the current transaction (committed with the change itself)."""
    session.add(
        AuditLog(
            actor_user_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            data=data,
        )
    )
