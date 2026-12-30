"""Amplitud diaria de cambios de las gasolineras (datos oficiales guardados).

Cada día se guardan los precios de más de 11.000 estaciones en ``data/hist``.
De ahí se calcula cuántas estaciones cambian el precio, cuántas suben y cuántas
bajan, y cuánto cambia de media el precio de cada zona. Es una señal que el
precio medio agregado no da: dice si el movimiento ya se está extendiendo por
las gasolineras o si solo lo hace una minoría.

El fichero se actualiza de forma incremental: solo lee los volcados nuevos.
"""
from __future__ import annotations

import gzip
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .config import DATA

PATH = DATA / "breadth.json"
FUELS = ("g95e5", "gasoleo-a", "g98e5", "gasoleo-premium")
FIELDS = ("chg", "up", "down", "share")


def _hist_files() -> list[tuple[str, Path]]:
    try:
        from .station_model import HIST_DIR
    except Exception:
        return []
    out = []
    for p in sorted(Path(HIST_DIR).glob("*.json.gz")):
        d = p.name[:10]
        if len(d) == 10 and d[4] == "-":
            out.append((d, p))
    return out


def _read_day(path: Path) -> dict:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            day = json.load(fh)
        return day if isinstance(day, dict) else {}
    except Exception:
        return {}


def _empty_day() -> dict:
    return {"national": {}, "ccaa": {}, "provinces": {}}


def _add_stats(dest: dict, fuel: str, changes: list[float]) -> None:
    if not changes:
        return
    arr = np.asarray(changes, dtype=float)
    dest[fuel] = {
        "chg": round(float(arr.mean()), 5),
        "up": round(float((arr > 5e-4).mean()), 4),
        "down": round(float((arr < -5e-4).mean()), 4),
        "share": round(float((np.abs(arr) >= 5e-4).mean()), 4),
    }


def _stats_for_day(prev: dict, day: dict) -> dict:
    """Estadísticas de cambios entre el volcado anterior y el actual."""
    out = _empty_day()
    nat: dict[str, list[float]] = {f: [] for f in FUELS}
    zones: dict[tuple[str, str], dict[str, list[float]]] = {}
    for sid, st in day.items():
        pr = st.get("p") or {}
        old = prev.get(sid) if prev else None
        if not old:
            continue
        oldp = old.get("p") or {}
        cc = str(st.get("ccaa") or "")
        pv = str(st.get("prov") or "")
        for fuel in FUELS:
            a, b = pr.get(fuel), oldp.get(fuel)
            if a is None or b is None:
                continue
            chg = round(float(a) - float(b), 4)
            if abs(chg) < 5e-4:
                chg = 0.0
            nat[fuel].append(chg)
            for kind, zid in (("ccaa", cc), ("provinces", pv)):
                if zid:
                    z = zones.setdefault((kind, zid), {f: [] for f in FUELS})
                    z[fuel].append(chg)
    for fuel in FUELS:
        _add_stats(out["national"], fuel, nat[fuel])
    for (kind, zid), by_fuel in zones.items():
        for fuel in FUELS:
            _add_stats(out[kind].setdefault(zid, {}), fuel, by_fuel[fuel])
    return out


def build(force: bool = False) -> dict | None:
    """Actualiza data/breadth.json con los volcados nuevos de data/hist."""
    files = _hist_files()
    if not files:
        return None
    data = None
    if not force and PATH.exists():
        try:
            data = json.loads(PATH.read_text(encoding="utf-8"))
        except Exception:
            data = None
    if data is None or not data.get("dates"):
        data = {"updated": None, "dates": [], "national": {}, "ccaa": {},
                "provinces": {}}
        old_dates = set()
    else:
        old_dates = set(data.get("dates") or [])
    todo = [(d, p) for d, p in files if d not in old_dates]
    if not todo:
        return data

    # El día anterior al primero nuevo ya puede estar en el fichero: se lee
    # su volcado para calcular bien los cambios de ese primer día.
    prev_cache: dict[str, dict] = {}
    for d, path in todo:
        idx = [i for i, (dd, _p) in enumerate(files) if dd == d]
        prev_day = {}
        if idx and idx[0] > 0:
            pd, ppath = files[idx[0] - 1]
            if pd not in prev_cache:
                prev_cache[pd] = _read_day(ppath)
            prev_day = prev_cache[pd]
        day = _read_day(path)
        if len(day) < 100:
            continue
        prev_cache[d] = day
        stats = _stats_for_day(prev_day, day)
        data["dates"].append(d)
        pos = len(data["dates"]) - 1
        # Cada serie debe tener exactamente `pos` valores antes de añadir el
        # de hoy. Así un día sin datos deja None en su posición y no desplaza
        # los días siguientes.
        for fuel in FUELS:
            arrs = data["national"].setdefault(fuel, {k: [] for k in FIELDS})
            if len(arrs["chg"]) < pos:
                for k in FIELDS:
                    arrs[k].extend([None] * (pos - len(arrs[k])))
            v = stats["national"].get(fuel) or {}
            for k in FIELDS:
                arrs[k].append(v.get(k))
        for kind in ("ccaa", "provinces"):
            all_zones = set(data[kind]) | set(stats[kind])
            for zid in all_zones:
                dest = data[kind].setdefault(zid, {})
                by_fuel = stats[kind].get(zid) or {}
                for fuel in set(dest) | set(by_fuel):
                    arrs = dest.setdefault(fuel, {k: [] for k in FIELDS})
                    if len(arrs["chg"]) < pos:
                        for k in FIELDS:
                            arrs[k].extend([None] * (pos - len(arrs[k])))
                    v = by_fuel.get(fuel) or {}
                    if v:
                        for k in FIELDS:
                            arrs[k].append(v.get(k))
                    else:
                        for k in FIELDS:
                            arrs[k].append(None)
    data["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tmp = PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    os.replace(tmp, PATH)
    return data


_CACHE: dict = {"mtime": None, "data": None}


def _load() -> dict | None:
    try:
        if not PATH.exists():
            built = build()
            if built is not None:
                _CACHE["mtime"] = PATH.stat().st_mtime
                _CACHE["data"] = built
            return built
        mtime = PATH.stat().st_mtime
        if _CACHE["data"] is not None and _CACHE["mtime"] == mtime:
            return _CACHE["data"]
        data = json.loads(PATH.read_text(encoding="utf-8"))
        _CACHE["mtime"], _CACHE["data"] = mtime, data
        return data
    except Exception:
        return None


def align(dates, scope: str, zone: str | None, fuel: str,
          code: str | None = None) -> dict[str, np.ndarray] | None:
    """Series de amplitud alineadas con las fechas del modelo (NaN si faltan)."""
    data = _load()
    if not data:
        return None
    index = {d: i for i, d in enumerate(data.get("dates") or [])}
    n = len(dates)
    out = {k: np.full(n, np.nan) for k in FIELDS}
    if scope == "nacional":
        block = (data.get("national") or {}).get(fuel)
    elif scope == "ccaa":
        block = ((data.get("ccaa") or {}).get(str(code or zone or "")) or {}).get(fuel)
    else:
        block = ((data.get("provinces") or {}).get(str(code or zone or "")) or {}).get(fuel)
    if not block:
        return out
    for k in FIELDS:
        arr = block.get(k) or []
        for i, d in enumerate(dates):
            j = index.get(d.isoformat() if hasattr(d, "isoformat") else str(d))
            if j is not None and j < len(arr) and arr[j] is not None:
                out[k][i] = float(arr[j])
    return out
