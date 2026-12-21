from typing import Any

from sqlalchemy.orm import Session

from .models import AuditLog


def _jsonable(v: Any) -> Any:
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return str(v)


def audit(db: Session, actor: str, action: str, entity: str, entity_id: Any = None,
          old: Any = None, new: Any = None) -> None:
    db.add(AuditLog(actor=actor, action=action, entity=entity,
                    entity_id=None if entity_id is None else str(entity_id),
                    old_value=_jsonable(old), new_value=_jsonable(new)))


def diff(old: dict, new: dict) -> tuple[dict, dict]:
    keys = [k for k in new if old.get(k) != new.get(k)]
    return {k: old.get(k) for k in keys}, {k: new.get(k) for k in keys}
