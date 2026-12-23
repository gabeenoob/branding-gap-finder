"""Command-line interface.

Examples:
    python -m branding_gap search --segment barbearia --location "Moema, São Paulo"
    python -m branding_gap search --segment restaurante --location "Centro, Curitiba" \\
        --provider osm --limit 20 --out leads.csv
    python -m branding_gap mcp   # optional MCP server over stdio
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .export import write_csv
from .models import ScoredLead
from .providers import ProviderError, fetch_businesses
from .scoring import rank_businesses

PROVIDER_NOTES = {
    "demo": "Dados FICTÍCIOS de demonstração — nenhum negócio real. Use --provider osm ou google para dados reais.",
    "osm": "Fonte: OpenStreetMap (grátis, sem chave). Sem notas/avaliações e cadastro pode estar incompleto: verifique cada lead antes de abordar.",
    "google": "Fonte: Google Places API com a sua chave (até 20 resultados por busca). Confira cota/custos no Google Cloud.",
}


def search_leads(
    segment: str,
    location: str,
    provider: str = "demo",
    limit: int = 20,
    radius_m: int = 3000,
    min_score: int = 0,
) -> list[ScoredLead]:
    """Shared core used by the CLI and the MCP server."""
    businesses = fetch_businesses(provider, segment, location, limit, radius_m=radius_m)
    leads = [lead for lead in rank_businesses(businesses) if lead.score >= min_score]
    return leads[:limit]


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def print_leads(leads: list[ScoredLead], segment: str, location: str, provider: str) -> None:
    print(f"\nBranding Gap Finder — {segment} em {location} (provider: {provider})")
    print(PROVIDER_NOTES[provider])
    if not leads:
        print(
            "\nNenhum negócio encontrado. Tente outro segmento/local, "
            "aumente --radius-m (OSM) ou reduza --min-score."
        )
        return
    print(f"\n{len(leads)} lead(s), do maior gap de oportunidade para o menor:\n")
    for rank, lead in enumerate(leads, start=1):
        b = lead.business
        rating = (
            f"{b.rating:.1f}".replace(".", ",") + f" ({b.review_count} aval.)"
            if b.rating is not None
            else "nota n/d"
        )
        print(
            f"{rank:>2}. [{lead.score:>3}/100] {_truncate(b.name, 44)}"
            f"  ·  potencial {lead.potential}/60 · gap {lead.gap}/40 · {rating}"
        )
        contact = b.phone or "sem telefone público"
        print(f"     site: {lead.website_type}" + (f" ({_truncate(b.website, 52)})" if b.website else ""))
        print(f"     contato: {contact}" + (f"  ·  {_truncate(b.address, 60)}" if b.address else ""))
        # Show both sides: two potential reasons + the main gap reason.
        shown = lead.reasons[:2] + lead.reasons[4:5]
        print(f"     por quê: {_truncate('; '.join(shown), 118)}")
    print("\nScore = potencial (nota, avaliações, contato) + gap de presença (site, fotos, horário).")
    print("Verifique cada lead manualmente antes de abordar. Sem spam: a ferramenta não envia mensagens.")


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("precisa ser pelo menos 1")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="branding-gap",
        description=(
            "Encontra negócios locais bem avaliados, mas com presença digital fraca "
            "(sem site, só Instagram/Linktree, poucas fotos) — leads para branding."
        ),
    )
    parser.add_argument("--version", action="version", version=f"branding-gap-finder {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search = subparsers.add_parser("search", help="buscar e ranquear leads")
    search.add_argument("--segment", required=True, help='segmento, ex.: barbearia, "salão de beleza", restaurante')
    search.add_argument("--location", required=True, help='local, ex.: "Moema, São Paulo"')
    search.add_argument(
        "--provider",
        choices=["demo", "osm", "google"],
        default="demo",
        help="demo = dados fictícios offline (padrão); osm = OpenStreetMap grátis; google = Places API com sua chave",
    )
    search.add_argument("--limit", type=_positive_int, default=20, help="máximo de leads (padrão: 20)")
    search.add_argument("--radius-m", type=_positive_int, default=3000, help="raio de busca do OSM em metros (padrão: 3000)")
    search.add_argument("--min-score", type=int, default=0, help="descartar leads abaixo deste score 0-100")
    search.add_argument("--out", help="salvar CSV neste caminho, ex.: leads.csv")
    search.add_argument("--json", action="store_true", help="imprimir JSON em vez da tabela")

    subparsers.add_parser("mcp", help="rodar o servidor MCP opcional (stdio, sem dependências)")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles may default to cp1252; our output has accents and "·".
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        parser.print_help()
        print(
            "\nExemplo rápido (sem chave, dados fictícios):\n"
            '  branding-gap search --segment barbearia --location "Moema, São Paulo"\n'
            "Dados reais grátis: adicione --provider osm"
        )
        return 0
    args = parser.parse_args(argv)

    if args.command == "mcp":
        from .mcp_server import serve

        return serve()

    if not 0 <= args.min_score <= 100:
        parser.error("--min-score precisa estar entre 0 e 100")

    try:
        leads = search_leads(
            segment=args.segment,
            location=args.location,
            provider=args.provider,
            limit=args.limit,
            radius_m=args.radius_m,
            min_score=args.min_score,
        )
    except ProviderError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([lead.to_dict() for lead in leads], ensure_ascii=False, indent=2))
    else:
        print_leads(leads, args.segment, args.location, args.provider)

    if args.out:
        try:
            path = write_csv(leads, args.out)
        except OSError as exc:
            print(f"Erro ao salvar CSV em {args.out}: {exc}", file=sys.stderr)
            return 2
        print(f"\nCSV salvo em {path} ({len(leads)} lead(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
