# app/main.py — FULL FILE (uses analyze_fixtures(fixtures, odds_map) and pick_top_safe(..., limit=5))

from __future__ import annotations

from fastapi import FastAPI, Body, Query
from typing import Any, Dict, List, Optional
from datetime import datetime
from zoneinfo import ZoneInfo
import traceback

from app.storage import (
    load_fixtures,
    save_fixtures,
    load_odds_map,
    load_picks,
    save_picks,
)
from app.analysis.simple_model import analyze_fixtures, pick_top_safe

APP_VERSION = "0.3.2"
TZ_ZA = ZoneInfo("Africa/Johannesburg")

app = FastAPI(title="SafePicks API", version=APP_VERSION)


# ---------------------------
# Helpers
# ---------------------------

def today_str(tz: ZoneInfo = TZ_ZA) -> str:
    return datetime.now(tz).date().isoformat()


def parse_iso_or_raise(iso_str: str) -> datetime:
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_ZA)
        return dt
    except Exception as e:
        raise ValueError(f"Invalid kickoff_iso: {iso_str!r}") from e


def fixture_id_for(row: Dict[str, Any]) -> str:
    dt = parse_iso_or_raise(row["kickoff_iso"]).astimezone(TZ_ZA)
    d = dt.date().isoformat()
    lg = row.get("league", "").strip()
    home = row.get("home", "").strip()
    away = row.get("away", "").strip()
    return f"{d}:{lg}:{home} vs {away}"


def ensure_fixture_ids(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        rr["id"] = rr.get("id") or fixture_id_for(rr)
        out.append(rr)
    return out


# ---------------------------
# Health
# ---------------------------

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "version": APP_VERSION,
        "server_time_za": datetime.now(TZ_ZA).isoformat(),
    }


# ---------------------------
# Fixtures
# ---------------------------

@app.post("/api/fixtures/batch")
def fixtures_batch(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    fixtures: List[Dict[str, Any]] = payload.get("fixtures") or []
    if not isinstance(fixtures, list) or not fixtures:
        return {"ok": False, "error": "no-fixtures-in-payload"}

    fixtures = ensure_fixture_ids(fixtures)

    by_date: Dict[str, List[Dict[str, Any]]] = {}
    for f in fixtures:
        d = parse_iso_or_raise(f["kickoff_iso"]).astimezone(TZ_ZA).date().isoformat()
        by_date.setdefault(d, []).append(f)

    added_dates: List[str] = []
    for d, group in by_date.items():
        existing = load_fixtures(d) or []
        seen = {row["id"] for row in existing}
        merged = existing[:]
        for r in group:
            if r["id"] not in seen:
                merged.append(r)
                seen.add(r["id"])
        save_fixtures(d, merged)
        added_dates.append(d)

    return {"ok": True, "added_dates": added_dates, "count": len(fixtures)}


@app.get("/api/fixtures/daily")
def fixtures_daily(date: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    d = date or today_str()
    return {"ok": True, "date": d, "fixtures": load_fixtures(d) or []}


# ---------------------------
# Analysis (wrapped so we see errors)
# ---------------------------

@app.get("/api/analyze")
def analyze_endpoint(date: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    d = date or today_str()
    try:
        fixtures = load_fixtures(d) or []
        if not fixtures:
            return {"ok": False, "date": d, "error": f"no-fixtures-for-{d}"}
        odds_map = load_odds_map(d)  # {}
        # ✅ correct signature: analyze_fixtures(fixtures, odds_map)
        candidates = analyze_fixtures(fixtures, odds_map or {})
        return {"ok": True, "date": d, "count": len(candidates), "candidates": candidates}
    except Exception as e:
        return {
            "ok": False,
            "date": d,
            "error": str(e),
            "trace": traceback.format_exc(limit=3),
        }


# ---------------------------
# Picks
# ---------------------------

@app.get("/api/picks/today")
def picks_today() -> Dict[str, Any]:
    d = today_str()
    return {"ok": True, "date": d, "picks": load_picks(d) or []}


@app.get("/api/picks/daily")
def picks_daily(date: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    d = date or today_str()
    return {"ok": True, "date": d, "picks": load_picks(d) or []}


# ---------------------------
# Admin: run full daily pipeline
# ---------------------------

@app.post("/api/admin/run_daily")
def admin_run_daily(body: Dict[str, Any] = Body(default={})):
    d = (body or {}).get("date") or today_str()
    try:
        fixtures = load_fixtures(d) or []
        if not fixtures:
            return {"ok": False, "error": f"no-fixtures-for-{d}", "date": d}

        odds_map = load_odds_map(d)
        # ✅ correct signature
        candidates = analyze_fixtures(fixtures, odds_map or {})
        # ✅ correct arg name for your picker
        top5 = pick_top_safe(candidates, limit=5)
        save_picks(d, top5)
        return {"ok": True, "date": d, "saved": len(top5)}
    except Exception as e:
        return {
            "ok": False,
            "date": d,
            "error": str(e),
            "trace": traceback.format_exc(limit=3),
        }
