"""Core data model for Branding Gap Finder (standard library only)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Business:
    """A local business as returned by any provider.

    Unknown values are ``None`` (not zero) so the scoring can treat
    "we don't know" differently from "we know it's bad". This matters
    for OpenStreetMap, which has no ratings or review counts.
    """

    name: str
    segment: str
    source: str  # "demo" | "osm" | "google"
    address: str = ""
    phone: str = ""
    website: str = ""
    rating: float | None = None
    review_count: int | None = None
    business_status: str = ""  # e.g. OPERATIONAL / CLOSED_TEMPORARILY / ""
    has_opening_hours: bool | None = None
    photo_count: int | None = None
    map_url: str = ""
    latitude: float | None = None
    longitude: float | None = None
    external_id: str = ""


@dataclass
class ScoredLead:
    business: Business
    score: int  # 0-100
    potential: int  # 0-60
    gap: int  # 0-40
    website_type: str  # nenhum | instagram | linktree | whatsapp | site próprio | outro
    reasons: list[str] = field(default_factory=list)
    approach_angle: str = ""

    def to_dict(self) -> dict:
        b = self.business
        return {
            "score": self.score,
            "potential": self.potential,
            "gap": self.gap,
            "name": b.name,
            "segment": b.segment,
            "address": b.address,
            "phone": b.phone,
            "website": b.website,
            "website_type": self.website_type,
            "rating": b.rating,
            "review_count": b.review_count,
            "reasons": self.reasons,
            "approach_angle": self.approach_angle,
            "source": b.source,
            "map_url": b.map_url,
        }
