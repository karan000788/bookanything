from __future__ import annotations
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from fastapi import HTTPException
from psycopg import Connection
from psycopg.errors import ExclusionViolation

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"pending_payment", "confirmed", "expired", "cancelled"},
    "pending_payment": {"confirmed", "failed", "expired", "cancelled"},
    "confirmed": {"checked_in", "no_show", "cancelled"},
    "checked_in": {"completed"},
    "cancelled": {"refunded"},
    "failed": {"refunded"},
    "completed": set(),
    "no_show": set(),
    "expired": set(),
    "refunded": set(),
}


def generate_reference_code() -> str:
    return f"BA-{secrets.token_hex(4).upper()}"


def transition_booking(
    conn: Connection,
    booking_id: str,
    to_status: str,
    reason: str = "",
    actor_id: str | None = None,
    actor_type: str = "system",
) -> dict[str, Any]:
    with conn.cursor() as cur:
        row = cur.execute(
            "SELECT id, status, reference_code FROM public.bookings WHERE id = %s FOR UPDATE",
            (booking_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Booking not found")

        current_status = row[1]
        if to_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
            raise HTTPException(
                status_code=409,
                detail=f"Invalid booking transition: {current_status} -> {to_status}",
            )

        cur.execute(
            """
            UPDATE public.bookings
            SET status = %s::booking_status, updated_at = NOW()
            WHERE id = %s
            """,
            (to_status, booking_id),
        )
        cur.execute(
            """
            INSERT INTO public.booking_events (booking_id, from_status, to_status, reason, actor_id, actor_type)
            VALUES (%s, %s::booking_status, %s::booking_status, %s, %s, %s)
            """,
            (booking_id, current_status, to_status, reason, actor_id, actor_type),
        )
    conn.commit()
    return {"id": str(row[0]), "reference_code": row[2], "from_status": current_status, "status": to_status}


def create_native_booking(
    conn: Connection,
    *,
    vertical: str,
    business_id: str,
    resource_id: str,
    service_id: str | None,
    start_at: datetime,
    end_at: datetime,
    total_amount: int,
    deposit_amount: int = 0,
    currency: str = "INR",
    party_size: int = 1,
    notes: str = "",
    user_id: str | None = None,
    customer_id: str | None = None,
    source: str = "web",
    idempotency_key: str | None = None,
    hold_minutes: int = 10,
) -> dict[str, Any]:
    if end_at <= start_at:
        raise HTTPException(status_code=400, detail="end_at must be after start_at")

    if idempotency_key:
        with conn.cursor() as cur:
            existing = cur.execute(
                "SELECT id, reference_code, status, total_amount, currency FROM public.bookings WHERE idempotency_key = %s",
                (idempotency_key,),
            ).fetchone()
            if existing:
                return {
                    "id": str(existing[0]),
                    "reference_code": existing[1],
                    "status": existing[2],
                    "total_amount": existing[3],
                    "currency": existing[4],
                    "idempotent_replay": True,
                }

    initial_status = "pending_payment" if deposit_amount > 0 else "confirmed"
    hold_expires = datetime.now(timezone.utc) + timedelta(minutes=hold_minutes) if initial_status == "pending_payment" else None
    ref_code = generate_reference_code()

    try:
        with conn.cursor() as cur:
            booking = cur.execute(
                """
                INSERT INTO public.bookings (
                    reference_code, vertical, business_id, customer_id, user_id, resource_id,
                    status, start_at, end_at, hold_expires_at, total_amount, deposit_amount,
                    currency, source, idempotency_key
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s::booking_status, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, reference_code, status, total_amount, deposit_amount, currency, start_at, end_at
                """,
                (
                    ref_code,
                    vertical,
                    business_id,
                    customer_id,
                    user_id,
                    resource_id,
                    initial_status,
                    start_at,
                    end_at,
                    hold_expires,
                    total_amount,
                    deposit_amount,
                    currency,
                    source,
                    idempotency_key,
                ),
            ).fetchone()

            booking_id = str(booking[0])
            cur.execute(
                """
                INSERT INTO public.booking_slots (booking_id, resource_id, service_id, party_size, notes)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (booking_id, resource_id, service_id, party_size, notes),
            )
            cur.execute(
                """
                INSERT INTO public.booking_events (booking_id, from_status, to_status, reason, actor_id, actor_type)
                VALUES (%s, NULL, %s::booking_status, 'Booking created', %s, %s)
                """,
                (booking_id, initial_status, user_id, "customer" if user_id else "system"),
            )
        conn.commit()
        return {
            "id": booking_id,
            "reference_code": booking[1],
            "status": booking[2],
            "total_amount": booking[3],
            "deposit_amount": booking[4],
            "currency": booking[5],
            "start_at": booking[6].isoformat(),
            "end_at": booking[7].isoformat(),
        }
    except ExclusionViolation:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Requested time slot overlaps an existing active booking")