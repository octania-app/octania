"""Compara el conjunto nuevo de variables (S6) con el que usa la app y, si gana,
actualiza `data/model_config.json` con la mejor configuración por combustible y plazo.

Uso:
    python -m experiments.mejora
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import features, model, sources  # noqa: E402
from app.config import DATA, DEAD_ZONE, FUELS, HORIZONS  # noqa: E402

CONFIG_JSON = DATA / "model_config.json"
OUT_JSON = DATA / "model_improvement.json"
REPORT = Path(__file__).resolve().parent / "MEJORA_MODELO.md"


def specs_from(stack: list[dict], lam: float) -> tuple[dict, dict]:
    specs: dict[str, dict] = {}
    names: dict[str, dict] = {}
    for i, c in enumerate(stack):
        fam = c.get("family", "delta")
        name = f"{fam}{i}"
        if fam == "deriva":
            specs[name] = {"family": "deriva"}
            names[name] = {"family": "deriva", "halflife": 0.0}
            continue
        hl = float(c.get("halflife", 0.0))
        specs[name] = {"family": fam, "lam": float(c.get("lam", lam)),
                       "weight": float(c.get("weight", 0.5)), "halflife": hl}
        names[name] = {"family": fam, "halflife": hl}
    return specs, names


def eval_candidate(X, y, idx, base, cols, spec, drift, dead):
    specs, names = specs_from(spec["stack"], spec["lam"])
    extra = {n: drift for n, s in specs.items() if s["family"] == "deriva"}
    m, w, weights = model.evaluate_stack(
        specs, X[:, cols], y, idx, base, refit=spec["refit"], extra=extra, dead=dead)
    if not m:
        return {}, w, []
    stack = []
    for name, wt in weights.items():
        if wt <= 0 or name not in names:
            continue
        row = dict(names[name])
        row["lam"] = float(spec["lam"])
        row["weight"] = float(wt)
        stack.append(row)
    if not stack:
        stack = [{"family": "delta", "lam": float(spec["lam"]), "weight": 1.0,
                  "halflife": 0.0}]
    return m, w, stack


def run() -> dict:
    t0 = time.time()
    cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
    best = cfg.get("best", {})
    payload = sources.load_series("nacional", None)
    al = sources.augment(sources.align(payload, sources.load_fred("DCOILBRENTEU"),
                                      sources.load_fred("DEXUSEU")),
                         sources.load_current())
    names = features.ALL_FEATURES
    rows = []
    for fuel in FUELS:
        if fuel not in al["prices"]:
            continue
        p = al["prices"][fuel]
        for h in HORIZONS:
            old = best.get(fuel, {}).get(str(h))
            if not old:
                continue
            X, y, idx, base = features.build(p, al["brent"], al["eurusd"],
                                             al["dates"], h, names)
            if len(X) < 400:
                continue
            drift = (p[idx] - p[idx - 28]) * (h / 28.0)
            old_set = old.get("set", "S5")
            old_refit = int(old.get("refit", 28))
            lam = float(old.get("lam", 1.0))
            old_spec = {"stack": old.get("stack") or [
                {"family": "delta", "lam": lam, "weight": 1.0, "halflife": 0.0}],
                "lam": lam, "refit": old_refit}
            dead = DEAD_ZONE.get(h, 5e-4)
            old_cols = [features.ALL_FEATURES.index(n) for n in features.SETS[old_set]]
            m_old, w_old, st_old = eval_candidate(X, y, idx, base, old_cols,
                                                  old_spec, drift, dead)
            candidates = []
            sets = [old_set] + ([] if old_set == "S6" else ["S6"])
            for s in sets:
                cols = [features.ALL_FEATURES.index(n) for n in features.SETS[s]]
                for refit in sorted({old_refit, 7, 28}):
                    spec = {"stack": old_spec["stack"], "lam": lam, "refit": refit}
                    if s == old_set and refit == old_refit:
                        m, w, stack = m_old, w_old, st_old
                    else:
                        m, w, stack = eval_candidate(X, y, idx, base, cols,
                                                     spec, drift, dead)
                    if not m:
                        continue
                    candidates.append({"set": s, "refit": refit, "metrics": m,
                                       "blend": w, "stack": stack})
            ok = [c for c in candidates
                  if 84 <= c["metrics"]["coverage90"] <= 96] or candidates
            win = min(ok, key=lambda c: (c["metrics"]["mae"],
                                         -c["metrics"]["direction_acc"]))
            m = win["metrics"]
            entry = dict(old)
            entry.update({
                "set": win["set"], "family": "mezcla", "lam": lam,
                "refit": int(win["refit"]), "stack": win["stack"],
                "weight": 0.4, "blend": win["blend"], "mae": m["mae"],
                "mape": m["mape"], "direction": m["direction_acc"],
                "coverage": m["coverage90"],
                "direction3": m.get("direction3"),
                "selective": (m.get("selective") or {}).get("accuracy"),
            })
            best.setdefault(fuel, {})[str(h)] = entry
            rows.append({
                "fuel": fuel, "horizon": h,
                "old_set": old_set, "old_refit": old_refit,
                "old_mae": m_old.get("mae"), "old_direction": m_old.get("direction_acc"),
                "old_coverage": m_old.get("coverage90"),
                "old_skill": m_old.get("skill_vs_naive"),
                "new_set": win["set"], "new_refit": win["refit"],
                "new_mae": m["mae"], "new_direction": m["direction_acc"],
                "new_coverage": m["coverage90"], "new_skill": m.get("skill_vs_naive"),
                "new_weights": win["stack"],
                "delta_mae_pct": round((m["mae"] / m_old["mae"] - 1) * 100, 2)
                if m_old.get("mae") else None,
            })
            print(f"{fuel:16s} h={h:2d} {old_set}->{win['set']} refit "
                  f"{old_refit}->{win['refit']} mae {m_old['mae']:.4f}->{m['mae']:.4f} "
                  f"dir {m_old['direction_acc']:.1f}->{m['direction_acc']:.1f} "
                  f"cov {m_old['coverage90']:.1f}->{m['coverage90']:.1f}", flush=True)

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_until": al["dates"][-1].isoformat(),
        "seconds": round(time.time() - t0, 1),
        "rows": rows,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    CONFIG_JSON.write_text(json.dumps({"created_at": out["created_at"], "best": best},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
    write_report(out)
    print(f"\n{len(rows)} casos en {out['seconds']}s")
    return out


def write_report(out: dict) -> None:
    lines = [
        "# Mejora del modelo (antes y después)",
        "",
        f"Generado: {out['created_at']} · datos hasta {out['data_until']} · "
        f"{out['seconds']} s",
        "",
        "Validación caminante sobre 730 días (el modelo de cada día solo usa datos",
        "anteriores). Se comparan las variables anteriores con el conjunto nuevo S6",
        "(plazos largos del crudo, volatilidad del crudo, margen, hueco frente al",
        "coste, racha y vuelta a la media). Si S6 no mejora un caso, se queda el anterior.",
        "",
        "| Combustible | Plazo | Antes | Error antes | Dirección antes | Ahora | Error ahora | Dirección ahora | Banda 90 % | Cambio del error |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in out["rows"]:
        ch = r.get("delta_mae_pct")
        lines.append(
            f"| {FUELS.get(r['fuel'], r['fuel'])} | {r['horizon']} d | "
            f"{r['old_set']} | {r['old_mae']:.4f} € | {r['old_direction']:.1f} % | "
            f"{r['new_set']} ({r['new_refit']} d) | {r['new_mae']:.4f} € | "
            f"{r['new_direction']:.1f} % | {r['new_coverage']:.1f} % | "
            f"{ch:+.2f} % |" if ch is not None else "")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    run()
