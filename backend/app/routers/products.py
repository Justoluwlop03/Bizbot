"""Products (price tags), photos, CSV import/export and bulk tools."""
import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..audit import audit, diff
from ..db import get_db
from ..deps import current_user, owner_only
from ..models import PricingMode, Product, ProductPhoto, User
from ..pricing import get_price
from ..services import followups
from ..settings_store import get_setting
from ..storage import ImageError, StorageError, delete_image, save_image

router = APIRouter(prefix="/api/products", tags=["products"])

EDITABLE = ["name", "category", "karat", "weight_g", "size", "stones", "pricing_mode", "workmanship_fee",
            "fixed_price", "sale_price", "sale_start", "sale_end", "floor_price", "stock_qty", "in_stock",
            "public_description", "ai_notes", "tags"]


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=50)
    karat: str = Field(min_length=1, max_length=8)
    weight_g: float | None = Field(default=None, ge=0, le=10_000)
    size: str | None = Field(default=None, max_length=80)
    stones: str | None = Field(default=None, max_length=200)
    pricing_mode: PricingMode = PricingMode.calculated
    workmanship_fee: int = Field(default=0, ge=0)
    fixed_price: int | None = Field(default=None, ge=0)
    sale_price: int | None = Field(default=None, ge=0)
    sale_start: date | None = None
    sale_end: date | None = None
    floor_price: int | None = Field(default=None, ge=0)
    stock_qty: int = Field(default=1, ge=0)
    in_stock: bool = True
    public_description: str = ""
    ai_notes: str = ""
    tags: list[str] = []

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            t = t.strip().lower()
            if t and t not in out:
                out.append(t[:40])
        return out[:30]


def snapshot(p: Product) -> dict:
    return {k: (getattr(p, k).value if hasattr(getattr(p, k), "value") else getattr(p, k)) for k in EDITABLE}


def product_out(db: Session, p: Product, with_price: bool = True) -> dict:
    d = {"id": p.id, **snapshot(p), "archived": p.archived,
         "sale_start": p.sale_start.isoformat() if p.sale_start else None,
         "sale_end": p.sale_end.isoformat() if p.sale_end else None,
         "photos": [{"id": ph.id, "url": ph.url, "position": ph.position} for ph in p.photos],
         "updated_at": p.updated_at.isoformat() if p.updated_at else None}
    if with_price:
        d["price"] = get_price(db, p).to_dict()
    return d


def _get(db: Session, pid: int) -> Product:
    p = db.get(Product, pid)
    if p is None:
        raise HTTPException(404, "Product not found")
    return p


def _validate(db: Session, data: ProductIn) -> None:
    if data.karat not in get_setting(db, "karats"):
        raise HTTPException(422, f"Karat must be one of {', '.join(get_setting(db, 'karats'))}")
    if data.pricing_mode == PricingMode.calculated and not data.weight_g:
        raise HTTPException(422, "Calculated pricing needs a weight in grams")
    if data.pricing_mode == PricingMode.fixed and not data.fixed_price:
        raise HTTPException(422, "Fixed price tag needs a selling price")
    if data.sale_start and data.sale_end and data.sale_end < data.sale_start:
        raise HTTPException(422, "Sale end date is before the start date")


@router.get("")
def list_products(q: str = "", category: str = "", karat: str = "", stock: str = "", archived: bool = False,
                  db: Session = Depends(get_db), _: User = Depends(current_user)):
    query = db.query(Product).filter(Product.archived.is_(archived))
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(Product.name.ilike(like), Product.public_description.ilike(like),
                                 Product.stones.ilike(like)))
    if category:
        query = query.filter(Product.category == category)
    if karat:
        query = query.filter(Product.karat == karat)
    if stock == "in":
        query = query.filter(Product.in_stock.is_(True))
    elif stock == "out":
        query = query.filter(Product.in_stock.is_(False))
    items = query.order_by(Product.updated_at.desc()).all()
    return {"items": [product_out(db, p) for p in items],
            "categories": get_setting(db, "categories"), "karats": get_setting(db, "karats")}


@router.get("/catalogue.pdf")
def catalogue_pdf(sold_out: bool = False, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Customer-facing PDF catalogue grouped by category, priced at today's rates."""
    from ..catalogue import build_catalogue
    from ..timeutil import today

    pdf = build_catalogue(db, include_sold_out=sold_out)
    name = f"catalogue-{today().isoformat()}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/export.csv")
def export_csv(db: Session = Depends(get_db), _: User = Depends(current_user)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id"] + EDITABLE)
    for p in db.query(Product).filter(Product.archived.is_(False)).order_by(Product.id).all():
        s = snapshot(p)
        s["tags"] = ";".join(p.tags or [])
        w.writerow([p.id] + ["" if s[k] is None else s[k] for k in EDITABLE])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=products.csv"})


def _csv_val(key: str, raw: str):
    raw = (raw or "").strip()
    if key == "tags":
        return [t for t in raw.split(";") if t.strip()]
    if key == "in_stock":
        return raw.lower() in ("1", "true", "yes", "y")
    if key in ("weight_g",):
        return float(raw) if raw else None
    if key in ("workmanship_fee", "stock_qty"):
        return int(float(raw)) if raw else 0
    if key in ("fixed_price", "sale_price", "floor_price"):
        return int(float(raw)) if raw else None
    if key in ("sale_start", "sale_end"):
        return date.fromisoformat(raw) if raw else None
    if key == "pricing_mode":
        return raw or "calculated"
    if key in ("size", "stones"):
        return raw or None
    return raw


@router.post("/import")
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    text = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    created = updated = 0
    errors = []
    for i, row in enumerate(reader, start=2):
        try:
            data = ProductIn(**{k: _csv_val(k, row.get(k, "")) for k in EDITABLE if k in row})
            _validate(db, data)
        except HTTPException as e:
            errors.append(f"Row {i}: {e.detail}")
            continue
        except Exception as e:  # noqa: BLE001 - report any parse problem per row
            errors.append(f"Row {i}: {e}")
            continue
        pid = (row.get("id") or "").strip()
        p = db.get(Product, int(pid)) if pid.isdigit() else None
        if p is None:
            p = Product()
            db.add(p)
            created += 1
        else:
            updated += 1
        for k, v in data.model_dump().items():
            setattr(p, k, v.value if hasattr(v, "value") else v)
    audit(db, user.email, "products_import", "product", None, None, {"created": created, "updated": updated})
    db.commit()
    return {"created": created, "updated": updated, "errors": errors}


class BulkIn(BaseModel):
    ids: list[int]
    in_stock: bool | None = None
    workmanship_fee: int | None = Field(default=None, ge=0)
    archived: bool | None = None


@router.post("/bulk")
def bulk(data: BulkIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    products = db.query(Product).filter(Product.id.in_(data.ids)).all()
    for p in products:
        old = snapshot(p)
        was_in_stock = p.in_stock
        if data.in_stock is not None:
            p.in_stock = data.in_stock
        if data.workmanship_fee is not None:
            p.workmanship_fee = data.workmanship_fee
        if data.archived is not None:
            p.archived = data.archived
        o, n = diff(old, snapshot(p))
        if o or n:
            audit(db, user.email, "product_bulk_update", "product", p.id, o, n)
        followups.on_product_changed(db, p, was_in_stock=was_in_stock, old_sale=old["sale_price"])
    db.commit()
    return {"updated": len(products)}


class PreviewIn(ProductIn):
    id: int | None = None


@router.post("/price-preview")
def price_preview(data: PreviewIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Live preview: exactly what the bot will say today, for unsaved form values."""
    fields = data.model_dump(exclude={"id"})
    fields["pricing_mode"] = data.pricing_mode.value
    tmp = Product(**fields)
    tmp.id = data.id
    return get_price(db, tmp).to_dict()


@router.get("/{pid}")
def get_product(pid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    return product_out(db, _get(db, pid))


@router.post("")
def create_product(data: ProductIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _validate(db, data)
    p = Product(**{**data.model_dump(), "pricing_mode": data.pricing_mode.value})
    db.add(p)
    db.flush()
    audit(db, user.email, "product_create", "product", p.id, None, snapshot(p))
    db.commit()
    return product_out(db, p)


@router.put("/{pid}")
def update_product(pid: int, data: ProductIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _validate(db, data)
    p = _get(db, pid)
    old = snapshot(p)
    for k, v in data.model_dump().items():
        setattr(p, k, v.value if hasattr(v, "value") else v)
    o, n = diff(old, snapshot(p))
    if o or n:
        audit(db, user.email, "product_update", "product", p.id, o, n)
    followups.on_product_changed(db, p, was_in_stock=old["in_stock"], old_sale=old["sale_price"])
    db.commit()
    return product_out(db, p)


@router.post("/{pid}/duplicate")
def duplicate(pid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    src = _get(db, pid)
    p = Product(**{k: getattr(src, k) for k in EDITABLE})
    p.name = f"{src.name} (copy)"
    p.tags = list(src.tags or [])
    db.add(p)
    db.flush()
    for ph in src.photos:
        db.add(ProductPhoto(product_id=p.id, url=ph.url, storage_key=None, telegram_file_id=ph.telegram_file_id,
                            position=ph.position))
    audit(db, user.email, "product_duplicate", "product", p.id, None, {"from": src.id})
    db.commit()
    db.refresh(p)
    return product_out(db, p)


@router.post("/{pid}/archive")
def archive(pid: int, archived: bool = Query(True), db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = _get(db, pid)
    audit(db, user.email, "product_archive" if archived else "product_unarchive", "product", p.id,
          {"archived": p.archived}, {"archived": archived})
    p.archived = archived
    db.commit()
    return product_out(db, p)


def _delete_products(db: Session, products: list[Product], user: User) -> int:
    """Permanently delete products. Past orders keep the item name and price (product link set to empty);
    photos and customer interests go with the product. Image files shared with a duplicate are kept."""
    for p in products:
        audit(db, user.email, "product_delete", "product", p.id, snapshot(p), None)
        for ph in list(p.photos):
            shared = db.query(ProductPhoto).filter(ProductPhoto.url == ph.url, ProductPhoto.id != ph.id,
                                                   ProductPhoto.product_id.notin_([x.id for x in products])).count()
            if ph.storage_key and not shared:
                delete_image(ph.storage_key)
        db.delete(p)
    db.commit()
    return len(products)


@router.delete("/{pid}")
def delete_product(pid: int, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    return {"deleted": _delete_products(db, [_get(db, pid)], user)}


class BulkDeleteIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)


@router.post("/bulk-delete")
def bulk_delete(data: BulkDeleteIn, db: Session = Depends(get_db), user: User = Depends(owner_only)):
    products = db.query(Product).filter(Product.id.in_(data.ids)).all()
    return {"deleted": _delete_products(db, products, user)}


@router.post("/{pid}/photos")
async def upload_photos(pid: int, files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    p = _get(db, pid)
    limit = int(get_setting(db, "max_photos") or 6)
    if len(p.photos) + len(files) > limit:
        raise HTTPException(422, f"A product can have at most {limit} photos")
    pos = max([ph.position for ph in p.photos], default=-1) + 1
    for f in files:
        try:
            url, key = save_image(await f.read())
        except ImageError as e:
            raise HTTPException(422, str(e)) from e
        except StorageError as e:
            raise HTTPException(502, "Could not save the photo to storage. Check the Supabase settings and try again.") from e
        db.add(ProductPhoto(product_id=p.id, url=url, storage_key=key, position=pos))
        pos += 1
    audit(db, user.email, "product_photos_add", "product", p.id, None, {"count": len(files)})
    db.commit()
    db.refresh(p)
    return product_out(db, p)


class OrderIn(BaseModel):
    photo_ids: list[int]


@router.put("/{pid}/photos/order")
def reorder_photos(pid: int, data: OrderIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = _get(db, pid)
    by_id = {ph.id: ph for ph in p.photos}
    if set(data.photo_ids) != set(by_id):
        raise HTTPException(422, "Photo list does not match")
    for i, ph_id in enumerate(data.photo_ids):
        by_id[ph_id].position = i
    audit(db, user.email, "product_photos_reorder", "product", p.id, None, data.photo_ids)
    db.commit()
    db.refresh(p)
    return product_out(db, p)


@router.delete("/{pid}/photos/{photo_id}")
def delete_photo(pid: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ph = db.get(ProductPhoto, photo_id)
    if ph is None or ph.product_id != pid:
        raise HTTPException(404, "Photo not found")
    shared = db.query(ProductPhoto).filter(ProductPhoto.url == ph.url, ProductPhoto.id != ph.id).count()
    if not shared:
        delete_image(ph.storage_key)
    db.delete(ph)
    audit(db, user.email, "product_photo_delete", "product", pid, {"photo": ph.url}, None)
    db.commit()
    p = _get(db, pid)
    for i, x in enumerate(sorted(p.photos, key=lambda x: x.position)):
        x.position = i
    db.commit()
    return product_out(db, p)


@router.post("/{pid}/bot-preview")
def bot_preview(pid: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    from ..ai.agent import describe_product_preview

    p = _get(db, pid)
    return {"text": describe_product_preview(db, p)}
