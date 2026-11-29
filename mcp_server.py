#!/usr/bin/env python3
"""
New Business Leads — MCP server (Model Context Protocol).

A sales-leads doorway over the Second Desk New Business Filings
API: every business newly filed with a Secretary of State in nine
states (AK, CO, CT, FL, IA, LA, NY, OR, PA — 5,827,957 records,
data generated 2026-11-26), searchable by how a salesperson
actually slices a lead list:

    newest_businesses    — the newest filings in a state (or all
                           nine), from the last N days of filings
    businesses_by_industry — newest filings in one industry
                           category (a slug from the API's
                           /v1/categories taxonomy)
    businesses_by_need   — newest filings in one likely-need
                           segment (the things a new business is
                           likely to buy next)
    new_business_count   — how many new filings match, before
                           spending quota on the full list

This server is a thin, honest wrapper: it holds no data and no
keys of its own. Every tool call is one call to the live filings
API (GET /v1/businesses) with the caller's own API key, and the
API's scope and daily-quota rules apply exactly as they do to a
direct REST call. Industry category is inferred from the business
name by the API's classifier, and need segments are likely-need
inferences — both are labeled as such in the API's responses and
neither is a verified fact about a business.

API key — supply your own filings API key:
    * stdio transport: set the FILINGS_API_KEY environment variable.
    * streamable-http transport: send the key in the X-API-Key
      header of the MCP HTTP requests (read per-request);
      FILINGS_API_KEY is the fallback when no header is present.
The API base URL defaults to the hosted service and can be
overridden with FILINGS_API_BASE.

age_days semantics are the API's: filed within the last N days of
the dataset's newest filing (per-state anchor when one state is in
play) — the dataset is refreshed from the state sources, it is
not a real-time feed.

Requirements: the official Python MCP SDK:

    pip install -r requirements.txt        # pins mcp>=1.2,<2

Run:
    python3 mcp_server.py                          # stdio (default)
    python3 mcp_server.py --transport streamable-http --port 8795
The streamable-http transport also serves a plain GET /health for
host health checks alongside the MCP endpoint at /mcp.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import Context, FastMCP

API_BASE = os.environ.get(
    "FILINGS_API_BASE",
    "https://la-new-business-filings-api.onrender.com").rstrip("/")
STATES = ["AK", "CO", "CT", "FL", "IA", "LA", "NY", "OR", "PA"]
DATASET_RECORDS = 5827957
DATASET_GENERATED_AT = "2026-11-26"

mcp = FastMCP(
    "New Business Leads",
    instructions=(
        "New-business sales leads from state Secretary of State "
        "filings in nine states (AK, CO, CT, FL, IA, LA, NY, OR, "
        "PA; 5,827,957 records). Slice the newest filings by state, "
        "industry category, or likely-need segment. Every call uses "
        "the caller's own filings API key and counts against its "
        "daily quota, exactly like the REST API. Industry is "
        "inferred from the business name and need segments are "
        "likely-need inferences, never verified facts."),
)


# ---------------------------------------------------------------------------
# Auth: the caller's own key, same rule as the filings MCP server
# ---------------------------------------------------------------------------


def _caller_key(ctx):
    """X-API-Key header (HTTP transport) or FILINGS_API_KEY env (stdio)."""
    if ctx is not None:
        try:
            request = ctx.request_context.request
            if request is not None:
                key = request.headers.get("X-API-Key")
                if key:
                    return key
        except Exception:
            pass  # stdio transport has no HTTP request — env fallback
    return os.environ.get("FILINGS_API_KEY")


def _require_key(ctx):
    key = _caller_key(ctx)
    if not key:
        return None, {
            "error": "missing_api_key",
            "detail": "Supply your own filings API key: the "
                      "FILINGS_API_KEY environment variable (stdio) "
                      "or the X-API-Key header (streamable-http).",
        }
    return key, None


# ---------------------------------------------------------------------------
# API client (stdlib only). One seam: tests stub _api_get.
# ---------------------------------------------------------------------------


def _api_get(path, params, key):
    qs = urllib.parse.urlencode(
        {k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(
        f"{API_BASE}{path}?{qs}" if qs else f"{API_BASE}{path}",
        headers={"X-API-Key": key, "Accept": "application/json",
                 "User-Agent": "new-business-leads-mcp/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read().decode("utf-8"))
        except Exception:
            return {"error": f"http_{exc.code}",
                    "detail": "The filings API returned an error "
                              "with no readable body."}
    except Exception as exc:  # network down, DNS, timeout
        return {"error": "api_unreachable",
                "detail": f"The filings API did not answer: {exc}"}


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _check_state(state):
    if state is None:
        return None, None
    s = str(state).strip().upper()
    if s not in STATES:
        return None, {"error": "bad_state",
                      "detail": f"State '{state}' is not covered.",
                      "valid_states": STATES}
    return s, None


def _check_days(days):
    if days is None:
        return None, None
    if int(days) < 1:
        return None, {"error": "bad_days",
                      "detail": "days must be a positive integer."}
    return int(days), None


def _clamp_limit(limit):
    return min(max(int(limit), 1), 100)


# ---------------------------------------------------------------------------
# Tool implementations (plain functions; the MCP tools wrap these)
# ---------------------------------------------------------------------------


def newest_businesses_impl(key, state=None, days=90, limit=25,
                           fetch=None):
    fetch = fetch or _api_get
    s, err = _check_state(state)
    if err:
        return err
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": s, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def businesses_by_industry_impl(key, state=None, category=None,
                                days=None, limit=25, fetch=None):
    fetch = fetch or _api_get
    s, err = _check_state(state)
    if err:
        return err
    cat = (category or "").strip().lower()
    if not cat:
        return {"error": "bad_category",
                "detail": "category is required: an industry slug "
                          "from the filings API's /v1/categories "
                          "taxonomy, e.g. 'food-and-dining' or "
                          "'construction-and-trades'."}
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": s, "category": cat, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def businesses_by_need_impl(key, state=None, need=None, days=None,
                            limit=25, fetch=None):
    fetch = fetch or _api_get
    s, err = _check_state(state)
    if err:
        return err
    nd = (need or "").strip().lower()
    if not nd:
        return {"error": "bad_need",
                "detail": "need is required: a likely-need segment "
                          "slug from the filings API's "
                          "/v1/categories taxonomy, e.g. "
                          "'needs-website' or "
                          "'likely-hiring-cdl-drivers'."}
    d, err = _check_days(days)
    if err:
        return err
    return fetch("/v1/businesses",
                 {"state": s, "need": nd, "age_days": d,
                  "limit": _clamp_limit(limit)}, key)


def new_business_count_impl(key, state=None, days=90, fetch=None):
    fetch = fetch or _api_get
    s, err = _check_state(state)
    if err:
        return err
    d, err = _check_days(days)
    if err:
        return err
    body = fetch("/v1/businesses",
                 {"state": s, "age_days": d, "limit": 1}, key)
    if "error" in body:
        return body
    out = {"count": body.get("count"),
           "state": s or "all", "days": d}
    if body.get("age_reference_date"):
        out["age_reference_date"] = body["age_reference_date"]
    return out


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def newest_businesses(
    ctx: Context,
    state: Optional[str] = None,
    days: int = 90,
    limit: int = 25,
) -> dict:
    """The newest business filings — the freshest sales leads in
    the dataset. Optional state (one of AK, CO, CT, FL, IA, LA, NY,
    OR, PA) narrows to one state; omit it for all nine. days means
    filed within the last N days of the dataset's newest filing
    (per-state anchor when one state is in play). Returns the
    API's {count, limit, offset, results, scope} page, newest
    first. Uses your own filings API key; counts against its
    daily quota."""
    key, err = _require_key(ctx)
    if err:
        return err
    return newest_businesses_impl(key, state=state, days=days,
                                  limit=limit)


@mcp.tool()
def businesses_by_industry(
    ctx: Context,
    state: Optional[str] = None,
    category: Optional[str] = None,
    days: Optional[int] = None,
    limit: int = 25,
) -> dict:
    """New filings in one industry category — e.g. every new
    restaurant, trucking company or salon filed in a state. The
    category is a slug from the filings API's /v1/categories
    taxonomy and is required; it is inferred from the business
    name by the API's classifier, so it is a strong signal, not a
    registry fact. Optional days narrows to filings from the last
    N days of the dataset. Uses your own filings API key."""
    key, err = _require_key(ctx)
    if err:
        return err
    return businesses_by_industry_impl(key, state=state,
                                       category=category,
                                       days=days, limit=limit)


@mcp.tool()
def businesses_by_need(
    ctx: Context,
    state: Optional[str] = None,
    need: Optional[str] = None,
    days: Optional[int] = None,
    limit: int = 25,
) -> dict:
    """New filings in one likely-need segment — businesses likely
    to need a website, bookkeeping, CDL drivers and the like. The
    need is a slug from the filings API's /v1/categories taxonomy
    and is required. Segments are likely-need inferences from the
    filing, labeled as such — a reason to call, not a verified
    requirement. Optional days narrows to the last N days of the
    dataset. Uses your own filings API key."""
    key, err = _require_key(ctx)
    if err:
        return err
    return businesses_by_need_impl(key, state=state, need=need,
                                   days=days, limit=limit)


@mcp.tool()
def new_business_count(
    ctx: Context,
    state: Optional[str] = None,
    days: int = 90,
) -> dict:
    """How many new filings match a state and a filing-age window,
    without pulling the list: the size of the lead pool before you
    spend quota on it. Omit state for all nine states. Uses your
    own filings API key (one lightweight call)."""
    key, err = _require_key(ctx)
    if err:
        return err
    return new_business_count_impl(key, state=state, days=days)


try:
    from starlette.responses import JSONResponse

    @mcp.custom_route("/health", methods=["GET"])
    async def _health(request):  # hosted health check (HTTP transport)
        return JSONResponse({
            "status": "ok", "service": "new-business-leads-mcp",
            "api_base": API_BASE, "states": STATES,
            "dataset_records": DATASET_RECORDS,
            "dataset_generated_at": DATASET_GENERATED_AT})
except Exception:  # older SDK without custom_route: hosted check
    pass               # falls back to /mcp; stdio is unaffected


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--transport", choices=["stdio", "streamable-http"],
                    default="stdio")
    try:
        default_port = int(os.environ.get("PORT", "8795"))
    except ValueError:
        default_port = 8795
    ap.add_argument("--port", type=int, default=default_port,
                    help="streamable-http listen port "
                         "(default: PORT env var, else 8795)")
    ap.add_argument("--host", default="127.0.0.1",
                    help="streamable-http bind address")
    args = ap.parse_args()
    if args.transport == "streamable-http":
        mcp.settings.host = args.host
        mcp.settings.port = args.port
    print(f"New Business Leads MCP server: {DATASET_RECORDS} records, "
          f"{len(STATES)} states via {API_BASE}, "
          f"transport={args.transport}", file=sys.stderr)
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
