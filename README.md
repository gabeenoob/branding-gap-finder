# Branding Gap Finder

Find local businesses that customers already love — but whose digital
presence doesn't show it. No website, only an Instagram profile, a lone
Linktree, three blurry photos. Those are the best branding leads there are:
the business is proven, the brand is the gap.

Branding Gap Finder searches a segment in a neighborhood, scores every
business from 0–100 with a **transparent formula** (no AI black box), explains
*why* each lead ranked where it did, and exports a CSV you can actually work
from. Built for freelancers and small branding/design agencies prospecting
local clients.

![Demo output in the terminal](docs/assets/demo-terminal.svg)

> The screenshot above is real output from the built-in demo provider.
> Demo businesses are fictional and labeled as such.

## Quick start (30 seconds, no API key)

Requires Python 3.10+. The core has **zero dependencies** — nothing to
`pip install` just to try it:

```bash
git clone <this-repo>
cd branding-gap-finder

# 1. See it work offline with fictional demo data
python -m branding_gap search --segment barbearia --location "Moema, São Paulo"

# 2. Real businesses, free, no key (OpenStreetMap)
python -m branding_gap search --segment barbearia --location "Moema, São Paulo" \
    --provider osm --limit 20 --out leads.csv
```

Prefer an installed command? `pip install .` gives you `branding-gap`
anywhere:

```bash
branding-gap search --segment restaurante --location "Centro, Curitiba" --provider osm --out leads.csv
```

## Example output

```text
Branding Gap Finder — barbearia em Moema, São Paulo (provider: demo)
Dados FICTÍCIOS de demonstração — nenhum negócio real. Use --provider osm ou google para dados reais.

8 lead(s), do maior gap de oportunidade para o menor:

 1. [ 83/100] Barbearia Navalha de Ouro (fictício)  ·  potencial 60/60 · gap 23/40 · 4,9 (612 aval.)
     site: nenhum
     contato: +55 11 99999-1000  ·  Rua Exemplo, 100 - Moema, São Paulo (endereço fictício)
     por quê: nota excelente (4,9); muitas avaliações (612) — negócio movimentado; sem site próprio cadastrado
 2. [ 80/100] Barbearia Ponto do Corte (fictício)  ·  potencial 48/60 · gap 32/40 · 4,5 (96 aval.)
     ...
 3. [ 77/100] Barbearia Rei do Corte (fictício)  ·  potencial 53/60 · gap 24/40 · 4,7 (289 aval.)
     site: linktree (https://linktr.ee/reidocorte.demo)
     ...
```

A real OpenStreetMap run (barbershops near Moema, São Paulo, 2 km radius)
returned 9 named businesses; the top leads had a public phone number but no
website registered, and the one business with its own website ranked last —
exactly the behavior you want. Full snapshot:
[`examples/osm-moema-barbearias.csv`](examples/osm-moema-barbearias.csv)
(data © OpenStreetMap contributors, ODbL).

## Providers

| Provider | Data | Key needed | Notes |
|---|---|---|---|
| `demo` (default) | Fictional, clearly labeled | No | Offline. Try the ranking and CSV before anything else. |
| `osm` | OpenStreetMap via Nominatim + Overpass | No | Free. No ratings/review counts; coverage varies by city and segment. Results are cached locally for a day to be polite to the public APIs. |
| `google` | Google Places API (New), Text Search | **Your own** `GOOGLE_PLACES_API_KEY` | Richest data: rating, review count, photos, hours, phone, website. Up to 20 results per search. You pay Google for your usage beyond the free quota — check current pricing in Google Cloud. |

```bash
export GOOGLE_PLACES_API_KEY="your-key-here"   # PowerShell: $env:GOOGLE_PLACES_API_KEY="your-key-here"
python -m branding_gap search --segment "salão de beleza" --location "Pinheiros, São Paulo" \
    --provider google --limit 20 --out leads.csv
```

This project never scrapes Google Maps or Instagram. Google data comes only
through the official API with your key; OpenStreetMap data through its public
APIs with a descriptive User-Agent and a local cache.

Known segments are mapped from Portuguese to OpenStreetMap tags
(`barbearia`, `salão de beleza`, `restaurante`, `café`, `academia`,
`dentista`, `clínica`, `pet shop`, `loja de roupas`, `padaria`, `farmácia`,
`oficina`, `imobiliária`, `tatuagem`, and more). Unknown segments fall back
to a name search around the location.

## How the score works

**Score = Potential (0–60) + Presence gap (0–40).** Potential weighs more on
purpose: a neglected business nobody likes is not a lead, and a great
business with a small gap still is.

| Potential (60) | Points | | Presence gap (40) | Points |
|---|---|---|---|---|
| Rating 4.8+ / 4.5+ / 4.2+ / 4.0+ | 24 / 20 / 16 / 12 | | No website | 20 |
| Reviews 500+ / 200+ / 100+ / 50+ | 18 / 15 / 13 / 10 | | Instagram only | 14 |
| Public phone number | 10 | | Linktree or WhatsApp only | 12 |
| Confirmed operating | 8 | | Profile on a third-party platform | 8 |
| | | | Photos: none / 1–2 / 3–5 | 8 / 6 / 3 |
| | | | No opening hours listed | 6 |
| | | | No public phone | 6 |

Unknown data is scored **neutrally, not as zero** — OpenStreetMap has no
ratings, so an OSM lead isn't punished for that; the reasons column says
"unknown in this source" instead of pretending. Businesses whose presence is
already complete (gap < 10) sink below real opportunities, and permanently
closed businesses rank last.

Every lead carries its reasons in plain Portuguese and a suggested approach
angle you edit before sending anything, e.g. *"Vocês têm nota 4,9 com 612
avaliações, mas quem procura vocês online não encontra um site próprio…"*

## CSV export

`--out leads.csv` writes UTF-8 (with BOM, so Excel shows accents correctly):

`rank, score, potential, gap, name, segment, address, phone, website,
website_type, rating, review_count, reasons, approach_angle, source, map_url`

See [`examples/demo-leads.csv`](examples/demo-leads.csv).

## MCP server (optional)

The same core is exposed as a Model Context Protocol server over stdio,
implemented with the standard library only — still no dependencies:

```bash
python -m branding_gap mcp        # or, after pip install: branding-gap mcp
```

Tools: `search_local_businesses`, `score_business`, `export_leads`.
Generic MCP client config:

```json
{
  "mcpServers": {
    "branding-gap": {
      "command": "branding-gap",
      "args": ["mcp"]
    }
  }
}
```

(If you didn't `pip install .`, use `"command": "python"`,
`"args": ["-m", "branding_gap", "mcp"]` and run the client from this folder,
or set `PYTHONPATH` to it. For the `google` provider, the server reads
`GOOGLE_PLACES_API_KEY` from its own environment.)

## Ethics and honest limitations

- **Verify before you pitch.** Especially with OpenStreetMap, "no website
  registered" can mean "nobody mapped it yet", not "they don't have one".
  The tool says so in every affected lead's reasons. Check the business
  yourself before claiming anything in a pitch.
- **No spam.** The tool finds and organizes; it never sends messages.
  The approach angle is a starting point for a human, personalized message.
- **Public data only.** Business names, addresses, phones and websites that
  businesses publish for customers to find them. Respect the terms of the
  data sources (OpenStreetMap ODbL attribution; Google Places API terms).
- **Coverage is uneven.** OSM is strong in big-city centers and thin
  elsewhere; a segment like `barbearia` maps to `shop=hairdresser`, which
  also catches salons. Google data is richer but capped at 20 results per
  search and billed to your key beyond the free quota.
- **The score is a triage tool, not truth.** It can't see that a logo is
  ugly or an Instagram feed is inconsistent — that's your eye, applied to
  the top of the list instead of the whole neighborhood.

## Development

```bash
python -m unittest discover -s tests -v   # 26 tests, no network needed
```

Layout: `branding_gap/providers.py` (demo/OSM/Google), `scoring.py`
(classification + transparent score), `export.py` (CSV), `cli.py`,
`mcp_server.py`. Standard library only, Python 3.10+.

### Roadmap

- [ ] Website enrichment: fetch the homepage and detect Instagram/WhatsApp
      links, title/meta quality, and whether the "own site" is actually alive
- [ ] Google pagination beyond the first 20 results
- [ ] Merge/dedupe leads across providers (OSM + Google)
- [ ] One-page HTML/PDF audit report per lead to attach to a pitch
- [ ] More segment mappings and English segment names

## License

MIT — see [LICENSE](LICENSE).
