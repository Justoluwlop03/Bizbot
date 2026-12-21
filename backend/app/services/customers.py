from sqlalchemy.orm import Session

from ..models import Customer


def get_or_create(db: Session, telegram_id: int, name: str | None = None, username: str | None = None,
                  is_test: bool = False) -> Customer:
    c = db.query(Customer).filter(Customer.telegram_id == telegram_id).one_or_none()
    if c is None:
        c = Customer(telegram_id=telegram_id, name=name, username=username, is_test=is_test, notes=[])
        db.add(c)
        db.flush()
    else:
        if name and not c.name:
            c.name = name
        if username and c.username != username:
            c.username = username
    return c


def display_name(c: Customer) -> str:
    if c.name:
        return c.name + (f" (@{c.username})" if c.username else "")
    return f"@{c.username}" if c.username else f"Customer #{c.id}"
