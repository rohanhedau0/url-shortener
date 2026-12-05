from datetime import datetime
from pydantic import BaseModel, HttpUrl, Field

class URLCreate(BaseModel):
    original_url: HttpUrl
    custom_alias: str | None = Field(default=None, min_length=3, max_length=16, pattern="^[a-zA-Z0-9_-]+$")
    ttl_seconds: int | None = Field(default=None, gt=0, description="Optional expiration in seconds")

class URLResponse(BaseModel):
    short_code: str
    short_url: str
    original_url: str
    expires_at: datetime | None

class TimeBucket(BaseModel):
    hour: datetime
    clicks: int

class AnalyticsResponse(BaseModel):
    short_code: str
    original_url: str
    total_clicks: int
    by_device: dict[str, int]
    by_referrer: dict[str, int]
    clicks_over_time: list[TimeBucket]