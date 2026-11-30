from datetime import datetime

from pydantic import BaseModel


class TrackedModel(BaseModel):
    id: str
    name: str
    provider: str
    provider_name: str
    created: datetime | None = None
    first_seen: datetime
    context_length: int | None = None
    # USD per miljon tokens
    price_in: float | None = None
    price_out: float | None = None
    modality: str | None = None
    hf_id: str | None = None
    url: str
    active: bool = True


class HFModel(BaseModel):
    id: str
    author: str
    likes: int = 0
    downloads: int = 0
    trending_score: float = 0
    created: datetime | None = None
    first_seen: datetime
    pipeline_tag: str | None = None
    url: str


class Post(BaseModel):
    id: str
    provider: str
    title: str
    url: str
    published: datetime | None = None
    first_seen: datetime
    summary: str = ""


class PricePoint(BaseModel):
    date: datetime
    price_in: float | None = None
    price_out: float | None = None


class PriceChange(BaseModel):
    model: TrackedModel
    old_in: float | None
    old_out: float | None

    @property
    def percent(self) -> float:
        """Största relativa ändringen av in- eller utpris, i procent."""
        changes = []
        for old, new in ((self.old_in, self.model.price_in), (self.old_out, self.model.price_out)):
            if old is None or new is None or old == new:
                continue
            changes.append(float("inf") if old == 0 else abs(new - old) / old * 100)
        return max(changes, default=0.0)


class Alert(BaseModel):
    id: str
    rule: str
    type: str
    title: str
    message: str
    url: str = ""
    triggered_at: datetime
    emailed: bool = False


class SourceStatus(BaseModel):
    ok: bool
    count: int = 0
    error: str | None = None
    checked_at: datetime
    last_success: datetime | None = None
