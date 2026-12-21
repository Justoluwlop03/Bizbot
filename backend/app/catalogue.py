"""Customer-facing PDF catalogue: products grouped by category, with photos and today's prices.

Prices come from the same pricing engine the bot uses, so the PDF matches what customers are told today.
Private fields (floor price, AI notes, workmanship breakdown) are never included.
"""
from __future__ import annotations

import io
import logging
import urllib.request
from collections import OrderedDict
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Product
from .pricing import get_price, naira
from .settings_store import get_setting
from .timeutil import today

log = logging.getLogger(__name__)

FONT_DIR = Path(__file__).parent / "assets" / "fonts"
INK = colors.HexColor("#18181b")
MUTED = colors.HexColor("#71717a")
LINE = colors.HexColor("#e4e4e7")
GOLD = colors.HexColor("#a37f3c")
SOFT = colors.HexColor("#f6f4ef")
SALE = colors.HexColor("#b42318")

PLURAL = {
    "ring": "Rings", "chain": "Chains", "earrings": "Earrings", "earring": "Earrings", "bangle": "Bangles",
    "pendant": "Pendants", "set": "Sets", "bracelet": "Bracelets", "custom": "Custom pieces", "anklet": "Anklets",
    "necklace": "Necklaces", "watch": "Watches",
}

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
GUTTER = 8 * mm
FRAME_PAD = 6  # SimpleDocTemplate frames have 6pt inner padding on each side
CONTENT_W = PAGE_W - 2 * MARGIN - 2 * FRAME_PAD
CARD_W = (CONTENT_W - GUTTER) / 2
PHOTO_H = 52 * mm
# The gutter lives in the first column (as right padding), so each card keeps its full width.
COL_WIDTHS = [CARD_W + GUTTER, CARD_W]
GRID_STYLE = TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, -1), GUTTER),
    ("RIGHTPADDING", (1, 0), (1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 7 * mm),
])


def _fonts() -> tuple[str, str]:
    """Register Noto Sans (has the ₦ sign; the built-in PDF fonts don't)."""
    if "Noto" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Noto", str(FONT_DIR / "NotoSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("Noto-Bold", str(FONT_DIR / "NotoSans-Bold.ttf")))
        pdfmetrics.registerFontFamily("Noto", normal="Noto", bold="Noto-Bold", italic="Noto", boldItalic="Noto-Bold")
    return "Noto", "Noto-Bold"


def _styles() -> dict[str, ParagraphStyle]:
    reg, bold = _fonts()
    return {
        "shop": ParagraphStyle("shop", fontName=bold, fontSize=24, leading=29, textColor=INK),
        "sub": ParagraphStyle("sub", fontName=reg, fontSize=10.5, leading=15, textColor=MUTED),
        "cat": ParagraphStyle("cat", fontName=bold, fontSize=15, leading=19, textColor=INK),
        "count": ParagraphStyle("count", fontName=reg, fontSize=9, leading=12, textColor=MUTED, alignment=TA_RIGHT),
        "name": ParagraphStyle("name", fontName=bold, fontSize=11.5, leading=15, textColor=INK),
        "meta": ParagraphStyle("meta", fontName=reg, fontSize=8.5, leading=12, textColor=MUTED),
        "desc": ParagraphStyle("desc", fontName=reg, fontSize=9, leading=13, textColor=colors.HexColor("#3f3f46")),
        "price": ParagraphStyle("price", fontName=bold, fontSize=13, leading=17, textColor=GOLD),
        "note": ParagraphStyle("note", fontName=reg, fontSize=8.5, leading=12, textColor=MUTED),
        "empty": ParagraphStyle("empty", fontName=reg, fontSize=11, leading=16, textColor=MUTED, alignment=TA_CENTER),
    }


class _Placeholder(Flowable):
    """Soft box shown when a product has no photo."""

    def __init__(self, w: float, h: float, label: str):
        super().__init__()
        self.w, self.h, self.label = w, h, label

    def wrap(self, *_):
        return self.w, self.h

    def draw(self):
        c = self.canv
        c.setFillColor(SOFT)
        c.rect(0, 0, self.w, self.h, stroke=0, fill=1)
        c.setFillColor(MUTED)
        c.setFont(_fonts()[0], 9)
        c.drawCentredString(self.w / 2, self.h / 2 - 3, self.label)


def _load_photo(url: str) -> bytes | None:
    s = get_settings()
    try:
        if url.startswith("/media/"):
            path = Path(s.media_dir) / url.removeprefix("/media/")
            return path.read_bytes() if path.is_file() else None
        if url.startswith(("http://", "https://")):
            with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310 - our own storage URLs
                return r.read()
    except Exception:
        log.warning("Catalogue: could not load photo %s", url, exc_info=True)
    return None


def _photo(url: str | None, w: float, h: float) -> Flowable:
    raw = _load_photo(url) if url else None
    if not raw:
        return _Placeholder(w, h, "Photo coming soon")
    try:
        img = PILImage.open(io.BytesIO(raw)).convert("RGB")
        # Centre-crop to the card's shape so every card lines up, then shrink for a small file.
        target = w / h
        iw, ih = img.size
        if iw / ih > target:
            nw = int(ih * target)
            img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
        else:
            nh = int(iw / target)
            img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
        img.thumbnail((900, 900))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=82, optimize=True)
        buf.seek(0)
        return Image(buf, width=w, height=h)
    except Exception:
        log.warning("Catalogue: unreadable photo %s", url, exc_info=True)
        return _Placeholder(w, h, "Photo coming soon")


def _price_block(db: Session, p: Product, st: dict[str, ParagraphStyle]) -> list[Flowable]:
    q = get_price(db, p)
    if not p.in_stock:
        return [Paragraph("Sold out", st["price"].clone("sold", textColor=MUTED))]
    if q.mode == "on_request" or q.reason == "price_on_request":
        return [Paragraph("Price on request", st["price"])]
    if not q.available or q.total is None:
        return [Paragraph("Ask us for today's price", st["price"])]
    out: list[Flowable] = []
    if q.sale_active and q.regular_price and q.regular_price > q.total:
        out.append(Paragraph(f'{naira(q.total)} <font color="#71717a" size="9.5">'
                             f'<strike>{naira(q.regular_price)}</strike></font>', st["price"]))
        if q.sale_ends:
            out.append(Paragraph(f'<font color="#b42318">Sale ends {_nice_date(q.sale_ends)}</font>', st["note"]))
    else:
        out.append(Paragraph(naira(q.total), st["price"]))
    return out


def _nice_date(value: str | date) -> str:
    d = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return d.strftime("%-d %b %Y")


def _card(db: Session, p: Product, st: dict[str, ParagraphStyle]) -> list[Flowable]:
    photo = _photo(p.photos[0].url if p.photos else None, CARD_W, PHOTO_H)
    meta = [x for x in [p.karat, f"{p.weight_g:g} g" if p.weight_g else None, p.size, p.stones] if x]
    parts: list[Flowable] = [photo, Spacer(1, 3 * mm), Paragraph(escape(p.name), st["name"])]
    if meta:
        parts.append(Paragraph(escape("  ·  ".join(meta)), st["meta"]))
    if p.public_description:
        text = p.public_description.strip()
        if len(text) > 240:
            text = text[:237].rsplit(" ", 1)[0] + "…"
        parts += [Spacer(1, 1.5 * mm), Paragraph(escape(text), st["desc"])]
    parts += [Spacer(1, 2 * mm), *_price_block(db, p, st)]
    return parts  # a table cell takes a list of flowables; each row is kept whole by the table


def _category_title(cat: str) -> str:
    key = (cat or "other").strip().lower()
    return PLURAL.get(key, key.replace("_", " ").title() or "Other")


def build_catalogue(db: Session, include_sold_out: bool = False) -> bytes:
    """Render the catalogue PDF and return its bytes."""
    st = _styles()
    reg, _ = _fonts()
    shop = (get_setting(db, "business_name") or "").strip() or "Our collection"
    day = today()

    q = db.query(Product).filter(Product.archived.is_(False))
    if not include_sold_out:
        q = q.filter(Product.in_stock.is_(True))
    products = q.order_by(Product.category, Product.name).all()

    groups: "OrderedDict[str, list[Product]]" = OrderedDict()
    order = [c.lower() for c in (get_setting(db, "categories") or [])]
    for p in sorted(products, key=lambda p: (order.index(p.category.lower()) if p.category and p.category.lower() in order else 99,
                                             (p.category or "").lower(), p.name.lower())):
        groups.setdefault((p.category or "other").lower(), []).append(p)

    story: list[Flowable] = [
        Paragraph(escape(shop), st["shop"]),
        Spacer(1, 1.5 * mm),
        Paragraph(f"Gold jewellery catalogue  ·  {_nice_date(day)}", st["sub"]),
        Paragraph("Prices follow the daily gold rate and are correct for the date above. "
                  "Message us to confirm availability before paying.", st["sub"]),
        Spacer(1, 8 * mm),
    ]

    if not groups:
        story += [Spacer(1, 40 * mm), Paragraph("No products to show yet. Add products in the dashboard, "
                                                 "then generate the catalogue again.", st["empty"])]

    for cat, items in groups.items():
        header = Table([[Paragraph(_category_title(cat), st["cat"]),
                         Paragraph(f"{len(items)} piece{'s' if len(items) != 1 else ''}", st["count"])]],
                       colWidths=[CONTENT_W - 30 * mm, 30 * mm])
        header.setStyle(TableStyle([
            ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, GOLD), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        cards = [_card(db, p, st) for p in items]
        rows = [cards[i:i + 2] + ([""] if len(cards[i:i + 2]) == 1 else []) for i in range(0, len(cards), 2)]
        # One table per row of two cards, so pages break cleanly between rows; the category
        # title stays with its first row.
        tables = [Table([r], colWidths=COL_WIDTHS, hAlign="LEFT", style=GRID_STYLE) for r in rows]
        story.append(KeepTogether([header, Spacer(1, 5 * mm), tables[0]]))
        story.extend(tables[1:])
        story.append(Spacer(1, 4 * mm))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
        canvas.setFont(reg, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 8 * mm, f"{shop}  ·  Prices for {_nice_date(day)}")
        canvas.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                            bottomMargin=18 * mm, title=f"{shop} — catalogue {day.isoformat()}", author=shop,
                            subject="Gold jewellery catalogue")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
