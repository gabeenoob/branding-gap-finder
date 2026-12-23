"""CSV export. UTF-8 with BOM so Excel on Windows shows accents correctly."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .models import ScoredLead

CSV_COLUMNS = [
    "rank",
    "score",
    "potential",
    "gap",
    "name",
    "segment",
    "address",
    "phone",
    "website",
    "website_type",
    "rating",
    "review_count",
    "reasons",
    "approach_angle",
    "source",
    "map_url",
]


def leads_to_csv(leads: list[ScoredLead]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for rank, lead in enumerate(leads, start=1):
        row = lead.to_dict()
        row["rank"] = rank
        row["reasons"] = "; ".join(lead.reasons)
        row["rating"] = "" if row["rating"] is None else f"{row['rating']:.1f}"
        row["review_count"] = "" if row["review_count"] is None else row["review_count"]
        writer.writerow({column: row[column] for column in CSV_COLUMNS})
    return buffer.getvalue()


def write_csv(leads: list[ScoredLead], out_path: str | Path) -> Path:
    path = Path(out_path)
    if path.parent and str(path.parent) not in ("", "."):
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(leads_to_csv(leads), encoding="utf-8-sig", newline="")
    return path
