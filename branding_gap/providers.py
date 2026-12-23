"""Data providers: demo (fictional), OpenStreetMap, Google Places.

Rules this project follows:
- No scraping of Google Maps or Instagram, ever.
- Google data only through the official Places API, with the user's own key.
- OpenStreetMap through the public Nominatim/Overpass APIs, politely:
  descriptive User-Agent, small queries, local cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__
from .models import Business

USER_AGENT = (
    f"branding-gap-finder/{__version__} "
    "(open-source local-business lead research tool)"
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
GOOGLE_SEARCH_TEXT_URL = "https://places.googleapis.com/v1/places:searchText"
GOOGLE_FIELD_MASK = ",".join(
    "places." + field
    for field in (
        "id",
        "displayName",
        "formattedAddress",
        "nationalPhoneNumber",
        "websiteUri",
        "rating",
        "userRatingCount",
        "businessStatus",
        "regularOpeningHours",
        "photos",
        "googleMapsUri",
        "location",
    )
)


class ProviderError(RuntimeError):
    """A provider failed in a way the user can understand and act on."""


# --------------------------------------------------------------------------
# Demo provider: clearly fictional data, runs with no key and no network.
# --------------------------------------------------------------------------

_DEMO_TEMPLATES = [
    # name suffix, rating, reviews, website kind, phone?, hours?, photos
    ("Navalha de Ouro", 4.9, 612, "", True, True, 3),
    ("Studio Corte Fino", 4.8, 431, "instagram", True, True, 8),
    ("Rei do Corte", 4.7, 289, "linktree", True, False, 2),
    ("Barba & Estilo", 4.6, 198, "own", True, True, 14),
    ("Ponto do Corte", 4.5, 96, "", True, False, 1),
    ("Corte Certo", 4.3, 57, "whatsapp", False, True, 0),
    ("Espaço do Homem", 4.9, 823, "own", True, True, 22),
    ("Tesoura Mágica", 3.9, 34, "", False, False, 0),
]


_DEMO_GENERIC_SUFFIXES = [
    "Prime", "Central", "do Bairro", "Vitória", "Popular", "Express", "Imperial", "Boa Praça",
]


def demo_businesses(segment: str, location: str, limit: int) -> list[Business]:
    """Fictional leads so anyone can try the tool with zero setup."""
    label = segment.strip().capitalize() or "Negócio"
    barber_like = normalize_segment(segment) in ("barbearia", "salao de beleza", "salao", "cabeleireiro")
    businesses = []
    for i, (suffix, rating, reviews, site_kind, has_phone, has_hours, photos) in enumerate(
        _DEMO_TEMPLATES
    ):
        if not barber_like:
            suffix = _DEMO_GENERIC_SUFFIXES[i]
        slug = normalize_segment(suffix).replace(" ", "").replace("&", "e")
        website = {
            "": "",
            "instagram": f"https://instagram.com/{slug}.demo",
            "linktree": f"https://linktr.ee/{slug}.demo",
            "whatsapp": "https://wa.me/5511999990000",
            "own": f"https://www.{slug}-demo.example.com.br",
        }[site_kind]
        businesses.append(
            Business(
                name=f"{label} {suffix} (fictício)",
                segment=segment,
                source="demo",
                address=f"Rua Exemplo, {100 + i * 37} - {location} (endereço fictício)",
                phone=f"+55 11 99999-{1000 + i}" if has_phone else "",
                website=website,
                rating=rating,
                review_count=reviews,
                business_status="OPERATIONAL",
                has_opening_hours=has_hours,
                photo_count=photos,
                external_id=f"demo-{i + 1}",
            )
        )
    return businesses[: max(limit, 0)] if limit else businesses


# --------------------------------------------------------------------------
# Shared HTTP + cache helpers
# --------------------------------------------------------------------------


def _cache_dir() -> Path:
    override = os.environ.get("BRANDING_GAP_CACHE_DIR")
    base = Path(override) if override else Path.home() / ".cache" / "branding-gap-finder"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _cached_json(key: str, ttl_seconds: int, fetch) -> object:
    """Tiny file cache so repeated runs don't hammer public APIs."""
    path = _cache_dir() / (hashlib.sha256(key.encode()).hexdigest() + ".json")
    if path.exists() and time.time() - path.stat().st_mtime < ttl_seconds:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass  # corrupt cache: refetch below
    data = fetch()
    try:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # cache is best-effort, never a reason to fail
    return data


def _http_json(request: urllib.request.Request, provider_label: str) -> object:
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", "replace"))
            detail = (
                payload.get("error", {}).get("message")
                or payload.get("message")
                or ""
            )
        except Exception:
            pass
        suffix = f": {detail}" if detail else ""
        raise ProviderError(f"{provider_label} respondeu HTTP {exc.code}{suffix}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(
            f"Não consegui falar com {provider_label} ({exc.reason}). "
            "Verifique sua conexão e tente de novo; o provider demo funciona offline."
        ) from exc
    except (ValueError, TimeoutError) as exc:
        raise ProviderError(f"Resposta inesperada de {provider_label}: {exc}") from exc


# --------------------------------------------------------------------------
# OpenStreetMap provider (Nominatim + Overpass)
# --------------------------------------------------------------------------

# Portuguese segment -> OSM tags. A segment may map to several tags.
SEGMENT_TAGS: dict[str, list[tuple[str, str]]] = {
    "barbearia": [("shop", "hairdresser")],
    "salao de beleza": [("shop", "beauty"), ("shop", "hairdresser")],
    "salao": [("shop", "beauty"), ("shop", "hairdresser")],
    "cabeleireiro": [("shop", "hairdresser")],
    "estetica": [("shop", "beauty")],
    "restaurante": [("amenity", "restaurant")],
    "cafe": [("amenity", "cafe")],
    "cafeteria": [("amenity", "cafe")],
    "padaria": [("shop", "bakery")],
    "pizzaria": [("amenity", "restaurant"), ("amenity", "fast_food")],
    "hamburgueria": [("amenity", "fast_food"), ("amenity", "restaurant")],
    "bar": [("amenity", "bar"), ("amenity", "pub")],
    "academia": [("leisure", "fitness_centre")],
    "dentista": [("amenity", "dentist"), ("healthcare", "dentist")],
    "clinica": [("amenity", "clinic"), ("healthcare", "clinic")],
    "fisioterapia": [("healthcare", "physiotherapist")],
    "veterinario": [("amenity", "veterinary")],
    "pet shop": [("shop", "pet")],
    "petshop": [("shop", "pet")],
    "loja de roupas": [("shop", "clothes")],
    "roupas": [("shop", "clothes")],
    "farmacia": [("amenity", "pharmacy")],
    "otica": [("shop", "optician")],
    "floricultura": [("shop", "florist")],
    "papelaria": [("shop", "stationery")],
    "oficina": [("shop", "car_repair")],
    "imobiliaria": [("office", "estate_agent")],
    "advocacia": [("office", "lawyer")],
    "contabilidade": [("office", "accountant")],
    "escola": [("amenity", "school")],
    "hotel": [("tourism", "hotel")],
    "tatuagem": [("shop", "tattoo")],
    "mercado": [("shop", "supermarket"), ("shop", "convenience")],
    "supermercado": [("shop", "supermarket")],
}


def normalize_segment(segment: str) -> str:
    decomposed = unicodedata.normalize("NFKD", segment.strip().lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def parse_nominatim(data: object, location: str) -> tuple[float, float]:
    if not isinstance(data, list) or not data:
        raise ProviderError(
            f"Não encontrei o local '{location}' no OpenStreetMap. "
            "Tente algo como 'Moema, São Paulo' ou 'Centro, Curitiba'."
        )
    first = data[0]
    try:
        return float(first["lat"]), float(first["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError(f"Resposta de geocodificação inesperada para '{location}'.") from exc


def _osm_address(tags: dict) -> str:
    street = tags.get("addr:street", "")
    number = tags.get("addr:housenumber", "")
    suburb = tags.get("addr:suburb") or tags.get("addr:neighbourhood", "")
    city = tags.get("addr:city", "")
    postcode = tags.get("addr:postcode", "")
    parts = []
    if street:
        parts.append(f"{street}, {number}" if number else street)
    elif number:
        parts.append(number)
    for part in (suburb, city, postcode):
        if part:
            parts.append(part)
    return " - ".join(parts)


def _osm_website(tags: dict) -> str:
    website = tags.get("website") or tags.get("contact:website") or ""
    if website:
        return website
    instagram = tags.get("contact:instagram") or tags.get("instagram") or ""
    if instagram:
        instagram = instagram.strip()
        if instagram.startswith("http"):
            return instagram
        return "https://instagram.com/" + instagram.lstrip("@")
    facebook = tags.get("contact:facebook") or ""
    if facebook:
        return facebook if facebook.startswith("http") else "https://facebook.com/" + facebook
    return ""


def parse_osm_elements(data: object, segment: str) -> list[Business]:
    """Parse an Overpass JSON response. Pure function, unit-tested offline."""
    if not isinstance(data, dict):
        raise ProviderError("Resposta inesperada do Overpass (OpenStreetMap).")
    businesses: list[Business] = []
    seen: set[tuple[str, str]] = set()
    for element in data.get("elements", []):
        tags = element.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name:
            continue  # unnamed POI is not a lead anyone can approach
        address = _osm_address(tags)
        dedupe_key = (name.lower(), address.lower())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        center = element.get("center") or {}
        lat = element.get("lat", center.get("lat"))
        lon = element.get("lon", center.get("lon"))
        osm_type = element.get("type", "node")
        osm_id = element.get("id", "")
        businesses.append(
            Business(
                name=name,
                segment=segment,
                source="osm",
                address=address,
                phone=tags.get("phone") or tags.get("contact:phone") or "",
                website=_osm_website(tags),
                rating=None,  # OSM has no ratings; unknown != bad
                review_count=None,
                business_status="",
                has_opening_hours=True if tags.get("opening_hours") else None,
                photo_count=None,
                map_url=f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_id else "",
                latitude=float(lat) if lat is not None else None,
                longitude=float(lon) if lon is not None else None,
                external_id=f"{osm_type}/{osm_id}",
            )
        )
    return businesses


def build_overpass_query(segment: str, lat: float, lon: float, radius_m: int, fetch_limit: int) -> str:
    tags = SEGMENT_TAGS.get(normalize_segment(segment))
    if tags:
        clauses = "".join(
            f'nwr["{key}"="{value}"](around:{radius_m},{lat},{lon});' for key, value in tags
        )
    else:
        # Unknown segment: fall back to a case-insensitive name search.
        escaped = segment.replace('"', "").replace("\\", "")
        clauses = f'nwr["name"~"{escaped}",i](around:{radius_m},{lat},{lon});'
    return f"[out:json][timeout:25];({clauses});out center tags {fetch_limit};"


def osm_businesses(segment: str, location: str, limit: int, radius_m: int = 3000) -> list[Business]:
    def geocode():
        params = urllib.parse.urlencode(
            {"q": location, "format": "jsonv2", "limit": 1, "accept-language": "pt-BR"}
        )
        request = urllib.request.Request(
            f"{NOMINATIM_URL}?{params}", headers={"User-Agent": USER_AGENT}
        )
        return _http_json(request, "o Nominatim (OpenStreetMap)")

    lat, lon = parse_nominatim(
        _cached_json(f"nominatim:{location.lower()}", 7 * 24 * 3600, geocode), location
    )

    fetch_limit = min(max(limit * 3, limit), 100)  # fetch extra, rank, then trim
    query = build_overpass_query(segment, lat, lon, radius_m, fetch_limit)

    def fetch():
        request = urllib.request.Request(
            OVERPASS_URL,
            data=urllib.parse.urlencode({"data": query}).encode(),
            headers={"User-Agent": USER_AGENT},
        )
        return _http_json(request, "o Overpass (OpenStreetMap)")

    data = _cached_json(f"overpass:{query}", 24 * 3600, fetch)
    return parse_osm_elements(data, segment)


# --------------------------------------------------------------------------
# Google Places provider (official API, user's own key)
# --------------------------------------------------------------------------


def parse_google_places(data: object, segment: str) -> list[Business]:
    """Parse a Places API (New) Text Search response. Pure, unit-tested."""
    if not isinstance(data, dict):
        raise ProviderError("Resposta inesperada da Google Places API.")
    businesses = []
    for place in data.get("places", []):
        name = ((place.get("displayName") or {}).get("text") or "").strip()
        if not name:
            continue
        location = place.get("location") or {}
        businesses.append(
            Business(
                name=name,
                segment=segment,
                source="google",
                address=place.get("formattedAddress", ""),
                phone=place.get("nationalPhoneNumber", ""),
                website=place.get("websiteUri", ""),
                rating=float(place["rating"]) if place.get("rating") is not None else None,
                review_count=(
                    int(place["userRatingCount"])
                    if place.get("userRatingCount") is not None
                    else None
                ),
                business_status=place.get("businessStatus", ""),
                has_opening_hours=bool(place.get("regularOpeningHours")),
                photo_count=len(place.get("photos") or []),
                map_url=place.get("googleMapsUri", ""),
                latitude=location.get("latitude"),
                longitude=location.get("longitude"),
                external_id=place.get("id", ""),
            )
        )
    return businesses


def google_businesses(segment: str, location: str, limit: int) -> list[Business]:
    api_key = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
    if not api_key:
        raise ProviderError(
            "O provider google precisa da sua própria chave da Google Places API.\n"
            "  1. Crie uma chave no Google Cloud e ative a Places API (New).\n"
            "  2. Rode:  export GOOGLE_PLACES_API_KEY='sua-chave'   (Linux/macOS)\n"
            "            $env:GOOGLE_PLACES_API_KEY='sua-chave'   (PowerShell)\n"
            "Sem chave, use --provider demo (offline) ou --provider osm (grátis)."
        )
    body = json.dumps(
        {
            "textQuery": f"{segment} em {location}",
            "languageCode": "pt-BR",
            "regionCode": "BR",
            # One page of up to 20, ranked locally, then trimmed to --limit.
            "maxResultCount": 20,
        }
    ).encode()
    request = urllib.request.Request(
        GOOGLE_SEARCH_TEXT_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": GOOGLE_FIELD_MASK,
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    data = _http_json(request, "a Google Places API")
    return parse_google_places(data, segment)


def fetch_businesses(
    provider: str, segment: str, location: str, limit: int, radius_m: int = 3000
) -> list[Business]:
    if provider == "demo":
        return demo_businesses(segment, location, max(limit, len(_DEMO_TEMPLATES)))
    if provider == "osm":
        return osm_businesses(segment, location, limit, radius_m=radius_m)
    if provider == "google":
        return google_businesses(segment, location, limit)
    raise ProviderError(f"Provider desconhecido: {provider!r}. Use demo, osm ou google.")
