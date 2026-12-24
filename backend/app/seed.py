import os
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import bcrypt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as M

TZ = ZoneInfo(os.getenv("TIMEZONE", "Africa/Dar_es_Salaam"))


def _hash(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def seed_if_empty(db: Session) -> None:
    """Creates default users on first run. Change passwords right after deploy (or set env vars)."""
    if db.scalar(select(func.count(M.User.id))):
        return
    users = [
        ("Admin", "admin", os.getenv("ADMIN_PASSWORD", "admin123"), "admin"),
        ("Pharmacist", "pharmacist", os.getenv("PHARMACIST_PASSWORD", "pharm123"), "pharmacist"),
        ("Storekeeper", "stock", os.getenv("STOCK_PASSWORD", "stock123"), "storekeeper"),
        ("Dispenser", "dispenser", os.getenv("DISPENSER_PASSWORD", "disp123"), "dispenser"),
    ]
    for full, username, pw, role in users:
        db.add(M.User(full_name=full, username=username, password_hash=_hash(pw), role=role, preferred_locale="sw"))
    db.commit()

    if os.getenv("DEMO_DATA", "1") != "1":
        return
    today = datetime.now(TZ).date()
    meds = [
        dict(sku="PAR500", generic="Paracetamol", brand="Panadol", form="tablet", strength="500mg", cls="otc", unit="tablet", reorder="100", cold=False),
        dict(sku="AMX500", generic="Amoxicillin", brand="Amoxil", form="capsule", strength="500mg", cls="prescription", unit="capsule", reorder="50", cold=False),
        dict(sku="ORS", generic="ORS Sachet", brand="Oralyte", form="sachet", strength=None, cls="otc", unit="sachet", reorder="30", cold=False),
        dict(sku="INS-R", generic="Insulin Regular", brand="Actrapid", form="injection", strength="100IU/ml", cls="prescription", unit="vial", reorder="10", cold=True),
        dict(sku="MOR10", generic="Morphine", brand=None, form="tablet", strength="10mg", cls="controlled", unit="tablet", reorder="20", cold=False),
    ]
    for m in meds:
        db.add(M.Medicine(sku=m["sku"], generic_name=m["generic"], brand_name=m["brand"], dosage_form=m["form"],
                          strength=m["strength"], drug_class=m["cls"], base_unit=m["unit"],
                          reorder_level=Decimal(m["reorder"]), requires_cold_chain=m["cold"]))
    db.flush()
    by_sku = {x.sku: x for x in db.scalars(select(M.Medicine))}
    # (sku, batch_no, days_to_expiry, qty, cost, selling) — two batches each to demo FEFO
    batches = [
        ("PAR500", "PA2401", 20, "200", "15000", "25000"), ("PAR500", "PA2507", 300, "500", "14000", "25000"),
        ("AMX500", "AM2402", 60, "80", "300000", "450000"), ("AMX500", "AM2510", 400, "300", "280000", "450000"),
        ("ORS", "OR2501", 200, "120", "500", "800"),
        ("INS-R", "IN2403", 150, "40", "6000000", "8000000"),
        ("MOR10", "MO2404", 365, "60", "300", "500"),
    ]
    for sku, bno, days, qty, cost, sell in batches:
        db.add(M.Batch(medicine_id=by_sku[sku].id, supplier="Demo Supplier", batch_no=bno,
                       expiry_date=today + timedelta(days=days), cost_price=Decimal(cost),
                       selling_price=Decimal(sell), qty_remaining=Decimal(qty), status="ACTIVE"))
    db.commit()
