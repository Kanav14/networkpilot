from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Message


def recent_messages(db: Session, contact_id: int, n: int = 6) -> list[Message]:
    rows = db.scalars(
        select(Message).where(Message.contact_id == contact_id, Message.content.is_not(None))
        .order_by(Message.sent_at.desc().nulls_last(), Message.id.desc()).limit(n))
    return list(rows)[::-1]


def fmt_messages(msgs: list[Message]) -> str:
    return "\n".join(f"- {'me' if m.direction == 'out' else 'them'}: {(m.content or '')[:250]}" for m in msgs)
