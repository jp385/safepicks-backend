# app/analysis/simple_model.py
from typing import List, Dict, Any, Tuple, Optional

SAFE_STAGE = "deep-v0.2"

# A tiny heuristic “strength list” to bias safer props.
# (You can edit/extend this later or replace with real stats.)
STRONG_TEAMS = {
    "barcelona","real madrid","valencia","besiktas","midtjylland","hjk",
    "djurgården","everton","genoa","parma","lazio","napoli","milan",
    "cfr cluj","lille","rennes","lyon",
}

def _fixture_id(fx: Dict[str, Any]) -> str:
    # Must match what the storage uses when saving
    # "<date>:<league>:<home> vs <away>"
    date = fx.get("kickoff_iso", "")[:10]
    return f"{date}:{fx['league']}:{fx['home']} vs {fx['away']}"

def _is_strong(name: str) -> bool:
    return name.strip().lower() in STRONG_TEAMS

def _risk_from_conf(p: float) -> str:
    if p >= 0.88: return "LOW"
    if p >= 0.85: return "MED"
    return "HIGH"

def _edge(conf: float, price: Optional[float]) -> Optional[float]:
    """
    Edge (percentage points) vs implied probability of the posted price.
    edge_pp = (conf - 1/price) * 100
    """
    if not price or price <= 1.0:
        return None
    return round((conf - (1.0/price)) * 100.0, 2)

def analyze_fixtures(fixtures: List[Dict[str, Any]],
                     odds_map: Dict[str, Dict[str, float]]) -> List[Dict[str, Any]]:
    """
    Produce candidate picks per fixture using simple but safe heuristics.
    Returns a flat list of pick dicts:
      {fixture_id, market, confidence, risk, edge_pp?, stage}
    """
    candidates: List[Dict[str, Any]] = []

    for fx in fixtures:
        fid = _fixture_id(fx)
        home = fx["home"]; away = fx["away"]
        strong_home = _is_strong(home)
        strong_away = _is_strong(away)

        # 1) Safer totals: Over 1.5 goals
        conf_over15 = 0.86
        price_over15 = (odds_map.get(fid, {}) or {}).get("Over_1_5")
        candidates.append({
            "fixture_id": fid,
            "market": "Over_1_5",
            "confidence": conf_over15,
            "risk": _risk_from_conf(conf_over15),
            "edge_pp": _edge(conf_over15, price_over15),
            "stage": SAFE_STAGE,
        })

        # 2) Team to score at least one (prefer stronger team)
        if strong_home or not strong_away:
            conf_tg_home = 0.88 if strong_home else 0.85
            price_tg_home = (odds_map.get(fid, {}) or {}).get("TGO_0_5_HOME")
            candidates.append({
                "fixture_id": fid,
                "market": "TGO_0_5_HOME",  # Home team over 0.5 goals
                "confidence": conf_tg_home,
                "risk": _risk_from_conf(conf_tg_home),
                "edge_pp": _edge(conf_tg_home, price_tg_home),
                "stage": SAFE_STAGE,
            })
        else:
            conf_tg_away = 0.88 if strong_away else 0.85
            price_tg_away = (odds_map.get(fid, {}) or {}).get("TGO_0_5_AWAY")
            candidates.append({
                "fixture_id": fid,
                "market": "TGO_0_5_AWAY",
                "confidence": conf_tg_away,
                "risk": _risk_from_conf(conf_tg_away),
                "edge_pp": _edge(conf_tg_away, price_tg_away),
                "stage": SAFE_STAGE,
            })

        # 3) Win either half (safer than full-time for favs)
        if strong_home:
            conf_weh_home = 0.86
            price_weh_home = (odds_map.get(fid, {}) or {}).get("WinEitherHalf_HOME")
            candidates.append({
                "fixture_id": fid,
                "market": "WinEitherHalf_HOME",
                "confidence": conf_weh_home,
                "risk": _risk_from_conf(conf_weh_home),
                "edge_pp": _edge(conf_weh_home, price_weh_home),
                "stage": SAFE_STAGE,
            })
        elif strong_away:
            conf_weh_away = 0.86
            price_weh_away = (odds_map.get(fid, {}) or {}).get("WinEitherHalf_AWAY")
            candidates.append({
                "fixture_id": fid,
                "market": "WinEitherHalf_AWAY",
                "confidence": conf_weh_away,
                "risk": _risk_from_conf(conf_weh_away),
                "edge_pp": _edge(conf_weh_away, price_weh_away),
                "stage": SAFE_STAGE,
            })

    return candidates


def pick_top_safe(candidates: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, Any]]:
    """
    Filter to high-confidence picks and take the top N with a market priority:
      1) TGO_0_5_*   (team over 0.5 goals)
      2) Over_1_5
      3) WinEitherHalf_*
    Ensures at most one pick per fixture to diversify.
    """
    # Keep only >= 0.85 confidence
    hi = [c for c in candidates if c.get("confidence", 0) >= 0.85]

    market_priority = {
        "TGO_0_5_HOME": 1,
        "TGO_0_5_AWAY": 1,
        "Over_1_5": 2,
        "WinEitherHalf_HOME": 3,
        "WinEitherHalf_AWAY": 3,
    }

    def sort_key(c: Dict[str, Any]) -> Tuple:
        # Lower priority value first, then higher confidence, then better edge
        pr = market_priority.get(c["market"], 9)
        edge = c.get("edge_pp")
        # Negate for descending by conf and edge
        return (pr, -c["confidence"], -(edge if edge is not None else -999))

    hi.sort(key=sort_key)

    picked: List[Dict[str, Any]] = []
    seen_fixtures = set()

    for c in hi:
        if c["fixture_id"] in seen_fixtures:
            continue
        picked.append(c)
        seen_fixtures.add(c["fixture_id"])
        if len(picked) >= limit:
            break

    return picked
