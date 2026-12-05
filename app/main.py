import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Depends, HTTPException, Request, BackgroundTasks
from fastapi.responses import RedirectResponse
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import engine, Base, get_db, redis_client, AsyncSessionLocal
from app.models import URL, Click
from app.schemas import URLCreate, URLResponse, AnalyticsResponse, TimeBucket
from app.utils import encode_base62, parse_device_type
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, FileResponse
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
DEFAULT_CACHE_TTL = 86400  # 24 hours

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await redis_client.aclose()

app = FastAPI(title="High-Throughput URL Shortener", lifespan=lifespan)


async def log_click_background(short_code: str, referrer: str | None, user_agent: str | None):
    """Writes click analytics asynchronously after the redirect response is sent."""
    device_type = parse_device_type(user_agent)
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(URL.id).where(URL.short_code == short_code))
        url_id = result.scalar_one_or_none()
        if url_id:
            click = Click(
                url_id=url_id,
                referrer=referrer or "Direct",
                device_type=device_type,
            )
            session.add(click)
            await session.commit()

@app.get("/", include_in_schema=False)
async def serve_dashboard():
    return FileResponse("static/index.html")

@app.post("/shorten", response_model=URLResponse, status_code=201)
async def create_short_url(payload: URLCreate, db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=payload.ttl_seconds) if payload.ttl_seconds else None

    new_url = URL(
        original_url=str(payload.original_url),
        short_code=payload.custom_alias,
        expires_at=expires_at,
    )
    db.add(new_url)

    try:
        # Flush to get the auto-generated sequence ID from PostgreSQL
        await db.flush()
        if not new_url.short_code:
            new_url.short_code = encode_base62(new_url.id)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Custom alias already in use")

    # Warm the cache immediately (Write-Through optimization for newly created links)
    cache_ttl = payload.ttl_seconds if payload.ttl_seconds else DEFAULT_CACHE_TTL
    await redis_client.set(f"url:{new_url.short_code}", new_url.original_url, ex=cache_ttl)

    return URLResponse(
        short_code=new_url.short_code,
        short_url=f"{BASE_URL}/{new_url.short_code}",
        original_url=new_url.original_url,
        expires_at=new_url.expires_at,
    )


@app.get("/{short_code}")
async def redirect_to_original(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    cache_key = f"url:{short_code}"
    cached_url = await redis_client.get(cache_key)

    # 1. Cache Hit
    if cached_url:
        if cached_url == "__NOT_FOUND__":
            raise HTTPException(status_code=404, detail="Short URL not found or expired")
        background_tasks.add_task(
            log_click_background,
            short_code,
            request.headers.get("referer"),
            request.headers.get("user-agent"),
        )
        return RedirectResponse(url=cached_url, status_code=307)

    # 2. Cache Miss -> Query PostgreSQL
    result = await db.execute(select(URL).where(URL.short_code == short_code))
    url_record = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if not url_record or (url_record.expires_at and url_record.expires_at <= now):
        # Negative caching for 60s to mitigate cache penetration on invalid slugs
        await redis_client.set(cache_key, "__NOT_FOUND__", ex=60)
        raise HTTPException(status_code=404, detail="Short URL not found or expired")

    # 3. Populate Redis with remaining TTL
    if url_record.expires_at:
        remaining_ttl = int((url_record.expires_at - now).total_seconds())
        ttl = max(1, min(remaining_ttl, DEFAULT_CACHE_TTL))
    else:
        ttl = DEFAULT_CACHE_TTL

    await redis_client.set(cache_key, url_record.original_url, ex=ttl)

    background_tasks.add_task(
        log_click_background,
        short_code,
        request.headers.get("referer"),
        request.headers.get("user-agent"),
    )
    return RedirectResponse(url=url_record.original_url, status_code=307)


@app.get("/analytics/{short_code}", response_model=AnalyticsResponse)
async def get_analytics(short_code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(URL).where(URL.short_code == short_code))
    url_record = result.scalar_one_or_none()
    if not url_record:
        raise HTTPException(status_code=404, detail="Short URL not found")

    # Total clicks
    total_res = await db.execute(
        select(func.count(Click.id)).where(Click.url_id == url_record.id)
    )
    total_clicks = total_res.scalar() or 0

    # Breakdown by device
    device_res = await db.execute(
        select(Click.device_type, func.count(Click.id))
        .where(Click.url_id == url_record.id)
        .group_by(Click.device_type)
    )
    by_device = {row[0]: row[1] for row in device_res.all()}

    # Breakdown by referrer
    ref_res = await db.execute(
        select(Click.referrer, func.count(Click.id))
        .where(Click.url_id == url_record.id)
        .group_by(Click.referrer)
    )
    by_referrer = {row[0]: row[1] for row in ref_res.all()}

    # Time-series aggregation (hourly buckets)
    hour_bucket = func.date_trunc("hour", Click.clicked_at).label("hour")
    time_res = await db.execute(
        select(hour_bucket, func.count(Click.id))
        .where(Click.url_id == url_record.id)
        .group_by(hour_bucket)
        .order_by(hour_bucket)
    )
    clicks_over_time = [TimeBucket(hour=row[0], clicks=row[1]) for row in time_res.all()]

    return AnalyticsResponse(
        short_code=url_record.short_code,
        original_url=url_record.original_url,
        total_clicks=total_clicks,
        by_device=by_device,
        by_referrer=by_referrer,
        clicks_over_time=clicks_over_time,
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)