"""Caché de la validación caminante del modelo.

La validación (varios cientos de ajustes sobre 730 días) es la parte cara de
cada previsión. Sus resultados (error, dirección, banda, listón y pesos de la
mezcla) cambian muy poco de un día a otro: se guardan en SQLite y cada
previsión reajusta solo el modelo final con los datos más recientes. Así el
sitio se puede regenerar cada 15 minutos sin repetir horas de cálculo.

La clave incluye el carburante, el ámbito, la zona, el plazo, la
configuración del modelo y la versión del código. Si cambia cualquiera de
ellos, se vuelve a validar. Para refrescar toda la caché:
    python -m scripts.build_eval_cache
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone

from .config import DATA

DB_PATH = DATA / "eval_cache.sqlite"
VERSION = "ia-v2"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.execute(
        "CREATE TABLE IF NOT EXISTS eval ("
        " k TEXT PRIMARY KEY, v TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    return c


def make_key(*parts) -> str:
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get(key: str) -> dict | None:
    try:
        with _connect() as c:
            row = c.execute("SELECT v FROM eval WHERE k=?", (key,)).fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def put(key: str, payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
    for attempt in range(6):
        try:
            with _connect() as c:
                c.execute(
                    "INSERT INTO eval(k, v, updated_at) VALUES(?,?,?) "
                    "ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=excluded.updated_at",
                    (key, text, datetime.now(timezone.utc).isoformat(timespec="seconds")),
                )
            return
        except sqlite3.OperationalError:
            time.sleep(0.1 * (attempt + 1))
        except Exception:
            return


def info() -> dict:
    try:
        with _connect() as c:
            row = c.execute("SELECT COUNT(*), MAX(updated_at) FROM eval").fetchone()
        return {"entries": int(row[0] or 0), "updated_at": row[1]}
    except Exception:
        return {"entries": 0, "updated_at": None}
