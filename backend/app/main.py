import calendar
import os
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import List, Literal, Optional
from zoneinfo import ZoneInfo

import bcrypt
import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models as M
from .db import Base, SessionLocal, engine, get_db, utcnow
from .seed import seed_if_empty

TZ = ZoneInfo(os.getenv("TIMEZONE", "Africa/Dar_es_Salaam"))
JWT_SECRET = os.getenv("JWT_SECRET", "dev-only-change-me")
JWT_ALG = "HS256"
TOKEN_HOURS = 12
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

D = Decimal
Role = Literal["admin", "pharmacist", "storekeeper", "dispenser"]
STAFF = ("admin", "pharmacist", "storekeeper", "dispenser")


def q2(x) -> Decimal:
    return D(x).quantize(D("0.01"))


def local_today() -> date:
    return datetime.now(TZ).date()


def utc_naive(local_dt: datetime) -> datetime:
    return local_dt.astimezone(timezone.utc).replace(tzinfo=None)


def local_range_utc(start: date, end_excl: date):
    s = utc_naive(datetime.combine(start, time.min, tzinfo=TZ))
    e = utc_naive(datetime.combine(end_excl, time.min, tzinfo=TZ))
    return s, e


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_if_empty(db)
    yield


app = FastAPI(title="MediTrack API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
bearer = HTTPBearer(auto_error=True)


# ---------------- Schemas ----------------
class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=6)
    role: Role
    preferred_locale: Literal["sw", "en"] = "sw"


class MedicineIn(BaseModel):
    sku: str = Field(min_length=1, max_length=60)
    generic_name: str = Field(min_length=1, max_length=160)
    brand_name: Optional[str] = None
    dosage_form: str = Field(min_length=1, max_length=60)
    strength: Optional[str] = None
    barcode_gtin: Optional[str] = None
    drug_class: Literal["otc", "prescription", "controlled"]
    base_unit: str = "unit"
    reorder_level: Decimal = Decimal("0")
    requires_cold_chain: bool = False


class GRNIn(BaseModel):
    medicine_id: int
    batch_no: str = Field(min_length=1, max_length=80)
    expiry_date: date
    mfg_date: Optional[date] = None
    supplier: Optional[str] = None
    qty: Decimal = Field(gt=0)
    cost_price: Decimal = Field(ge=0)
    selling_price: Decimal = Field(gt=0)


class SaleItem(BaseModel):
    medicine_id: int
    qty: Decimal = Field(gt=0)


class SaleIn(BaseModel):
    items: List[SaleItem] = Field(min_length=1)
    customer_name: Optional[str] = None
    prescriber_name: Optional[str] = None
    payment_method: str = "cash"
    amount_paid: Optional[Decimal] = None  # None = paid in full


class ReturnIn(BaseModel):
    line_id: int
    qty: Decimal = Field(gt=0)
    destination: Literal["SALEABLE", "QUARANTINE"]
    reason: str = ""


class BatchStatusIn(BaseModel):
    status: Literal["ACTIVE", "QUARANTINED"]
    reason: str = Field(min_length=3)


class RecallIn(BaseModel):
    batch_id: int
    reason: str = Field(min_length=3)


class ExpenseIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=60)
    amount: Decimal = Field(gt=0)
    payment_method: str = "cash"
    expense_date: date


class TempIn(BaseModel):
    storage_unit: str = Field(min_length=2, max_length=100)
    temp_c: Decimal
    min_allowed_c: Decimal = Decimal("2.0")
    max_allowed_c: Decimal = Decimal("8.0")


# ---------------- Auth & RBAC ----------------
def hash_pw(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def check_pw(p: str, h: str) -> bool:
    return bcrypt.checkpw(p.encode(), h.encode())


def user_out(u: M.User) -> dict:
    return {"id": u.id, "full_name": u.full_name, "username": u.username, "role": u.role, "preferred_locale": u.preferred_locale}


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> M.User:
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(M.User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "Inactive user")
    return user


def require(*roles: str):
    def dep(user: M.User = Depends(current_user)) -> M.User:
        if user.role not in roles:
            raise HTTPException(403, "Not allowed for your role")
        return user
    return dep


def audit(db: Session, actor: Optional[M.User], action: str, entity: str, entity_id, before=None, after=None):
    db.add(M.AuditLog(actor_id=actor.id if actor else None, action=action, entity=entity,
                      entity_id=str(entity_id), before_json=before, after_json=after))


# ---------------- Helpers ----------------
def refresh_expired(db: Session):
    """Expired batches are locked (EXPIRED) and their remaining stock is written off with an audit movement."""
    rows = db.scalars(select(M.Batch).where(M.Batch.status.in_(["ACTIVE", "QUARANTINED"]),
                                            M.Batch.expiry_date < local_today())).all()
    if not rows:
        return
    for b in rows:
        if b.qty_remaining > 0:
            # loss is booked to the expiry day so monthly/yearly reports stay accurate
            when = utc_naive(datetime.combine(b.expiry_date, time(23, 59), tzinfo=TZ))
            db.add(M.StockMovement(medicine_id=b.medicine_id, batch_id=b.id, movement_type="EXPIRED_WRITEOFF",
                                   qty_delta=-b.qty_remaining, reference_no=b.batch_no, created_by=None, created_at=when))
        b.qty_remaining = D(0)
        b.status = "EXPIRED"
    db.commit()


def batch_out(b: M.Batch) -> dict:
    return {"id": b.id, "medicine_id": b.medicine_id, "batch_no": b.batch_no, "supplier": b.supplier,
            "mfg_date": b.mfg_date.isoformat() if b.mfg_date else None, "expiry_date": b.expiry_date.isoformat(),
            "cost_price": str(b.cost_price), "selling_price": str(b.selling_price),
            "qty_remaining": str(b.qty_remaining), "status": b.status}


def med_out(m: M.Medicine) -> dict:
    return {"id": m.id, "sku": m.sku, "barcode_gtin": m.barcode_gtin, "generic_name": m.generic_name,
            "brand_name": m.brand_name, "dosage_form": m.dosage_form, "strength": m.strength,
            "drug_class": m.drug_class, "base_unit": m.base_unit, "reorder_level": str(m.reorder_level),
            "requires_cold_chain": m.requires_cold_chain}


def sale_out(s: M.Sale) -> dict:
    return {
        "id": s.id, "receipt_no": s.receipt_no, "created_at": s.created_at.isoformat() + "Z",
        "customer_name": s.customer_name, "prescriber_name": s.prescriber_name,
        "payment_method": s.payment_method, "payment_status": s.payment_status,
        "total_amount": str(s.total_amount), "amount_paid": str(s.amount_paid),
        "balance_due": str(max(s.total_amount - s.amount_paid, D(0))),
        "lines": [{"id": l.id, "medicine": l.medicine.generic_name, "batch_no": l.batch.batch_no,
                   "expiry_date": l.batch.expiry_date.isoformat(), "qty": str(l.qty),
                   "returned_qty": str(l.qty_returned), "unit_price": str(l.unit_price),
                   "line_total": str(q2((l.qty - l.qty_returned) * l.unit_price))} for l in s.lines],
    }


# ---------------- Auth ----------------
@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/v1/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(M.User).where(M.User.username == body.username))
    if not u or not u.is_active or not check_pw(body.password, u.password_hash):
        raise HTTPException(401, "Wrong username or password")
    token = jwt.encode({"sub": str(u.id), "role": u.role,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)},
                       JWT_SECRET, algorithm=JWT_ALG)
    return {"access_token": token, "token_type": "bearer", "user": user_out(u)}


@app.get("/api/v1/auth/me")
def me(u: M.User = Depends(current_user)):
    return user_out(u)


@app.post("/api/v1/users", status_code=201)
def create_user(body: UserIn, actor=Depends(require("admin")), db: Session = Depends(get_db)):
    if db.scalar(select(M.User).where(M.User.username == body.username)):
        raise HTTPException(409, "Username already exists")
    u = M.User(full_name=body.full_name, username=body.username, password_hash=hash_pw(body.password),
               role=body.role, preferred_locale=body.preferred_locale)
    db.add(u)
    db.flush()
    audit(db, actor, "USER_CREATE", "user", u.id, None, {"username": u.username, "role": u.role})
    db.commit()
    return user_out(u)


# ---------------- Medicines & stock ----------------
@app.get("/api/v1/medicines")
def list_medicines(q: Optional[str] = None, u: M.User = Depends(current_user), db: Session = Depends(get_db)):
    refresh_expired(db)
    stmt = select(M.Medicine).order_by(M.Medicine.generic_name)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(M.Medicine.generic_name).like(like),
                              func.lower(func.coalesce(M.Medicine.brand_name, "")).like(like),
                              func.lower(M.Medicine.sku).like(like),
                              func.coalesce(M.Medicine.barcode_gtin, "") == q))
    out = []
    t = local_today()
    for med in db.scalars(stmt).all():
        live = [b for b in med.batches if b.status == "ACTIVE" and b.expiry_date >= t and b.qty_remaining > 0]
        total = sum((b.qty_remaining for b in live), D(0))
        value = sum((b.qty_remaining * b.cost_price for b in live), D(0))
        out.append({**med_out(med), "stock_qty": str(total), "stock_value": str(q2(value)),
                    "low_stock": total <= med.reorder_level})
    return out


@app.post("/api/v1/medicines", status_code=201)
def create_medicine(body: MedicineIn, u: M.User = Depends(require("admin", "pharmacist", "storekeeper")),
                    db: Session = Depends(get_db)):
    if db.scalar(select(M.Medicine).where(M.Medicine.sku == body.sku)):
        raise HTTPException(409, "SKU already exists")
    m = M.Medicine(**body.model_dump())
    db.add(m)
    db.flush()
    audit(db, u, "MEDICINE_CREATE", "medicine", m.id, None, {"sku": m.sku})
    db.commit()
    return med_out(m)


@app.get("/api/v1/medicines/{medicine_id}/batches")
def medicine_batches(medicine_id: int, u: M.User = Depends(current_user), db: Session = Depends(get_db)):
    refresh_expired(db)
    rows = db.scalars(select(M.Batch).where(M.Batch.medicine_id == medicine_id).order_by(M.Batch.expiry_date)).all()
    return [batch_out(b) for b in rows]


@app.post("/api/v1/grn", status_code=201)
def goods_receipt(body: GRNIn, u: M.User = Depends(require("admin", "pharmacist", "storekeeper")),
                  db: Session = Depends(get_db)):
    med = db.get(M.Medicine, body.medicine_id)
    if not med:
        raise HTTPException(404, "Medicine not found")
    if body.expiry_date <= local_today():
        raise HTTPException(422, "Expiry date has already passed")
    if body.mfg_date and body.mfg_date >= body.expiry_date:
        raise HTTPException(422, "Manufacture date must be before expiry date")
    bno = body.batch_no.strip()
    b = db.scalar(select(M.Batch).where(M.Batch.medicine_id == med.id, M.Batch.batch_no == bno))
    if b:
        if b.expiry_date != body.expiry_date:
            raise HTTPException(409, "Batch already exists with a different expiry date")
        if b.status in ("RECALLED", "EXPIRED"):
            raise HTTPException(409, f"Batch is {b.status} and cannot receive stock")
        b.qty_remaining += body.qty
        b.selling_price = body.selling_price
    else:
        b = M.Batch(medicine_id=med.id, supplier=body.supplier, batch_no=bno, mfg_date=body.mfg_date,
                    expiry_date=body.expiry_date, cost_price=body.cost_price, selling_price=body.selling_price,
                    qty_remaining=body.qty, status="ACTIVE")
        db.add(b)
    db.flush()
    db.add(M.StockMovement(medicine_id=med.id, batch_id=b.id, movement_type="GRN", qty_delta=body.qty,
                           reference_no=bno, created_by=u.id))
    audit(db, u, "GRN", "batch", b.id, None, {"batch_no": bno, "qty": str(body.qty)})
    db.commit()
    return batch_out(b)


@app.patch("/api/v1/batches/{batch_id}/status")
def set_batch_status(batch_id: int, body: BatchStatusIn, u: M.User = Depends(require("admin", "pharmacist")),
                     db: Session = Depends(get_db)):
    b = db.get(M.Batch, batch_id)
    if not b:
        raise HTTPException(404, "Batch not found")
    if b.status in ("EXPIRED", "RECALLED"):
        raise HTTPException(409, f"Batch is {b.status}; status cannot change")
    if body.status == "ACTIVE" and b.expiry_date < local_today():
        raise HTTPException(409, "Expired batch cannot be activated")
    before = {"status": b.status}
    b.status = body.status
    audit(db, u, "BATCH_STATUS", "batch", b.id, before, {"status": body.status, "reason": body.reason})
    db.commit()
    return batch_out(b)


@app.get("/api/v1/alerts")
def alerts(u: M.User = Depends(current_user), db: Session = Depends(get_db)):
    refresh_expired(db)
    t = local_today()
    expiring = []
    for b in db.scalars(select(M.Batch).where(M.Batch.status == "ACTIVE", M.Batch.qty_remaining > 0)).all():
        days = (b.expiry_date - t).days
        if days <= 90:
            expiring.append({"batch_id": b.id, "medicine": b.medicine.generic_name, "batch_no": b.batch_no,
                             "expiry_date": b.expiry_date.isoformat(), "days_left": days,
                             "level": 30 if days <= 30 else 60 if days <= 60 else 90, "qty": str(b.qty_remaining)})
    expiring.sort(key=lambda x: x["days_left"])
    low = []
    for med in db.scalars(select(M.Medicine)).all():
        total = sum((b.qty_remaining for b in med.batches if b.status == "ACTIVE" and b.expiry_date >= t), D(0))
        if total <= med.reorder_level:
            low.append({"medicine_id": med.id, "medicine": med.generic_name, "qty": str(total),
                        "reorder_level": str(med.reorder_level)})
    quarantined = [batch_out(b) | {"medicine": b.medicine.generic_name}
                   for b in db.scalars(select(M.Batch).where(M.Batch.status == "QUARANTINED")).all()]
    return {"expiring": expiring, "low_stock": low, "quarantined": quarantined}


# ---------------- Sales (FEFO) ----------------
@app.post("/api/v1/sales", status_code=201)
def create_sale(body: SaleIn, idempotency_key: str = Header(alias="Idempotency-Key"),
                u: M.User = Depends(require("admin", "pharmacist", "dispenser")), db: Session = Depends(get_db)):
    if not idempotency_key or len(idempotency_key) > 100:
        raise HTTPException(400, "Idempotency-Key header required (max 100 chars)")
    existing = db.scalar(select(M.Sale).where(M.Sale.idempotency_key == idempotency_key))
    if existing:
        return sale_out(existing)  # retry-safe: never double-charge or double-deduct stock

    refresh_expired(db)
    sale = M.Sale(idempotency_key=idempotency_key, receipt_no=f"RCP-{datetime.now(TZ):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",
                  customer_name=body.customer_name, prescriber_name=body.prescriber_name,
                  payment_method=body.payment_method, payment_status="credit", total_amount=D(0),
                  amount_paid=D(0), dispensed_by=u.id)
    db.add(sale)
    db.flush()
    total = D(0)
    for item in body.items:
        med = db.get(M.Medicine, item.medicine_id)
        if not med:
            raise HTTPException(404, f"Medicine {item.medicine_id} not found")
        if med.drug_class in ("prescription", "controlled") and not body.prescriber_name:
            raise HTTPException(422, f"Prescriber name is required for {med.generic_name}")
        # FEFO: earliest expiry first; expired/quarantined/recalled batches are never selectable
        batches = db.scalars(
            select(M.Batch).where(M.Batch.medicine_id == med.id, M.Batch.status == "ACTIVE",
                                  M.Batch.qty_remaining > 0, M.Batch.expiry_date >= local_today())
            .order_by(M.Batch.expiry_date.asc(), M.Batch.id.asc()).with_for_update()
        ).all()
        available = sum((b.qty_remaining for b in batches), D(0))
        if available < item.qty:
            raise HTTPException(409, f"Not enough stock for {med.generic_name}: {available} available")
        remaining = item.qty
        for b in batches:
            if remaining <= 0:
                break
            take = min(b.qty_remaining, remaining)
            b.qty_remaining -= take
            remaining -= take
            db.add(M.SaleLine(sale_id=sale.id, medicine_id=med.id, batch_id=b.id, qty=take,
                              unit_price=b.selling_price, cost_at_sale=b.cost_price))
            db.add(M.StockMovement(medicine_id=med.id, batch_id=b.id, movement_type="SALE", qty_delta=-take,
                                   reference_no=sale.receipt_no, created_by=u.id))
            total += take * b.selling_price
        db.flush()

    paid = total if body.amount_paid is None else min(D(body.amount_paid), total)
    sale.total_amount = q2(total)
    sale.amount_paid = q2(paid)
    sale.payment_status = "paid" if paid >= total else ("partial" if paid > 0 else "credit")
    audit(db, u, "SALE_CREATE", "sale", sale.id, None, {"receipt": sale.receipt_no, "total": str(sale.total_amount)})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(M.Sale).where(M.Sale.idempotency_key == idempotency_key))
        if existing:
            return sale_out(existing)
        raise HTTPException(409, "Sale conflict, please retry")
    db.refresh(sale)
    return sale_out(sale)


@app.get("/api/v1/sales")
def list_sales(on: Optional[date] = Query(None, alias="date"), u: M.User = Depends(require(*STAFF)),
               db: Session = Depends(get_db)):
    day = on or local_today()
    s, e = local_range_utc(day, day + timedelta(days=1))
    rows = db.scalars(select(M.Sale).where(M.Sale.created_at >= s, M.Sale.created_at < e)
                      .order_by(M.Sale.created_at.desc())).all()
    return [sale_out(x) for x in rows]


@app.get("/api/v1/sales/{sale_id}")
def get_sale(sale_id: int, u: M.User = Depends(require(*STAFF)), db: Session = Depends(get_db)):
    s = db.get(M.Sale, sale_id)
    if not s:
        raise HTTPException(404, "Sale not found")
    return sale_out(s)


@app.post("/api/v1/sales/{sale_id}/return")
def return_item(sale_id: int, body: ReturnIn, u: M.User = Depends(require("admin", "pharmacist", "dispenser")),
                db: Session = Depends(get_db)):
    line = db.get(M.SaleLine, body.line_id)
    if not line or line.sale_id != sale_id:
        raise HTTPException(404, "Sale line not found")
    sale = line.sale
    if sale.payment_status == "voided":
        raise HTTPException(409, "Sale is voided")
    left = line.qty - line.qty_returned
    if body.qty > left:
        raise HTTPException(409, f"Only {left} can still be returned")
    batch = line.batch
    if body.destination == "SALEABLE":
        if batch.status != "ACTIVE" or batch.expiry_date < local_today():
            raise HTTPException(409, "Batch is not saleable; return it to QUARANTINE")
        batch.qty_remaining += body.qty
        mtype, delta = "RETURN_SALEABLE", body.qty
    else:
        mtype, delta = "RETURN_QUARANTINE", D(0)  # held outside saleable stock
    line.qty_returned += body.qty
    db.add(M.StockMovement(medicine_id=line.medicine_id, batch_id=batch.id, movement_type=mtype,
                           qty_delta=delta, reference_no=sale.receipt_no, created_by=u.id))
    audit(db, u, "RETURN", "sale_line", line.id, None, {"qty": str(body.qty), "destination": body.destination, "reason": body.reason})
    db.commit()
    return sale_out(sale)


@app.post("/api/v1/sales/{sale_id}/void")
def void_sale(sale_id: int, reason: str = Query(..., min_length=3), u: M.User = Depends(require("admin")),
              db: Session = Depends(get_db)):
    sale = db.get(M.Sale, sale_id)
    if not sale:
        raise HTTPException(404, "Sale not found")
    if sale.payment_status == "voided":
        raise HTTPException(409, "Already voided")
    before = {"payment_status": sale.payment_status, "total": str(sale.total_amount)}
    for line in sale.lines:
        back = line.qty - line.qty_returned
        if back > 0:
            if line.batch.status == "ACTIVE" and line.batch.expiry_date >= local_today():
                line.batch.qty_remaining += back
                delta = back
            else:
                delta = D(0)
            db.add(M.StockMovement(medicine_id=line.medicine_id, batch_id=line.batch_id, movement_type="RETURN_SALEABLE",
                                   qty_delta=delta, reference_no=f"VOID-{sale.receipt_no}", created_by=u.id))
            line.qty_returned = line.qty
    sale.payment_status = "voided"
    audit(db, u, "SALE_VOID", "sale", sale.id, before, {"payment_status": "voided", "reason": reason})
    db.commit()
    return sale_out(sale)


# ---------------- Recalls & traceability ----------------
@app.post("/api/v1/recalls", status_code=201)
def create_recall(body: RecallIn, u: M.User = Depends(require("admin", "pharmacist")), db: Session = Depends(get_db)):
    b = db.get(M.Batch, body.batch_id)
    if not b:
        raise HTTPException(404, "Batch not found")
    if b.status == "RECALLED":
        raise HTTPException(409, "Batch already recalled")
    before = {"status": b.status}
    b.status = "RECALLED"  # blocks all future dispensing immediately
    rec = M.Recall(batch_id=b.id, reason=body.reason, status="OPEN", initiated_by=u.id)
    db.add(rec)
    db.flush()
    db.add(M.StockMovement(medicine_id=b.medicine_id, batch_id=b.id, movement_type="RECALL_HOLD", qty_delta=D(0),
                           reference_no=f"RECALL-{rec.id}", created_by=u.id))
    audit(db, u, "RECALL", "batch", b.id, before, {"status": "RECALLED", "reason": body.reason})
    db.commit()
    return {"id": rec.id, "batch_no": b.batch_no, "status": rec.status, "trace": batch_trace(db, b)}


@app.patch("/api/v1/recalls/{recall_id}/close")
def close_recall(recall_id: int, u: M.User = Depends(require("admin")), db: Session = Depends(get_db)):
    rec = db.get(M.Recall, recall_id)
    if not rec:
        raise HTTPException(404, "Recall not found")
    rec.status = "CLOSED"
    audit(db, u, "RECALL_CLOSE", "recall", rec.id, {"status": "OPEN"}, {"status": "CLOSED"})
    db.commit()
    return {"id": rec.id, "status": rec.status}


@app.get("/api/v1/recalls")
def list_recalls(u: M.User = Depends(require(*STAFF)), db: Session = Depends(get_db)):
    rows = db.scalars(select(M.Recall).order_by(M.Recall.created_at.desc())).all()
    return [{"id": r.id, "batch_no": r.batch.batch_no, "medicine": r.batch.medicine.generic_name,
             "reason": r.reason, "status": r.status, "created_at": r.created_at.isoformat() + "Z"} for r in rows]


def batch_trace(db: Session, b: M.Batch) -> dict:
    rows = db.execute(select(M.Sale, M.SaleLine).join(M.SaleLine, M.SaleLine.sale_id == M.Sale.id)
                      .where(M.SaleLine.batch_id == b.id)).all()
    receipts = []
    for s, l in rows:
        net = l.qty - l.qty_returned
        if s.payment_status != "voided" and net > 0:
            receipts.append({"receipt_no": s.receipt_no, "customer": s.customer_name or "-",
                             "prescriber": s.prescriber_name or "-", "qty": str(net),
                             "date": s.created_at.isoformat() + "Z"})
    return {"batch": batch_out(b) | {"medicine": b.medicine.generic_name}, "supplier": b.supplier, "receipts": receipts}


@app.get("/api/v1/batches/{batch_id}/trace")
def trace(batch_id: int, u: M.User = Depends(require("admin", "pharmacist", "storekeeper")), db: Session = Depends(get_db)):
    b = db.get(M.Batch, batch_id)
    if not b:
        raise HTTPException(404, "Batch not found")
    return batch_trace(db, b)


# ---------------- Expenses & cold chain ----------------
@app.post("/api/v1/expenses", status_code=201)
def create_expense(body: ExpenseIn, u: M.User = Depends(require("admin")), db: Session = Depends(get_db)):
    e = M.Expense(**body.model_dump(), created_by=u.id)
    db.add(e)
    db.flush()
    audit(db, u, "EXPENSE_CREATE", "expense", e.id, None, {"amount": str(e.amount)})
    db.commit()
    return {"id": e.id, "title": e.title, "category": e.category, "amount": str(e.amount), "expense_date": e.expense_date.isoformat()}


@app.get("/api/v1/expenses")
def list_expenses(start: Optional[date] = None, end: Optional[date] = None, u: M.User = Depends(require("admin")),
                  db: Session = Depends(get_db)):
    stmt = select(M.Expense).order_by(M.Expense.expense_date.desc())
    if start:
        stmt = stmt.where(M.Expense.expense_date >= start)
    if end:
        stmt = stmt.where(M.Expense.expense_date <= end)
    return [{"id": e.id, "title": e.title, "category": e.category, "amount": str(e.amount),
             "expense_date": e.expense_date.isoformat()} for e in db.scalars(stmt).all()]


@app.post("/api/v1/temperature-logs", status_code=201)
def log_temperature(body: TempIn, u: M.User = Depends(current_user), db: Session = Depends(get_db)):
    excursion = body.temp_c < body.min_allowed_c or body.temp_c > body.max_allowed_c
    t = M.TempLog(**body.model_dump(), is_excursion=excursion, recorded_by=u.id)
    db.add(t)
    db.flush()
    if excursion:
        audit(db, u, "TEMP_EXCURSION", "temperature_log", t.id, None, {"temp_c": str(body.temp_c), "unit": body.storage_unit})
    db.commit()
    return {"id": t.id, "is_excursion": excursion, "temp_c": str(body.temp_c), "storage_unit": body.storage_unit}


@app.get("/api/v1/temperature-logs")
def list_temps(u: M.User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(M.TempLog).order_by(M.TempLog.recorded_at.desc()).limit(100)).all()
    return [{"id": r.id, "storage_unit": r.storage_unit, "temp_c": str(r.temp_c), "is_excursion": r.is_excursion,
             "recorded_at": r.recorded_at.isoformat() + "Z"} for r in rows]


# ---------------- Reports ----------------
@app.get("/api/v1/reports/summary")
def report(period: Literal["daily", "monthly", "yearly"] = "daily",
           on: Optional[date] = Query(None, alias="date"),
           u: M.User = Depends(require("admin")), db: Session = Depends(get_db)):
    refresh_expired(db)
    ref = on or local_today()
    if period == "daily":
        start, end = ref, ref + timedelta(days=1)
    elif period == "monthly":
        start = ref.replace(day=1)
        end = start + timedelta(days=calendar.monthrange(ref.year, ref.month)[1])
    else:
        start, end = date(ref.year, 1, 1), date(ref.year + 1, 1, 1)
    s_utc, e_utc = local_range_utc(start, end)

    sales = db.scalars(select(M.Sale).where(M.Sale.created_at >= s_utc, M.Sale.created_at < e_utc,
                                            M.Sale.payment_status != "voided")).all()
    revenue = cogs = D(0)
    methods: dict = {}
    buckets: dict = {}
    for sale in sales:
        local = sale.created_at.replace(tzinfo=timezone.utc).astimezone(TZ)
        key = None if period == "daily" else (local.strftime("%Y-%m-%d") if period == "monthly" else local.strftime("%Y-%m"))
        sale_rev = D(0)
        for ln in sale.lines:
            net = ln.qty - ln.qty_returned
            if net > 0:
                sale_rev += net * ln.unit_price
                cogs += net * ln.cost_at_sale
        revenue += sale_rev
        methods[sale.payment_method] = methods.get(sale.payment_method, D(0)) + sale.amount_paid
        if key:
            buckets.setdefault(key, D(0))
            buckets[key] += sale_rev

    losses = db.execute(select(M.StockMovement, M.Batch).join(M.Batch, M.StockMovement.batch_id == M.Batch.id)
                        .where(M.StockMovement.movement_type == "EXPIRED_WRITEOFF",
                               M.StockMovement.created_at >= s_utc, M.StockMovement.created_at < e_utc)).all()
    expired_loss = sum((-mv.qty_delta * b.cost_price for mv, b in losses), D(0))

    expenses = sum((e.amount for e in db.scalars(select(M.Expense).where(
        M.Expense.expense_date >= start, M.Expense.expense_date < end)).all()), D(0))

    stock_value = sum((b.qty_remaining * b.cost_price for b in db.scalars(select(M.Batch).where(
        M.Batch.status.in_(["ACTIVE", "QUARANTINED"]))).all()), D(0))

    gross = revenue - cogs
    net = gross - expenses - expired_loss
    return {
        "period": period, "start": start.isoformat(), "end": (end - timedelta(days=1)).isoformat(),
        "sales_count": len(sales), "revenue": str(q2(revenue)), "cogs": str(q2(cogs)),
        "gross_profit": str(q2(gross)), "expenses": str(q2(expenses)), "expired_loss": str(q2(expired_loss)),
        "net_profit": str(q2(net)), "stock_value": str(q2(stock_value)),
        "collected_by_method": {k: str(q2(v)) for k, v in methods.items()},
        "breakdown": [{"label": k, "revenue": str(q2(v))} for k, v in sorted(buckets.items())],
    }


@app.get("/api/v1/audit")
def audit_logs(limit: int = Query(100, le=500), u: M.User = Depends(require("admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(M.AuditLog).order_by(M.AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": r.id, "actor_id": r.actor_id, "action": r.action, "entity": r.entity, "entity_id": r.entity_id,
             "created_at": r.created_at.isoformat() + "Z"} for r in rows]
