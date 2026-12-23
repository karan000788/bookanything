# app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from psycopg import Connection
from psycopg.errors import ExclusionViolation
import pandas as pd

from app.config import settings
from app.db import pool, get_conn

airports_df = pd.read_csv("data/clean_airports.csv").fillna("")
yelp_df = pd.read_csv("data/yelp.csv").fillna("")


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    try:
        yield
    finally:
        pool.close()


app = FastAPI(title="BookAnything Python API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/airports")
def search_airports(
    q: str = Query("", min_length=0),
    country: str = Query(""),
    limit: int = Query(20, ge=1, le=100),
):
    df = airports_df
    if country:
        df = df[df["Country_Name"].str.contains(country, case=False, na=False)]
    if q:
        mask = (
            df["IATA"].str.contains(q, case=False, na=False)
            | df["AirportName"].str.contains(q, case=False, na=False)
            | df["City_Name"].str.contains(q, case=False, na=False)
        )
        df = df[mask]
    cols = ["AirportName", "IATA", "ICAO", "City_Name", "Country_Name", "TimeZone", "GeoPointLat", "GeoPointLong"]
    return {"count": len(df), "items": df[cols].head(limit).to_dict(orient="records")}


@app.get("/reviews/summary")
def reviews_summary(business_id: str | None = None):
    df = yelp_df if not business_id else yelp_df[yelp_df["business_id"] == business_id]
    if df.empty:
        raise HTTPException(status_code=404, detail="No reviews found")
    stars_dist = df["stars"].value_counts().sort_index().to_dict()
    return {
        "total_reviews": int(len(df)),
        "avg_stars": round(float(df["stars"].mean()), 2),
        "stars_distribution": {int(k): int(v) for k, v in stars_dist.items()},
    }


class BookingCreate(BaseModel):
    staff_id: str
    service_id: str
    start_time: str  # ISO-8601 with timezone
    end_time: str    # ISO-8601 with timezone
    total_paise: int


@app.post("/bookings", status_code=201)
def create_booking(payload: BookingCreate, conn: Connection = Depends(get_conn)):
    try:
        with conn.cursor() as cur:
            row = cur.execute(
                """
                INSERT INTO public.bookings (staff_id, service_id, start_time, end_time, total_paise, status)
                VALUES (%s, %s, %s::timestamptamptz, %s::timestamptz, %s, 'confirmed')
                RETURNING id, status, total_paise
                """,
                (payload.staff_id, payload.service_id, payload.start_time, payload.end_time, payload.total_paise),
            ).fetchone()
            conn.commit()
            return {"id": str(row[0]), "status": row[1], "total_paise": row[2]}
    except ExclusionViolation:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Time slot already booked")