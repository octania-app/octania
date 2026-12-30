"""Variables del modelo, agrupadas por familias para poder experimentar."""
from __future__ import annotations

import math
from datetime import date
from functools import lru_cache

import numpy as np

BARREL_LITERS = 158.987
STEP_EPS = 5e-4  # un cambio menor que esto no cuenta como cambio de precio

# ---------------------------------------------------------------- festivos
def _easter(year: int) -> date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=1)
def holidays() -> list[date]:
    out: set[date] = set()
    for y in range(2006, 2031):
        out.update(
            date(y, m, d)
            for m, d in ((1, 1), (1, 6), (5, 1), (8, 15), (10, 12),
                         (11, 1), (12, 6), (12, 8), (12, 25))
        )
        out.add(_easter(y) - __import__("datetime").timedelta(days=2))  # Viernes Santo
    return sorted(out)


def days_to_holiday(d: date, limit: int = 21) -> int:
    for h in holidays():
        if h >= d:
            delta = (h - d).days
            return delta if delta <= limit else limit
    return limit


# -------------------------------------------------------------- variables
GROUPS = {
    "precio": [
        "p_now", "ret_1", "ret_3", "ret_7", "ret_14", "ret_28",
        "d_7", "d_14", "d_28", "ema_dev_7", "ema_dev_28", "aceleracion",
    ],
    "crudo": [
        "brent", "brent_d7", "brent_d14", "brent_ret7", "brent_dev28",
        "eurusd", "eurusd_ret7", "coste", "coste_ret7", "margen", "margen_z",
    ],
    "calendario": [
        "dow_sin", "dow_cos", "semana_sin", "semana_cos",
        "dia_mes", "festivo_cerca",
    ],
    "extra": [
        "vol_7", "vol_28", "rango_14", "ratio_anual", "pct_positivos_14",
    ],
    "escalon": [
        "dias_sin_cambio", "ultimo_cambio", "dow_cambio_sin", "dow_cambio_cos",
    ],
    # Familias nuevas: plazos largos del crudo, volatilidad del crudo, margen,
    # hueco frente al coste, racha y vuelta a la media.
    "nuevo": [
        "ret_56", "brent_ret14", "brent_ret28", "brent_vol14",
        "coste_d14", "margen_d7", "eurusd_dev28", "reversion_28",
        "racha_14", "hueco_coste_7", "mes_sin", "mes_cos",
    ],
    # Familia profunda: más plazos, asimetría del crudo, volatilidad larga,
    # paso del coste al surtidor y amplitud de cambios de 11.000 gasolineras.
    "profundo": [
        "ret_2", "ret_5", "ret_10", "vol_14", "vol_90",
        "brent_ret1", "brent_ret3", "brent_ret5",
        "coste_ret1", "coste_ret3", "coste_d7", "coste_up_14", "coste_dn_14",
        "margen_ratio", "pass_28", "reversion_90", "rango_28", "tendencia_7_28",
        "bread_chg", "bread_chg_lag1", "bread_up", "bread_down",
        "bread_share", "bread_chg3", "bread_ok",
    ],
}

SETS = {
    "S1": GROUPS["precio"],
    "S2": GROUPS["precio"] + GROUPS["crudo"],
    "S3": GROUPS["precio"] + GROUPS["crudo"] + GROUPS["calendario"],
    "S4": GROUPS["precio"] + GROUPS["crudo"] + GROUPS["calendario"] + GROUPS["extra"],
    "S5": GROUPS["precio"] + GROUPS["crudo"] + GROUPS["calendario"]
          + GROUPS["extra"] + GROUPS["escalon"],
    "S6": GROUPS["precio"] + GROUPS["crudo"] + GROUPS["calendario"]
          + GROUPS["extra"] + GROUPS["escalon"] + GROUPS["nuevo"],
    "S7": GROUPS["precio"] + GROUPS["crudo"] + GROUPS["calendario"]
          + GROUPS["extra"] + GROUPS["escalon"] + GROUPS["nuevo"]
          + GROUPS["profundo"],
}

ALL_FEATURES = SETS["S7"]

# Texto para la interfaz.
PRETTY = {
    "p_now": "precio actual",
    "ret_1": "cambio de ayer",
    "ret_3": "impulso 3 días",
    "ret_7": "impulso 7 días",
    "ret_14": "impulso 14 días",
    "ret_28": "impulso 28 días",
    "d_7": "diferencia 7 días",
    "d_14": "diferencia 14 días",
    "d_28": "diferencia 28 días",
    "ema_dev_7": "desvío sobre media 7",
    "ema_dev_28": "desvío sobre media 28",
    "aceleracion": "aceleración del precio",
    "brent": "Brent",
    "brent_d7": "Brent, 7 días",
    "brent_d14": "Brent, 14 días",
    "brent_ret7": "Brent, impulso 7",
    "brent_dev28": "Brent sobre su media",
    "eurusd": "euro-dólar",
    "eurusd_ret7": "euro-dólar, impulso",
    "coste": "coste del crudo",
    "coste_ret7": "coste, impulso 7",
    "margen": "margen frente al crudo",
    "margen_z": "margen atípico",
    "dow_sin": "día de la semana",
    "dow_cos": "día de la semana",
    "semana_sin": "época del año",
    "semana_cos": "época del año",
    "dia_mes": "día del mes",
    "festivo_cerca": "festivo cerca",
    "vol_7": "volatilidad 7",
    "vol_28": "volatilidad 28",
    "rango_14": "rango de 14 días",
    "ratio_anual": "precio frente a hace un año",
    "pct_positivos_14": "días al alza de 14",
    "dias_sin_cambio": "días sin cambiar",
    "ultimo_cambio": "tamaño del último cambio",
    "dow_cambio_sin": "día del último cambio",
    "dow_cambio_cos": "día del último cambio",
    "ret_56": "impulso 56 días",
    "brent_ret14": "Brent, impulso 14",
    "brent_ret28": "Brent, impulso 28",
    "brent_vol14": "volatilidad del Brent",
    "coste_d14": "coste del crudo, 14 días",
    "margen_d7": "margen, cambio 7 días",
    "eurusd_dev28": "euro-dólar sobre su media",
    "reversion_28": "desvío atípico del precio",
    "racha_14": "racha de días al alza o a la baja",
    "hueco_coste_7": "hueco frente al coste del crudo",
    "mes_sin": "mes del año",
    "mes_cos": "mes del año",
    "ret_2": "impulso 2 días",
    "ret_5": "impulso 5 días",
    "ret_10": "impulso 10 días",
    "vol_14": "volatilidad 14",
    "vol_90": "volatilidad 90",
    "brent_ret1": "Brent, cambio de ayer",
    "brent_ret3": "Brent, impulso 3",
    "brent_ret5": "Brent, impulso 5",
    "coste_ret1": "coste, cambio de ayer",
    "coste_ret3": "coste, impulso 3",
    "coste_d7": "coste del crudo, 7 días",
    "coste_up_14": "coste, subida 14 días",
    "coste_dn_14": "coste, bajada 14 días",
    "margen_ratio": "margen sobre el precio",
    "pass_28": "paso del coste al surtidor",
    "reversion_90": "desvío atípico a 90 días",
    "rango_28": "rango de 28 días",
    "tendencia_7_28": "cambio de tendencia",
    "bread_chg": "cambio medio de las gasolineras",
    "bread_chg_lag1": "cambio de las gasolineras ayer",
    "bread_up": "gasolineras que suben",
    "bread_down": "gasolineras que bajan",
    "bread_share": "gasolineras que cambian",
    "bread_chg3": "cambio de gasolineras, 3 días",
    "bread_ok": "amplitud de gasolineras disponible",
}

MIN_HISTORY = 380  # hace falta un año para la variable anual


def _ema(x: np.ndarray, span: int) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.empty_like(x)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = alpha * x[i] + (1 - alpha) * out[i - 1]
    return out


def _returns(x: np.ndarray) -> np.ndarray:
    r = np.zeros_like(x)
    r[1:] = np.diff(x) / np.maximum(x[:-1], 1e-6)
    return r


def _roll_mean(x: np.ndarray, w: int) -> np.ndarray:
    c = np.cumsum(np.insert(x, 0, 0.0))
    idx = np.arange(len(x))
    start = np.maximum(0, idx - w + 1)
    return (c[idx + 1] - c[start]) / (idx - start + 1)


def _roll_std(x: np.ndarray, w: int) -> np.ndarray:
    m = _roll_mean(x, w)
    m2 = _roll_mean(x * x, w)
    return np.sqrt(np.maximum(m2 - m * m, 0.0))


def _roll_range(x: np.ndarray, w: int) -> np.ndarray:
    """Máximo menos mínimo de los últimos w valores (ventana con relleno)."""
    pad = np.concatenate([np.full(w - 1, x[0]), x])
    if len(pad) < w:
        return np.zeros_like(x)
    sw = np.lib.stride_tricks.sliding_window_view(pad, w)
    return sw.max(axis=1) - sw.min(axis=1)


def context(p: np.ndarray, b: np.ndarray, e: np.ndarray,
            bread: dict | None = None) -> dict:
    """Series auxiliares calculadas una vez (no dependen del día)."""
    p = np.asarray(p, dtype=float)
    b = np.asarray(b, dtype=float)
    e = np.asarray(e, dtype=float)
    n = len(p)
    rets = _returns(p)
    bret = _returns(b)
    cost = b / BARREL_LITERS * e
    margen = p - cost
    m_mu = _roll_mean(margen, 28)
    m_sd = np.maximum(_roll_std(margen, 28), 1e-4)
    # Los precios se mueven a saltos: guardamos cuándo fue el último y de cuánto.
    last = np.zeros(n, dtype=int)
    last_change = np.zeros(n)
    for i in range(1, n):
        if abs(float(p[i] - p[i - 1])) >= STEP_EPS:
            last[i] = i
            last_change[i] = float(p[i] - p[i - 1])
        else:
            last[i] = last[i - 1]
            last_change[i] = last_change[i - 1]
    # Racha firmada: días seguidos al alza (+) o a la baja (-).
    streak = np.zeros(n)
    for i in range(1, n):
        diff = float(p[i] - p[i - 1])
        if abs(diff) < STEP_EPS:
            streak[i] = streak[i - 1]
        elif diff > 0:
            streak[i] = streak[i - 1] + 1 if streak[i - 1] > 0 else 1
        else:
            streak[i] = streak[i - 1] - 1 if streak[i - 1] < 0 else -1
    p_mu = _roll_mean(p, 28)
    p_sd = np.maximum(_roll_std(p, 28), 1e-4)
    p_mu90 = _roll_mean(p, 90)
    p_sd90 = np.maximum(_roll_std(p, 90), 1e-4)
    brent_mu28 = _roll_mean(b, 28)
    eurusd_mu28 = _roll_mean(e, 28)
    rango14 = _roll_range(p, 14)
    rango28 = _roll_range(p, 28)
    sw14 = np.lib.stride_tricks.sliding_window_view(
        np.concatenate([np.full(13, p[0]), p]), 14)
    pct_pos14 = (np.diff(sw14, axis=1) > 0).mean(axis=1)

    # Amplitud de las gasolineras: si no hay dato, se usa el cambio del precio
    # medio como aproximación y la marca bread_ok avisa de que es aproximada.
    fb = np.zeros(n)
    fb[1:] = p[1:] - p[:-1]
    raw = (bread or {}).get("chg")
    if raw is not None and len(raw) == n:
        raw = np.asarray(raw, dtype=float)
        ok = np.isfinite(raw)
    else:
        raw = np.full(n, np.nan)
        ok = np.zeros(n, dtype=bool)
    b_chg = np.where(ok, raw, fb)
    if bread:
        def col(key, default):
            arr = bread.get(key)
            if arr is None or len(arr) != n:
                return default
            arr = np.asarray(arr, dtype=float)
            return np.where(np.isfinite(arr), arr, default)
    else:
        col = None
    if col is None:
        b_up = (fb > STEP_EPS).astype(float)
        b_down = (fb < -STEP_EPS).astype(float)
        b_share = (np.abs(fb) >= STEP_EPS).astype(float)
    else:
        b_up = col("up", (fb > STEP_EPS).astype(float))
        b_down = col("down", (fb < -STEP_EPS).astype(float))
        b_share = col("share", (np.abs(fb) >= STEP_EPS).astype(float))
    b_chg_lag1 = np.concatenate([[0.0], b_chg[:-1]])
    b_chg3 = _roll_mean(b_chg, 3)
    return {
        "ret": rets,
        "bret": bret,
        "ema7": _ema(p, 7),
        "ema28": _ema(p, 28),
        "cost": cost,
        "margen": margen,
        "margen_mu": m_mu,
        "margen_sd": m_sd,
        "last": last,
        "last_change": last_change,
        "streak": streak,
        "p_mu": p_mu,
        "p_sd": p_sd,
        "p_mu90": p_mu90,
        "p_sd90": p_sd90,
        "vol7": _roll_std(rets, 7),
        "vol14": _roll_std(rets, 14),
        "vol28": _roll_std(rets, 28),
        "vol90": _roll_std(rets, 90),
        "brent_mu28": brent_mu28,
        "brent_vol14": _roll_std(bret, 14),
        "eurusd_mu28": eurusd_mu28,
        "rango14": rango14,
        "rango28": rango28,
        "pct_pos14": pct_pos14,
        "bread_chg": b_chg,
        "bread_chg_lag1": b_chg_lag1,
        "bread_up": b_up,
        "bread_down": b_down,
        "bread_share": b_share,
        "bread_chg3": b_chg3,
        "bread_ok": ok.astype(float),
    }


def values(p, b, e, dates, i: int, ctx: dict) -> dict:
    d = dates[i]
    cost = float(ctx["cost"][i])
    cost7 = float(ctx["cost"][i - 7])
    cost14 = float(ctx["cost"][i - 14])
    margen = float(ctx["margen"][i])
    w = d.isocalendar()[1]
    dow = d.weekday()
    ret = ctx["ret"]
    return {
        "p_now": float(p[i]),
        "ret_1": float(ret[i] * 100),
        "ret_2": float((p[i] / p[i - 2] - 1) * 100),
        "ret_3": float((p[i] / p[i - 3] - 1) * 100),
        "ret_5": float((p[i] / p[i - 5] - 1) * 100),
        "ret_7": float((p[i] / p[i - 7] - 1) * 100),
        "ret_10": float((p[i] / p[i - 10] - 1) * 100),
        "ret_14": float((p[i] / p[i - 14] - 1) * 100),
        "ret_28": float((p[i] / p[i - 28] - 1) * 100),
        "d_7": float(p[i] - p[i - 7]),
        "d_14": float(p[i] - p[i - 14]),
        "d_28": float(p[i] - p[i - 28]),
        "ema_dev_7": float(p[i] - ctx["ema7"][i]),
        "ema_dev_28": float(p[i] - ctx["ema28"][i]),
        "aceleracion": float((p[i] / p[i - 7] - p[i - 7] / p[i - 14]) * 100),
        "brent": float(b[i]),
        "brent_d7": float(b[i] - b[i - 7]),
        "brent_d14": float(b[i] - b[i - 14]),
        "brent_ret1": float(ctx["bret"][i] * 100),
        "brent_ret3": float((b[i] / b[i - 3] - 1) * 100),
        "brent_ret5": float((b[i] / b[i - 5] - 1) * 100),
        "brent_ret7": float((b[i] / b[i - 7] - 1) * 100),
        "brent_dev28": float(b[i] - ctx["brent_mu28"][i]),
        "eurusd": float(e[i]),
        "eurusd_ret7": float((e[i] / e[i - 7] - 1) * 100),
        "eurusd_dev28": float(e[i] - ctx["eurusd_mu28"][i]),
        "coste": cost,
        "coste_ret1": float((cost / float(ctx["cost"][i - 1]) - 1) * 100),
        "coste_ret3": float((cost / float(ctx["cost"][i - 3]) - 1) * 100),
        "coste_ret7": float((cost / cost7 - 1) * 100),
        "coste_d7": float(cost - cost7),
        "coste_d14": float(cost - cost14),
        "coste_up_14": float(max(0.0, cost - cost14)),
        "coste_dn_14": float(min(0.0, cost - cost14)),
        "margen": margen,
        "margen_z": float((margen - ctx["margen_mu"][i]) / ctx["margen_sd"][i]),
        "margen_d7": float(margen - float(ctx["margen"][i - 7])),
        "margen_ratio": float(margen / p[i]) if p[i] else 0.0,
        "dow_sin": math.sin(2 * math.pi * dow / 7),
        "dow_cos": math.cos(2 * math.pi * dow / 7),
        "semana_sin": math.sin(2 * math.pi * w / 52.0),
        "semana_cos": math.cos(2 * math.pi * w / 52.0),
        "dia_mes": float(d.day) / 31.0,
        "festivo_cerca": 1.0 if days_to_holiday(d, 14) <= 3 else 0.0,
        "vol_7": float(ctx["vol7"][i] * 100),
        "vol_14": float(ctx["vol14"][i] * 100),
        "vol_28": float(ctx["vol28"][i] * 100),
        "vol_90": float(ctx["vol90"][i] * 100),
        "rango_14": float(ctx["rango14"][i]),
        "rango_28": float(ctx["rango28"][i] / p[i] * 100) if p[i] else 0.0,
        "ratio_anual": float((p[i] / p[i - 364] - 1) * 100),
        "pct_positivos_14": float(ctx["pct_pos14"][i]),
        "dias_sin_cambio": float(i - ctx["last"][i]),
        "ultimo_cambio": float(ctx["last_change"][i]),
        "dow_cambio_sin": math.sin(2 * math.pi * dates[ctx["last"][i]].weekday() / 7),
        "dow_cambio_cos": math.cos(2 * math.pi * dates[ctx["last"][i]].weekday() / 7),
        "ret_56": float((p[i] / p[i - 56] - 1) * 100),
        "brent_ret14": float((b[i] / b[i - 14] - 1) * 100),
        "brent_ret28": float((b[i] / b[i - 28] - 1) * 100),
        "brent_vol14": float(ctx["brent_vol14"][i] * 100),
        "reversion_28": float((p[i] - ctx["p_mu"][i]) / ctx["p_sd"][i]),
        "reversion_90": float((p[i] - ctx["p_mu90"][i]) / ctx["p_sd90"][i]),
        "racha_14": float(max(-14.0, min(14.0, ctx["streak"][i]))),
        "hueco_coste_7": float((p[i] - p[i - 7]) - (cost - cost7)),
        "pass_28": float((p[i] - p[i - 28]) - (cost - float(ctx["cost"][i - 28]))),
        "tendencia_7_28": float(((p[i] / p[i - 7] - 1) - (p[i] / p[i - 28] - 1)) * 100),
        "mes_sin": math.sin(2 * math.pi * d.month / 12.0),
        "mes_cos": math.cos(2 * math.pi * d.month / 12.0),
        "bread_chg": float(ctx["bread_chg"][i]),
        "bread_chg_lag1": float(ctx["bread_chg_lag1"][i]),
        "bread_up": float(ctx["bread_up"][i]),
        "bread_down": float(ctx["bread_down"][i]),
        "bread_share": float(ctx["bread_share"][i]),
        "bread_chg3": float(ctx["bread_chg3"][i]),
        "bread_ok": float(ctx["bread_ok"][i]),
    }


def table(p, b, e, dates, names: list[str], ctx: dict | None = None,
          bread: dict | None = None):
    """Matriz de variables para todos los días útiles (i >= MIN_HISTORY)."""
    if ctx is None:
        ctx = context(p, b, e, bread=bread)
    rows = np.empty((len(p) - MIN_HISTORY, len(names)), dtype=float)
    for j, i in enumerate(range(MIN_HISTORY, len(p))):
        r = values(p, b, e, dates, i, ctx)
        rows[j] = [r[k] for k in names]
    return rows, ctx


def build_many(p, b, e, dates, horizons, names: list[str],
               bread: dict | None = None) -> tuple[dict, np.ndarray]:
    """Construye de una sola pasada las matrices de todos los plazos.

    Devuelve ``{h: (X, y, idx, base)}`` y la fila de hoy con las variables.
    """
    ctx = context(p, b, e, bread=bread)
    rows, ctx = table(p, b, e, dates, names, ctx=ctx)
    n = len(p)
    out: dict[int, tuple] = {}
    for h in horizons:
        stop = n - h - MIN_HISTORY
        if stop <= 0:
            out[h] = (np.empty((0, len(names))), np.array([]), np.array([], dtype=int),
                      np.array([]))
            continue
        X = rows[:stop]
        idx = np.arange(MIN_HISTORY, n - h)
        base = np.asarray(p, dtype=float)[idx]
        y = np.asarray(p, dtype=float)[idx + h]
        out[h] = (X, y, idx, base)
    x_now = rows[-1] if len(rows) else np.zeros(len(names))
    return out, x_now


def build(p, b, e, dates, horizon: int, names: list[str],
          bread: dict | None = None):
    """Matriz de variables, objetivo y posiciones. El objetivo mira al futuro."""
    if bread is None:
        ctx = context(p, b, e)
    else:
        ctx = context(p, b, e, bread=bread)
    rows, ctx = table(p, b, e, dates, names, ctx=ctx)
    n = len(p)
    stop = n - horizon - MIN_HISTORY
    if stop <= 0:
        return (np.empty((0, len(names))), np.array([]),
                np.array([], dtype=int), np.array([]))
    X = rows[:stop]
    idx = np.arange(MIN_HISTORY, n - horizon)
    pa = np.asarray(p, dtype=float)
    base = pa[idx]
    y = pa[idx + horizon]
    return X, y, idx, base


def row_now(p, b, e, dates, names: list[str],
            bread: dict | None = None) -> np.ndarray:
    ctx = context(p, b, e, bread=bread)
    r = values(p, b, e, dates, len(p) - 1, ctx)
    return np.asarray([r[k] for k in names], dtype=float)


def top_drivers(names, contrib, k=5):
    order = np.argsort(-np.abs(contrib))[:k]
    return [
        {"name": PRETTY.get(names[i], names[i]), "value": round(float(contrib[i]), 4)}
        for i in order
    ]
