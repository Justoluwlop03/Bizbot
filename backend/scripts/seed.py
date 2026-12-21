"""Prepare the database: run migrations, create the owner account and add two basic safety rules for the bot.

No products, prices or shop facts are added: the owner enters real ones in the dashboard.

Usage:  python -m scripts.seed            (prompts for the owner's details)
        SEED_OWNER_EMAIL=.. SEED_OWNER_PASSWORD=.. python -m scripts.seed   (non-interactive)
        python -m scripts.seed --demo     (ALSO adds a made-up demo shop: 10 products, 15 days of rates,
                                           delivery fees, policies and FAQs — for trying the system only)
"""
from __future__ import annotations

import getpass
import io
import math
import os
import sys
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import SessionLocal  # noqa: E402
from app.main import run_migrations  # noqa: E402
from app.models import FAQ, GoldRate, KnowledgeEntry, Product, ProductPhoto, Role, User  # noqa: E402
from app.settings_store import set_setting  # noqa: E402
from app.security import hash_password, validate_password_strength  # noqa: E402
from app.storage import save_image  # noqa: E402
from app.timeutil import today  # noqa: E402

BASE_RATES = {"18k": 82_000, "21k": 95_000, "22k": 99_500, "24k": 108_000}

PRODUCTS = [
    dict(name="Classic Cuban Link Chain", category="chain", karat="21k", weight_g=12.5, pricing_mode="calculated",
         workmanship_fee=45_000, floor_price=1_200_000, stock_qty=3, size="55cm", tags=["men", "cuban link", "gift"],
         public_description="Solid 21k Cuban link chain with a secure box clasp. Heavy, shiny and made to last.",
         ai_notes="Our best seller for men. Suggest pairing with the Signet Ring. Popular as a birthday gift from wives."),
    dict(name="Ladies Rope Chain", category="chain", karat="18k", weight_g=6.8, pricing_mode="calculated",
         workmanship_fee=25_000, stock_qty=4, size="45cm", tags=["women", "everyday", "gift"],
         public_description="Delicate 18k rope chain that catches the light beautifully. Perfect for everyday wear.",
         ai_notes="Upsell with the Heart Pendant. Great gift for wife or mum."),
    dict(name="Diamond Solitaire Engagement Ring", category="ring", karat="18k", weight_g=3.4, pricing_mode="fixed",
         fixed_price=1_450_000, floor_price=1_350_000, stones="0.5ct lab diamond, VS clarity", stock_qty=2,
         size="Sizes 5–9 (resizing free)", tags=["wedding", "engagement", "women", "diamond"],
         public_description="Timeless 18k solitaire with a sparkling 0.5ct lab-grown diamond in a 4-claw setting.",
         ai_notes="Ask ring size and whether it's a surprise. Mention free resizing. Pair with the Wedding Band Set."),
    dict(name="His & Hers Wedding Band Set", category="set", karat="22k", weight_g=9.0, pricing_mode="calculated",
         workmanship_fee=60_000, floor_price=900_000, stock_qty=2, size="Any size, made to order in 3 days",
         tags=["wedding", "couples"], public_description="Matching 22k comfort-fit wedding bands, polished finish.",
         ai_notes="Couples love free name engraving inside (mention it). Ask wedding date to plan delivery."),
    dict(name="Gold Hoop Earrings", category="earrings", karat="18k", weight_g=4.1, pricing_mode="calculated",
         workmanship_fee=18_000, stock_qty=6, size="30mm", tags=["women", "everyday", "gift"],
         public_description="Lightweight 18k hoops, comfortable for all-day wear.",
         ai_notes="Affordable gift. Suggest for teenage daughters and birthdays."),
    dict(name="Heart Pendant", category="pendant", karat="21k", weight_g=2.6, pricing_mode="fixed",
         fixed_price=285_000, sale_price=259_000, stock_qty=5, tags=["gift", "women", "valentine"],
         public_description="Polished 21k heart pendant. Chain sold separately.",
         ai_notes="Currently on sale — great for Valentine's and anniversaries. Pair with Ladies Rope Chain."),
    dict(name="Twisted Bangle", category="bangle", karat="22k", weight_g=15.2, pricing_mode="calculated",
         workmanship_fee=55_000, stock_qty=2, size="Medium (6.5cm)", tags=["women", "traditional", "wedding"],
         public_description="Traditional 22k twisted bangle with a rich yellow colour.",
         ai_notes="Popular for traditional weddings and aso-ebi. Sold singly or in pairs."),
    dict(name="Men's Signet Ring", category="ring", karat="21k", weight_g=8.3, pricing_mode="calculated",
         workmanship_fee=40_000, stock_qty=3, size="Sizes 9–12", tags=["men", "gift"],
         public_description="Bold 21k signet ring, ready for custom initials.",
         ai_notes="Initial engraving is extra — collect details and request a custom quote."),
    dict(name="Custom Name Necklace", category="custom", karat="18k", weight_g=None, pricing_mode="on_request",
         stock_qty=99, tags=["custom", "gift", "name"],
         public_description="Your name or a loved one's name, handcrafted in 18k gold. Ready in 7 days.",
         ai_notes="Collect: name/text, font style, chain length, deadline. Then request_owner_approval (price_on_request)."),
    dict(name="24k Bridal Jewellery Set", category="set", karat="24k", weight_g=48.0, pricing_mode="on_request",
         stock_qty=1, stones="Ruby accents", tags=["wedding", "bridal", "luxury"],
         public_description="Statement 24k bridal set: necklace, earrings and bracelet with ruby accents.",
         ai_notes="High-value. Always hand off to the owner after collecting wedding date and budget."),
]

KNOWLEDGE = [
    ("about", "About us", "Golden Touch Jewellery has sold genuine gold jewellery in Lagos since 2012. Every piece is tested and hallmarked."),
    ("hours", "Opening hours", "Monday–Saturday 9am–7pm. Closed Sundays and public holidays."),
    ("location", "Shop address", "Shop 14, Balogun Market Complex, Lagos Island. Pickup available during opening hours."),
    ("delivery", "Delivery", "Same-day delivery on Lagos Island and Mainland for orders paid before 2pm. Outside Lagos: 2–4 working days via insured courier."),
    ("payment", "Payment methods", "Bank transfer only. We never ask for card PINs or OTPs."),
    ("payment", "Payment plans", "Pay 50% to reserve, balance within 30 days. Item is released when fully paid. Discounts apply to full payment only."),
    ("authenticity", "Authenticity guarantee", "All gold is tested with an XRF machine and stamped with its karat. You get a signed receipt stating karat and weight. Test it anywhere — if it's not what we said, full refund."),
    ("policies", "Returns & exchange", "Exchange within 7 days if unworn with receipt. No cash refunds except for authenticity issues."),
    ("policies", "Resizing & repairs", "Free resizing within 30 days of purchase. Repairs quoted after inspection."),
    ("policies", "Custom orders", "Custom pieces need a 60% deposit and take 7–14 days. Deposits are non-refundable once work begins."),
    ("never_say", "No guarantees on gold prices", "Never promise that gold prices will go up or that jewellery is an investment."),
    ("never_say", "No unofficial discounts", "Never promise free delivery or free gifts unless written in the knowledge base."),
]

FAQS = [
    ("Is your gold original?", "Yes — every piece is XRF-tested, stamped with its karat and comes with a signed receipt showing karat and weight."),
    ("Do you deliver outside Lagos?", "Yes, to anywhere in Nigeria by insured courier in 2–4 working days."),
    ("Can I pay small small?", "Yes: pay 50% to reserve and the balance within 30 days. The item is released when fully paid."),
    ("Why does the price change every day?", "Our prices follow the daily gold rate per gram, plus a fixed workmanship fee."),
    ("Can you engrave names?", "Yes, on rings and bands. Tell us the text and we'll confirm the price."),
    ("Do you buy old gold?", "Yes, we buy and exchange old gold at our daily buy-back rate after testing."),
]


def sample_image(seed: int) -> bytes:
    """A soft gold 'product shot' so the dashboard isn't empty before real photos are added."""
    w = h = 900
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    hue_shift = (seed * 17) % 40
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(28 + 20 * t), int(24 + 14 * t), int(20 + 10 * t + hue_shift / 4)))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([180, 180, 720, 720], fill=(120, 90, 30))
    img = Image.blend(img, glow.filter(ImageFilter.GaussianBlur(120)), 0.55)
    d = ImageDraw.Draw(img)
    cx, cy = w // 2, h // 2
    shape = seed % 3
    for i in range(34, 0, -1):
        c = (min(255, 200 + i * 2), min(230, 150 + i * 2), 40 + i)
        if shape == 0:  # ring
            d.ellipse([cx - 210 + i, cy - 160 + i, cx + 210 - i, cy + 160 - i], outline=c, width=3)
        elif shape == 1:  # chain links
            for k in range(7):
                a = k / 7 * 2 * math.pi
                x, y = cx + 230 * math.cos(a), cy + 230 * math.sin(a)
                d.ellipse([x - 70 + i, y - 45 + i / 2, x + 70 - i, y + 45 - i / 2], outline=c, width=2)
        else:  # pendant
            d.polygon([(cx, cy + 220 - i), (cx - 200 + i, cy - 40), (cx - 110, cy - 170 + i),
                       (cx, cy - 90 + i), (cx + 110, cy - 170 + i), (cx + 200 - i, cy - 40)], outline=c)
    d.ellipse([cx - 60, cy - 120, cx - 20, cy - 80], fill=(255, 245, 210))
    out = io.BytesIO()
    img.filter(ImageFilter.SMOOTH).save(out, "JPEG", quality=88)
    return out.getvalue()


def ensure_owner(db) -> None:
    if db.query(User).count():
        print("• Users already exist — skipping owner account.")
        return
    email = os.environ.get("SEED_OWNER_EMAIL")
    password = os.environ.get("SEED_OWNER_PASSWORD")
    name = os.environ.get("SEED_OWNER_NAME", "Owner")
    if not email:
        if not sys.stdin.isatty():
            print("• No SEED_OWNER_EMAIL set — create the owner on the website's first-run setup screen.")
            return
        name = input("Owner name: ").strip() or "Owner"
        email = input("Owner email: ").strip()
    while not password or validate_password_strength(password):
        if password:
            print("  " + validate_password_strength(password))
        password = getpass.getpass("Owner password (10+ chars, upper, lower, number): ")
    db.add(User(name=name, email=email.lower(), password_hash=hash_password(password), role=Role.owner.value))
    print(f"• Owner account created for {email}")


def main() -> None:
    run_migrations()
    db = SessionLocal()
    try:
        ensure_owner(db)
        if not db.query(KnowledgeEntry).count():
            for i, (section, title, content) in enumerate(k for k in KNOWLEDGE if k[0] == "never_say"):
                db.add(KnowledgeEntry(section=section, title=title, content=content, position=i))
            print("• Basic safety rules for the bot added (edit them under Teach the AI)")
        if "--demo" not in sys.argv:
            db.commit()
            print("Done ✨  Add your rates, products and shop info in the dashboard.")
            return
        print("• --demo: adding a made-up demo shop")
        set_setting(db, "delivery_fees", {"Lagos Island": 3000, "Lagos Mainland": 2500, "Outside Lagos": 7000})
        d0 = today()
        if not db.query(GoldRate).count():
            for back in range(14, -1, -1):
                d = d0 - timedelta(days=back)
                wobble = math.sin(back / 2.3) * 0.018 + (14 - back) * 0.0012
                for k, base in BASE_RATES.items():
                    price = int(round(base * (1 + wobble) / 100) * 100)
                    db.add(GoldRate(date=d, karat=k, price_per_gram=price, buyback_per_gram=int(price * 0.88),
                                    set_by="seed"))
            print("• 15 days of sample gold rates added (including today)")
        if not db.query(Product).count():
            for i, data in enumerate(PRODUCTS):
                if data.get("sale_price"):
                    data = {**data, "sale_start": d0 - timedelta(days=2), "sale_end": d0 + timedelta(days=12)}
                p = Product(**data)
                db.add(p)
                db.flush()
                url, key = save_image(sample_image(i))
                db.add(ProductPhoto(product_id=p.id, url=url, storage_key=key, position=0))
            print(f"• {len(PRODUCTS)} sample products added")
        if db.query(KnowledgeEntry).filter(KnowledgeEntry.section != "never_say").count() == 0:
            base = db.query(KnowledgeEntry).count()
            for i, (section, title, content) in enumerate(k for k in KNOWLEDGE if k[0] != "never_say"):
                db.add(KnowledgeEntry(section=section, title=title, content=content, position=base + i))
        if not db.query(FAQ).count():
            for i, (q, a) in enumerate(FAQS):
                db.add(FAQ(question=q, answer=a, position=i))
            print("• Demo knowledge base and FAQs added")
        db.commit()
        print("Done ✨")
    finally:
        db.close()


if __name__ == "__main__":
    main()
