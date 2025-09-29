# app/storage.py
from pathlib import Path
from typing import List, Dict, Any
import json, os

# Use /var/data if provided (e.g., on Render), else local ./data folder
DATA_DIR = os.getenv("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data"))
DATA = Path(DATA_DIR)
DATA.mkdir(parents=True, exist_ok=True)

def _p(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

def fixtures_path(d: str) -> Path: return DATA / f"fixtures_{d}.json"
def odds_path(d: str)     -> Path: return DATA / f"odds_{d}.json"
def picks_path(d: str)    -> Path: return DATA / f"picks_{d}.json"

def _load(path: Path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None

def _save(path: Path, obj: Any):
    _p(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def load_fixtures(d: str) -> List[Dict[str, Any]]:
    obj = _load(fixtures_path(d))
    if not obj: return []
    if isinstance(obj, dict) and "fixtures" in obj:
        return obj["fixtures"]
    if isinstance(obj, list):
        return obj
    return []

def save_fixtures(d: str, fixtures: List[Dict[str, Any]]) -> None:
    _save(fixtures_path(d), {"fixtures": fixtures})

def load_odds_map(d: str) -> Dict[str, Dict[str, float]]:
    obj = _load(odds_path(d))
    if not obj: return {}
    rows = obj.get("odds", obj if isinstance(obj, list) else [])
    m: Dict[str, Dict[str, float]] = {}
    for row in rows:
        fid = row.get("fixture_id"); market = row.get("market"); price = row.get("price")
        if fid and market and price is not None:
            m.setdefault(fid, {})[market] = price
    return m

def append_odds(d: str, rows: List[Dict[str, Any]]) -> None:
    obj = _load(odds_path(d)) or {"odds": []}
    obj["odds"].extend(rows)
    _save(odds_path(d), obj)

def load_picks(d: str) -> List[Dict[str, Any]]:
    obj = _load(picks_path(d))
    if not obj: return []
    if isinstance(obj, dict) and "picks" in obj:
        return obj["picks"]
    if isinstance(obj, list):
        return obj
    return []

def save_picks(d: str, picks: List[Dict[str, Any]]) -> None:
    _save(picks_path(d), {"picks": picks})
