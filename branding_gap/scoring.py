"""Transparent 0-100 scoring: potential (0-60) + presence gap (0-40).

Potential weighs more than gap on purpose: a neglected business nobody
likes is not a lead, and a great business with a small gap still is.

No AI, no black box. Every point comes with a human-readable reason in
Portuguese, because the person using the list needs to be able to
explain *why* a lead ranked where it did before approaching anyone.
"""

from __future__ import annotations

from urllib.parse import urlparse

from .models import Business, ScoredLead

WEBSITE_TYPES = ("nenhum", "instagram", "linktree", "whatsapp", "site próprio", "outro")

_SOCIAL_HOSTS = {
    "instagram.com": "instagram",
    "www.instagram.com": "instagram",
    "linktr.ee": "linktree",
    "www.linktr.ee": "linktree",
    "wa.me": "whatsapp",
    "api.whatsapp.com": "whatsapp",
    "chat.whatsapp.com": "whatsapp",
    "whatsapp.com": "whatsapp",
    "www.whatsapp.com": "whatsapp",
}

# Hosts that are a profile/page on someone else's platform, not an owned site.
_OTHER_HOSTS = (
    "facebook.com",
    "m.facebook.com",
    "tiktok.com",
    "youtube.com",
    "x.com",
    "twitter.com",
    "linkedin.com",
    "google.com",
    "goo.gl",
    "maps.app.goo.gl",
    "linkin.bio",
    "beacons.ai",
    "bio.site",
    "campsite.bio",
)


def classify_website(website: str) -> str:
    """Classify a business website into one of WEBSITE_TYPES."""
    if not website or not website.strip():
        return "nenhum"
    raw = website.strip()
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").lower()
    if not host or "." not in host:
        return "outro"
    if host in _SOCIAL_HOSTS:
        return _SOCIAL_HOSTS[host]
    if host in _OTHER_HOSTS or host.endswith(".facebook.com"):
        return "outro"
    return "site próprio"


def _fmt_rating(rating: float) -> str:
    return f"{rating:.1f}".replace(".", ",")


def _potential(b: Business, reasons: list[str]) -> int:
    points = 0

    # Rating: up to 24 points. Unknown (e.g. OSM) is neutral, not zero.
    if b.rating is None:
        points += 10
        reasons.append("nota desconhecida nesta fonte (pontuação neutra)")
    elif b.rating >= 4.8:
        points += 24
        reasons.append(f"nota excelente ({_fmt_rating(b.rating)})")
    elif b.rating >= 4.5:
        points += 20
        reasons.append(f"nota alta ({_fmt_rating(b.rating)})")
    elif b.rating >= 4.2:
        points += 16
        reasons.append(f"nota boa ({_fmt_rating(b.rating)})")
    elif b.rating >= 4.0:
        points += 12
        reasons.append(f"nota razoável ({_fmt_rating(b.rating)})")
    elif b.rating >= 3.5:
        points += 7
        reasons.append(f"nota mediana ({_fmt_rating(b.rating)})")
    else:
        points += 2
        reasons.append(f"nota baixa ({_fmt_rating(b.rating)}) — cliente pode estar insatisfeito")

    # Review volume: up to 18 points. Unknown is neutral.
    if b.review_count is None:
        points += 6
        reasons.append("volume de avaliações desconhecido nesta fonte")
    elif b.review_count >= 500:
        points += 18
        reasons.append(f"muitas avaliações ({b.review_count}) — negócio movimentado")
    elif b.review_count >= 200:
        points += 15
        reasons.append(f"volume alto de avaliações ({b.review_count})")
    elif b.review_count >= 100:
        points += 13
        reasons.append(f"volume consistente de avaliações ({b.review_count})")
    elif b.review_count >= 50:
        points += 10
        reasons.append(f"{b.review_count} avaliações")
    elif b.review_count >= 20:
        points += 6
        reasons.append(f"{b.review_count} avaliações")
    elif b.review_count >= 5:
        points += 4
        reasons.append(f"poucas avaliações ({b.review_count})")
    elif b.review_count > 0:
        points += 1
        reasons.append(f"quase sem avaliações ({b.review_count})")
    else:
        reasons.append("nenhuma avaliação registrada")

    # Reachable by phone: 10 points.
    if b.phone.strip():
        points += 10
        reasons.append("telefone público disponível para contato")
    else:
        reasons.append("sem telefone público — contato mais difícil")

    # Operating status: up to 8 points.
    status = (b.business_status or "").upper()
    if status == "OPERATIONAL":
        points += 8
        reasons.append("negócio em funcionamento")
    elif status == "CLOSED_TEMPORARILY":
        points += 2
        reasons.append("temporariamente fechado — verificar antes de abordar")
    elif status == "CLOSED_PERMANENTLY":
        reasons.append("fechado permanentemente — não abordar")
    else:
        points += 6
        reasons.append("status de funcionamento não confirmado nesta fonte")

    return points


def _gap(b: Business, website_type: str, reasons: list[str]) -> int:
    points = 0

    # Website presence: up to 20 points of gap.
    if website_type == "nenhum":
        points += 20
        if b.source == "osm":
            reasons.append("sem site cadastrado no OpenStreetMap — verificar, pode ser dado faltando")
        else:
            reasons.append("sem site próprio cadastrado")
    elif website_type == "instagram":
        points += 14
        reasons.append("presença digital só no Instagram, sem site próprio")
    elif website_type == "linktree":
        points += 12
        reasons.append("só Linktree no lugar de um site — presença frágil e genérica")
    elif website_type == "whatsapp":
        points += 12
        reasons.append("só link de WhatsApp, sem página que apresente a marca")
    elif website_type == "outro":
        points += 8
        reasons.append("presença apenas em perfil de terceiros, sem site próprio")
    else:
        reasons.append("já tem site próprio — gap menor, foco em qualidade/identidade")

    # Photos: up to 8 points. Unknown is a small neutral gap.
    if b.photo_count is None:
        points += 4
        reasons.append("quantidade de fotos desconhecida nesta fonte")
    elif b.photo_count == 0:
        points += 8
        reasons.append("nenhuma foto cadastrada")
    elif b.photo_count <= 2:
        points += 6
        reasons.append(f"pouquíssimas fotos ({b.photo_count})")
    elif b.photo_count <= 5:
        points += 3
        reasons.append(f"poucas fotos ({b.photo_count})")
    elif b.photo_count <= 9:
        points += 1
        reasons.append(f"fotos ok ({b.photo_count}), dá para melhorar")
    else:
        reasons.append(f"boa quantidade de fotos ({b.photo_count})")

    # Opening hours: 6 points when missing, 3 when unknown.
    if b.has_opening_hours:
        reasons.append("horário de funcionamento cadastrado")
    elif b.has_opening_hours is False:
        points += 6
        reasons.append("sem horário de funcionamento cadastrado")
    else:
        points += 3
        reasons.append("horário de funcionamento desconhecido nesta fonte")

    # No phone also widens the presence gap (hard to reach = hard to sell to,
    # but it signals a generally neglected digital presence): 6 points.
    if not b.phone.strip():
        points += 6

    return points


def _approach_angle(b: Business, website_type: str) -> str:
    """An editable suggestion, never an auto-sent message."""
    proof = ""
    if b.rating is not None and b.rating >= 4.5:
        proof = f"Vocês têm nota {_fmt_rating(b.rating)}"
        if b.review_count:
            proof += f" com {b.review_count} avaliações"
        proof += ", mas "
    if website_type == "nenhum":
        return (
            f"{proof}quem procura vocês online não encontra um site próprio. "
            "Ângulo: presença digital mínima e identidade visual que passe a mesma "
            "qualidade do atendimento. (Edite antes de enviar; verifique se realmente não há site.)"
        )
    if website_type == "instagram":
        return (
            f"{proof}a marca vive só no Instagram. "
            "Ângulo: transformar o perfil em marca reconhecível (identidade, destaques, "
            "página própria) para não depender só do algoritmo. (Edite antes de enviar.)"
        )
    if website_type in ("linktree", "whatsapp"):
        return (
            f"{proof}o link principal é só um atalho de contato, sem apresentar a marca. "
            "Ângulo: página própria simples com serviços, prova social e identidade consistente. "
            "(Edite antes de enviar.)"
        )
    if website_type == "outro":
        return (
            f"{proof}a presença online está espalhada em perfis de terceiros. "
            "Ângulo: centralizar a marca num site próprio com identidade visual consistente. "
            "(Edite antes de enviar.)"
        )
    return (
        "Já tem site próprio. Ângulo: auditoria de identidade visual e consistência "
        "entre site, redes sociais e material físico — só abordar se houver gap visível "
        "ao conferir manualmente. (Edite antes de enviar.)"
    )


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def score_business(business: Business) -> ScoredLead:
    website_type = classify_website(business.website)
    reasons: list[str] = []
    potential = _potential(business, reasons)
    gap = _gap(business, website_type, reasons)
    return ScoredLead(
        business=business,
        score=potential + gap,
        potential=potential,
        gap=gap,
        website_type=website_type,
        reasons=reasons,
        approach_angle=_capitalized(_approach_angle(business, website_type)),
    )


def rank_businesses(businesses: list[Business]) -> list[ScoredLead]:
    """Score and sort, best opportunity first. Permanently closed sinks last."""
    leads = [score_business(b) for b in businesses]
    leads.sort(
        key=lambda lead: (
            (lead.business.business_status or "").upper() == "CLOSED_PERMANENTLY",
            lead.gap < 10,  # presence already complete: not a branding lead
            -lead.score,
            -(lead.business.review_count or 0),
            lead.business.name.lower(),
        )
    )
    return leads
