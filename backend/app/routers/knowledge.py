"""AI knowledge base: business info sections and FAQs."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..deps import current_user, owner_only
from ..models import FAQ, KnowledgeEntry, User

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])

SECTIONS = {
    "about": "About the business",
    "hours": "Opening hours",
    "location": "Location",
    "delivery": "Delivery areas, fees and times",
    "payment": "Payment methods & payment plans",
    "authenticity": "Authenticity, hallmark, testing & receipts",
    "policies": "Returns, exchange, resizing, repair & custom orders",
    "never_say": "Things the AI must never say or promise",
    "other": "Other",
}


def entry_out(e: KnowledgeEntry) -> dict:
    return {"id": e.id, "section": e.section, "title": e.title, "content": e.content, "enabled": e.enabled,
            "position": e.position, "updated_at": e.updated_at.isoformat() if e.updated_at else None}


def faq_out(f: FAQ) -> dict:
    return {"id": f.id, "question": f.question, "answer": f.answer, "enabled": f.enabled, "position": f.position,
            "updated_at": f.updated_at.isoformat() if f.updated_at else None}


@router.get("")
def get_all(db: Session = Depends(get_db), _: User = Depends(current_user)):
    entries = db.query(KnowledgeEntry).order_by(KnowledgeEntry.section, KnowledgeEntry.position, KnowledgeEntry.id).all()
    faqs = db.query(FAQ).order_by(FAQ.position, FAQ.id).all()
    return {"sections": SECTIONS, "entries": [entry_out(e) for e in entries], "faqs": [faq_out(f) for f in faqs]}


class EntryIn(BaseModel):
    section: str
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(max_length=20_000)
    enabled: bool = True


@router.post("/entries")
def create_entry(data: EntryIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    if data.section not in SECTIONS:
        raise HTTPException(422, "Unknown section")
    e = KnowledgeEntry(**data.model_dump())
    db.add(e)
    db.flush()
    audit(db, user.email, "knowledge_create", "knowledge", e.id, None, data.model_dump())
    db.commit()
    return entry_out(e)


@router.put("/entries/{eid}")
def update_entry(eid: int, data: EntryIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    e = db.get(KnowledgeEntry, eid)
    if e is None:
        raise HTTPException(404, "Entry not found")
    if data.section not in SECTIONS:
        raise HTTPException(422, "Unknown section")
    old = entry_out(e)
    for k, v in data.model_dump().items():
        setattr(e, k, v)
    audit(db, user.email, "knowledge_update", "knowledge", e.id,
          {k: old[k] for k in data.model_dump()}, data.model_dump())
    db.commit()
    return entry_out(e)


@router.delete("/entries/{eid}")
def delete_entry(eid: int, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    e = db.get(KnowledgeEntry, eid)
    if e is None:
        raise HTTPException(404, "Entry not found")
    audit(db, user.email, "knowledge_delete", "knowledge", e.id, entry_out(e), None)
    db.delete(e)
    db.commit()
    return {"ok": True}


class FaqIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=5000)
    enabled: bool = True


@router.post("/faqs")
def create_faq(data: FaqIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    pos = (db.query(FAQ).count())
    f = FAQ(**data.model_dump(), position=pos)
    db.add(f)
    db.flush()
    audit(db, user.email, "faq_create", "faq", f.id, None, data.model_dump())
    db.commit()
    return faq_out(f)


@router.put("/faqs/{fid}")
def update_faq(fid: int, data: FaqIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    f = db.get(FAQ, fid)
    if f is None:
        raise HTTPException(404, "FAQ not found")
    old = faq_out(f)
    for k, v in data.model_dump().items():
        setattr(f, k, v)
    audit(db, user.email, "faq_update", "faq", f.id, {k: old[k] for k in data.model_dump()}, data.model_dump())
    db.commit()
    return faq_out(f)


@router.delete("/faqs/{fid}")
def delete_faq(fid: int, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    f = db.get(FAQ, fid)
    if f is None:
        raise HTTPException(404, "FAQ not found")
    audit(db, user.email, "faq_delete", "faq", f.id, faq_out(f), None)
    db.delete(f)
    db.commit()
    return {"ok": True}


class ReorderIn(BaseModel):
    ids: list[int]


@router.put("/faqs-order")
def reorder_faqs(data: ReorderIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    faqs = {f.id: f for f in db.query(FAQ).filter(FAQ.id.in_(data.ids)).all()}
    for i, fid in enumerate(data.ids):
        if fid in faqs:
            faqs[fid].position = i
    audit(db, user.email, "faq_reorder", "faq", None, None, data.ids)
    db.commit()
    return {"ok": True}
