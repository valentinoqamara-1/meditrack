from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, utcnow

MONEY = Numeric(18, 2)
QTY = Numeric(18, 4)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(30))
    preferred_locale: Mapped[str] = mapped_column(String(5), default="sw")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(60), unique=True)
    barcode_gtin: Mapped[Optional[str]] = mapped_column(String(80))
    generic_name: Mapped[str] = mapped_column(String(160))
    brand_name: Mapped[Optional[str]] = mapped_column(String(160))
    dosage_form: Mapped[str] = mapped_column(String(60))
    strength: Mapped[Optional[str]] = mapped_column(String(60))
    drug_class: Mapped[str] = mapped_column(String(30))  # otc | prescription | controlled
    base_unit: Mapped[str] = mapped_column(String(30), default="unit")
    reorder_level: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    batches: Mapped[List["Batch"]] = relationship(back_populates="medicine")


class Batch(Base):
    __tablename__ = "medicine_batches"
    __table_args__ = (UniqueConstraint("medicine_id", "batch_no"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    supplier: Mapped[Optional[str]] = mapped_column(String(120))
    batch_no: Mapped[str] = mapped_column(String(80))
    mfg_date: Mapped[Optional[date]] = mapped_column(Date)
    expiry_date: Mapped[date] = mapped_column(Date, index=True)
    cost_price: Mapped[Decimal] = mapped_column(MONEY)
    selling_price: Mapped[Decimal] = mapped_column(MONEY)
    qty_remaining: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    # ACTIVE | QUARANTINED | EXPIRED | RECALLED
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    medicine: Mapped["Medicine"] = relationship(back_populates="batches")


class Sale(Base):
    __tablename__ = "sales"
    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    receipt_no: Mapped[str] = mapped_column(String(50), unique=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String(120))
    prescriber_name: Mapped[Optional[str]] = mapped_column(String(120))
    payment_method: Mapped[str] = mapped_column(String(30), default="cash")
    payment_status: Mapped[str] = mapped_column(String(20))  # paid | partial | credit | voided
    total_amount: Mapped[Decimal] = mapped_column(MONEY)
    amount_paid: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    dispensed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    lines: Mapped[List["SaleLine"]] = relationship(back_populates="sale", order_by="SaleLine.id")


class SaleLine(Base):
    __tablename__ = "sale_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    batch_id: Mapped[int] = mapped_column(ForeignKey("medicine_batches.id"))
    qty: Mapped[Decimal] = mapped_column(QTY)
    qty_returned: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    unit_price: Mapped[Decimal] = mapped_column(MONEY)
    cost_at_sale: Mapped[Decimal] = mapped_column(MONEY)
    sale: Mapped["Sale"] = relationship(back_populates="lines")
    medicine: Mapped["Medicine"] = relationship()
    batch: Mapped["Batch"] = relationship()


class StockMovement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("medicine_batches.id"))
    movement_type: Mapped[str] = mapped_column(String(30))
    qty_delta: Mapped[Decimal] = mapped_column(QTY)
    reference_no: Mapped[Optional[str]] = mapped_column(String(80))
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(60))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    payment_method: Mapped[str] = mapped_column(String(30), default="cash")
    expense_date: Mapped[date] = mapped_column(Date, index=True)
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class TempLog(Base):
    __tablename__ = "temperature_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    storage_unit: Mapped[str] = mapped_column(String(100))
    temp_c: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    min_allowed_c: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("2.0"))
    max_allowed_c: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("8.0"))
    is_excursion: Mapped[bool] = mapped_column(Boolean, default=False)
    recorded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Recall(Base):
    __tablename__ = "recalls"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("medicine_batches.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")  # OPEN | CLOSED
    initiated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    batch: Mapped["Batch"] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[Optional[str]] = mapped_column(String(80))
    before_json: Mapped[Optional[dict]] = mapped_column(JSON)
    after_json: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
