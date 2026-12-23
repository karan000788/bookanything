from __future__ import annotations
import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Any
from fastapi import HTTPException
from psycopg import Connection
from app.core.booking_engine import transition_booking


def verify_webhook_signature(raw_body: bytes, signature_header: str | None, secret: str | None) -> bool:
    if not secret:
        return True
    if not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def create_payment_intent(
    conn: Connection,
    *,
    booking_id: str,
    provider: str = "stripe",
    kind: str = "charge",
    amount: int,
    currency: str = "INR",
    platform_fee_bps: int = 500,
) -> dict[str, Any]:
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be > 0")

    provider_ref = f"{provider}_sim_{secrets.token_hex(8)}"
    platform_fee = (amount * platform_fee_bps) // 10_000

    with conn.cursor() as cur:
        row = cur.execute(
            """
            INSERT INTO public.payments (booking_id, provider, provider_ref, kind, amount, platform_fee, currency, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
            RETURNING id, provider_ref, kind, amount, platform_fee, currency, status
            """,
            (booking_id, provider, provider_ref, kind, amount, platform_fee, currency),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=500, detail="Failed to create payment record")
    conn.commit()
    return {
        "payment_id": str(row[0]),
        "provider_ref": row[1],
        "kind": row[2],
        "amount": row[3],
        "platform_fee": row[4],
        "currency": row[5],
        "status": row[6],
    }


def process_payment_webhook(
    conn: Connection,
    *,
    provider_ref: str,
    event_status: str,
) -> dict[str, Any]:
    with conn.cursor() as cur:
        payment = cur.execute(
            "SELECT id, booking_id, status, kind FROM public.payments WHERE provider_ref = %s FOR UPDATE",
            (provider_ref,),
        ).fetchone()
        if not payment:
            raise HTTPException(status_code=404, detail="Payment reference not found")

        payment_id, booking_id, current_status, kind = str(payment[0]), str(payment[1]), payment[2], payment[3]
        if current_status == event_status:
            return {"payment_id": payment_id, "status": current_status, "idempotent_replay": True}

        cur.execute("UPDATE public.payments SET status = %s WHERE id = %s", (event_status, payment_id))
    conn.commit()

    if event_status == "succeeded" and kind == "charge":
        transition_booking(conn, booking_id, "confirmed", reason=f"Payment succeeded ({provider_ref})", actor_type="webhook")
    elif event_status == "failed":
        transition_booking(conn, booking_id, "failed", reason=f"Payment failed ({provider_ref})", actor_type="webhook")

    return {"payment_id": payment_id, "booking_id": booking_id, "status": event_status}


def capture_or_release_hold(
    conn: Connection,
    *,
    payment_id: str,
    action: str,
) -> dict[str, Any]:
    new_status = "succeeded" if action == "capture" else "released"
    with conn.cursor() as cur:
        row = cur.execute(
            "UPDATE public.payments SET status = %s WHERE id = %s AND status = 'authorised' RETURNING id, booking_id",
            (new_status, payment_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="Payment is not in 'authorised' hold state")
    conn.commit()
    return {"payment_id": str(row[0]), "booking_id": str(row[1]), "status": new_status}


def compute_refund_amount(
    *,
    paid_amount: int,
    start_at: datetime,
    free_cancel_hours: int = 24,
    now_utc: datetime | None = None,
) -> int:
    now_utc = now_utc or datetime.now(timezone.utc)
    hours_until_start = (start_at - now_utc).total_seconds() / 3600.0
    if hours_until_start >= free_cancel_hours:
        return paid_amount
    if hours_until_start >= free_cancel_hours / 2.0:
        return paid_amount // 2
    return 0


def refund_booking_payment(
    conn: Connection,
    *,
    booking_id: str,
    reason: str = "Customer cancelled",
    actor_id: str | None = None,
) -> dict[str, Any]:
    with conn.cursor() as cur:
        booking = cur.execute(
            """
            SELECT b.start_at, COALESCE((biz.policy_json->>'free_cancel_hours')::int, 24)
            FROM public.bookings b
            LEFT JOIN public.businesses biz ON biz.id = b.business_id
            WHERE b.id = %s
            """,
            (booking_id,),
        ).fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")

        payment = cur.execute(
            "SELECT id, amount, currency FROM public.payments WHERE booking_id = %s AND status = 'succeeded' LIMIT 1",
            (booking_id,),
        ).fetchone()

    transition_booking(conn, booking_id, "cancelled", reason=reason, actor_id=actor_id, actor_type="customer")

    if not payment:
        return {"booking_id": booking_id, "status": "cancelled", "refund_amount": 0}

    payment_id, paid_amount, currency = str(payment[0]), int(payment[1]), payment[2]
    refund_amount = compute_refund_amount(paid_amount=paid_amount, start_at=booking[0], free_cancel_hours=int(booking[1]))

    if refund_amount > 0:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.refunds (payment_id, booking_id, provider_refund_ref, amount, currency, reason, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'succeeded')
                """,
                (payment_id, booking_id, f"rfnd_{secrets.token_hex(6)}", refund_amount, currency, reason),
            )
        conn.commit()
        transition_booking(conn, booking_id, "refunded", reason="Refund issued", actor_id=actor_id, actor_type="system")

    return {"booking_id": booking_id, "refund_amount": refund_amount, "currency": currency}