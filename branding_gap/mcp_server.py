"""Optional MCP server over stdio, implemented with the standard library only.

This is deliberately small: JSON-RPC 2.0, newline-delimited, exposing three
tools (search, score, export). It adds no dependency to the core package,
so `pip install` is still not required to run the CLI or this server:

    python -m branding_gap mcp

Point any MCP client at that command. The google provider still reads the
key from the GOOGLE_PLACES_API_KEY environment variable of this process.
"""

from __future__ import annotations

import json
import sys

from . import __version__
from .export import write_csv
from .models import Business
from .providers import ProviderError
from .scoring import score_business

TOOLS = [
    {
        "name": "search_local_businesses",
        "description": (
            "Search local businesses by segment and location and rank them by "
            "branding opportunity (potential + presence gap, 0-100). "
            "Providers: demo (fictional, offline), osm (OpenStreetMap, free), "
            "google (Places API, needs GOOGLE_PLACES_API_KEY). "
            "Verify each lead manually before outreach; never spam."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "segment": {"type": "string", "description": "e.g. barbearia, restaurante"},
                "location": {"type": "string", "description": 'e.g. "Moema, São Paulo"'},
                "provider": {"type": "string", "enum": ["demo", "osm", "google"], "default": "demo"},
                "limit": {"type": "integer", "default": 20, "minimum": 1},
                "radius_m": {"type": "integer", "default": 3000, "minimum": 100},
            },
            "required": ["segment", "location"],
        },
    },
    {
        "name": "score_business",
        "description": "Score one business (0-100) with transparent reasons in Portuguese.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "segment": {"type": "string", "default": ""},
                "website": {"type": "string", "default": ""},
                "phone": {"type": "string", "default": ""},
                "rating": {"type": ["number", "null"], "default": None},
                "review_count": {"type": ["integer", "null"], "default": None},
                "photo_count": {"type": ["integer", "null"], "default": None},
                "has_opening_hours": {"type": ["boolean", "null"], "default": None},
            },
            "required": ["name"],
        },
    },
    {
        "name": "export_leads",
        "description": "Run a search and export the ranked leads to a CSV file. Returns the path and lead count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "segment": {"type": "string"},
                "location": {"type": "string"},
                "provider": {"type": "string", "enum": ["demo", "osm", "google"], "default": "demo"},
                "limit": {"type": "integer", "default": 20, "minimum": 1},
                "radius_m": {"type": "integer", "default": 3000, "minimum": 100},
                "out": {"type": "string", "description": "CSV output path, e.g. leads.csv"},
            },
            "required": ["segment", "location", "out"],
        },
    },
]


def _tool_result(payload: object, is_error: bool = False) -> dict:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
        "isError": is_error,
    }


def call_tool(name: str, arguments: dict) -> dict:
    from .cli import search_leads  # deferred: cli imports this module for `mcp`

    try:
        if name == "search_local_businesses":
            leads = search_leads(
                segment=arguments["segment"],
                location=arguments["location"],
                provider=arguments.get("provider", "demo"),
                limit=int(arguments.get("limit", 20)),
                radius_m=int(arguments.get("radius_m", 3000)),
            )
            return _tool_result([lead.to_dict() for lead in leads])
        if name == "score_business":
            business = Business(
                name=arguments["name"],
                segment=arguments.get("segment", ""),
                source="manual",
                phone=arguments.get("phone", "") or "",
                website=arguments.get("website", "") or "",
                rating=arguments.get("rating"),
                review_count=arguments.get("review_count"),
                has_opening_hours=arguments.get("has_opening_hours"),
                photo_count=arguments.get("photo_count"),
            )
            return _tool_result(score_business(business).to_dict())
        if name == "export_leads":
            leads = search_leads(
                segment=arguments["segment"],
                location=arguments["location"],
                provider=arguments.get("provider", "demo"),
                limit=int(arguments.get("limit", 20)),
                radius_m=int(arguments.get("radius_m", 3000)),
            )
            path = write_csv(leads, arguments["out"])
            return _tool_result({"path": str(path), "leads": len(leads)})
        return _tool_result({"error": f"Unknown tool: {name}"}, is_error=True)
    except ProviderError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        return _tool_result({"error": f"Invalid arguments: {exc}"}, is_error=True)


def handle_request(request: dict) -> dict | None:
    """Handle one JSON-RPC message. Returns None for notifications."""
    method = request.get("method", "")
    request_id = request.get("id")
    params = request.get("params") or {}

    if request_id is None:  # notification, e.g. notifications/initialized
        return None

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "branding-gap-finder", "version": __version__},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = call_tool(params.get("name", ""), params.get("arguments") or {})
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        response = handle_request(request)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
