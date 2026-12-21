from datetime import datetime

from pydantic import BaseModel


class TrackedModel(BaseModel):
    id: str
    name: str
    provider: str
    provider_name: str
    created: datetime | None = None
    context_length: int | None = None
    # USD per miljon tokens
    price_in: float | None = None
    price_out: float | None = None
    # Elo-betyg från LMArena (text, overall)
    rating: float | None = None
    url: str


class SourceStatus(BaseModel):
    ok: bool
    count: int = 0
    error: str | None = None
    checked_at: datetime
    last_success: datetime | None = None
