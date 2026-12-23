from __future__ import annotations
from typing import Any
from psycopg import Connection


def tool_search_listings(conn: Connection, *, query: str) -> list[dict[str, Any]]:
    return []


def tool_check_availability(conn: Connection, *, business_id: str, target_date: str) -> list[dict[str, Any]]:
    return []


def tool_search_business_docs(conn: Connection, *, business_id: str, question: str) -> list[dict[str, Any]]:
    return []


def tool_search_travel(vertical: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": f"{vertical}_sim_1",
            "title": f"Sandbox {vertical.title()} ({params.get('origin', '')} -> {params.get('destination', '')})".strip(),
            "price_amount": 450000,
            "currency": "INR",
        }
    ]