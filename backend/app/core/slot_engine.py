from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class TimeWindow:
    start_utc: datetime
    end_utc: datetime


def generate_candidate_slots(
    *,
    target_date: date,
    business_tz: str,
    open_time: time,
    close_time: time,
    duration_minutes: int,
    buffer_minutes: int = 0,
    step_minutes: int = 15,
    break_start: time | None = None,
    break_end: time | None = None,
    busy_windows: list[TimeWindow] | None = None,
    now_utc: datetime | None = None,
    min_notice_minutes: int = 60,
) -> list[dict[str, str]]:
    tz = ZoneInfo(business_tz)
    now_utc = now_utc or datetime.now(timezone.utc)
    earliest_allowed = now_utc + timedelta(minutes=min_notice_minutes)
    busy_windows = busy_windows or []

    day_start_local = datetime.combine(target_date, open_time, tzinfo=tz)
    day_end_local = datetime.combine(target_date, close_time, tzinfo=tz)
    break_start_utc = datetime.combine(target_date, break_start, tzinfo=tz).astimezone(timezone.utc) if break_start else None
    break_end_utc = datetime.combine(target_date, break_end, tzinfo=tz).astimezone(timezone.utc) if break_end else None

    duration = timedelta(minutes=duration_minutes)
    buffer_td = timedelta(minutes=buffer_minutes)
    step = timedelta(minutes=step_minutes)

    results: list[dict[str, str]] = []
    cursor_local = day_start_local

    while cursor_local + duration <= day_end_local:
        slot_start_utc = cursor_local.astimezone(timezone.utc)
        slot_end_utc = (cursor_local + duration).astimezone(timezone.utc)
        occupied_end_utc = slot_end_utc + buffer_td

        if slot_start_utc >= earliest_allowed:
            hits_break = (
                break_start_utc is not None
                and break_end_utc is not None
                and slot_start_utc < break_end_utc
                and occupied_end_utc > break_start_utc
            )
            hits_busy = any(
                slot_start_utc < b.end_utc and occupied_end_utc > b.start_utc
                for b in busy_windows
            )
            if not hits_break and not hits_busy:
                results.append(
                    {
                        "start_utc": slot_start_utc.isoformat(),
                        "end_utc": slot_end_utc.isoformat(),
                        "start_local": cursor_local.isoformat(),
                        "end_local": (cursor_local + duration).isoformat(),
                    }
                )
        cursor_local += step

    return results


def select_best_fit_table(tables: list[dict], party_size: int) -> dict | None:
    """Pick the smallest active table whose capacity fits party_size (Module 12)."""
    eligible = [t for t in tables if t.get("active", True) and t.get("capacity", 0) >= party_size]
    if not eligible:
        return None
    eligible.sort(key=lambda t: (t["capacity"], t.get("name", "")))
    return eligible[0]