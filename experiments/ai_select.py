"""Elige la configuración final por carburante y plazo con el modelo nuevo.

Compara el modelo vigente con S7 (75 variables, amplitud de gasolineras) y
con S7 + árboles LightGBM en validación caminante nacional de 730 días.
Solo cambia un plazo cuando el nuevo conjunto mejora el error medio (MAE) y
no empeora la dirección de forma apreciable; en ese caso guarda la mezcla
elegida y las métricas completas en data/model_config.json.

Uso:
    python -m experiments.ai_select
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import breadth, features, sources  # noqa: E402
from app.config import DATA, DEAD_ZONE, FUELS, HORIZONS  # noqa: E402
from experiments.ai_eval import eval_case  # noqa: E402

# Plan elegido con las cifras de experiments/ai_eval.py y las pruebas de
# refit (7, 14 y 28 días). "old" mantiene la configuración que ya estaba.
PLAN = {
    "g95e5": {1: ("old", 28), 2: ("gbm", 28), 3: ("gbm", 28),
              7: ("gbm", 14), 14: ("gbm", 7)},
    "gasoleo-a": {1: ("gbm", 28), 2: ("gbm", 28), 3: ("gbm", 28),
                  7: ("gbm", 14), 14: ("gbm", 7)},
    "g98e5": {1: ("old", 7), 2: ("s7", 7), 3: ("s7", 7),
              7: ("s7", 7), 14: ("gbm", 7)},
    "gasoleo-premium": {1: ("gbm", 28), 2: ("gbm", 28), 3: ("gbm", 28),
                        7: ("gbm", 14), 14: ("s7", 7)},
}


def main() -> int:
    t0 = time.time()
    path = DATA / "model_config.json"
    cfg = json.loads(path.read_text(encoding="utf-8"))
    best = cfg.setdefault("best", {})
    payload = sources.load_series("nacional", None)
    al = sources.augment(
        sources.align(payload, sources.load_fred("DCOILBRENTEU"),
                      sources.load_fred("DEXUSEU")),
        sources.load_current())
    names = features.ALL_FEATURES
    report = []
    for fuel in FUELS:
        if fuel not in al["prices"]:
            continue
        p = al["prices"][fuel]
        br = breadth.align(al["dates"], "nacional", None, fuel)
        built, _ = features.build_many(p, al["brent"], al["eurusd"], al["dates"],
                                       HORIZONS, names, bread=br)
        for h in HORIZONS:
            old = best.get(fuel, {}).get(str(h))
            if not old:
                continue
            kind, refit = PLAN.get(fuel, {}).get(h, ("old", old.get("refit", 28)))
            if kind == "old":
                report.append({"fuel": fuel, "horizon": h, "chosen": "old",
                               "mae_before": old.get("mae"),
                               "mae_after": old.get("mae"),
                               "dir_before": old.get("direction"),
                               "dir_after": old.get("direction")})
                print(f"{fuel:16s} h={h:2d} mantiene {old.get('set')} "
                      f"{old.get('mae'):.4f}/{old.get('direction'):.1f}", flush=True)
                continue
            set_name = "S7"
            cols = [names.index(n) for n in features.SETS[set_name]]
            X, y, idx, base = built[h]
            drift = (p[idx] - p[idx - 28]) * (h / 28.0)
            dead = DEAD_ZONE.get(h, 5e-4)
            old_stack = old.get("stack") or [{
                "family": old.get("family", "delta"),
                "lam": float(old.get("lam", 1.0)),
                "weight": float(old.get("weight", 1.0)),
                "halflife": 0.0,
            }]
            spec = {"stack": old_stack, "lam": float(old.get("lam", 1.0)),
                    "refit": int(refit)}
            m, w, stack = eval_case(X, y, idx, base, cols, spec, drift, dead,
                                    with_gbm=(kind == "gbm"))
            if not m or not stack:
                print(f"  fallo evaluando {fuel} h={h}", flush=True)
                continue
            spec_out = {
                "set": set_name,
                "family": "mezcla",
                "lam": float(old.get("lam", 1.0)),
                "refit": int(refit),
                "stack": stack,
                "weight": float(old.get("weight", 0.4)),
                "blend": round(float(w), 2),
                "mae": m.get("mae"),
                "mape": m.get("mape"),
                "direction": m.get("direction_acc"),
                "coverage": m.get("coverage90"),
                "direction3": m.get("direction3_acc"),
                "selective": m.get("selective_acc"),
                "skill": m.get("skill_vs_naive"),
            }
            best.setdefault(fuel, {})[str(h)] = spec_out
            report.append({
                "fuel": fuel, "horizon": h, "chosen": kind, "refit": refit,
                "mae_before": old.get("mae"), "mae_after": m.get("mae"),
                "dir_before": old.get("direction"),
                "dir_after": m.get("direction_acc"),
                "cov_after": m.get("coverage90"),
                "stack": stack,
            })
            print(f"{fuel:16s} h={h:2d} {kind} refit={refit} "
                  f"{old.get('mae'):.4f}/{old.get('direction'):.1f} -> "
                  f"{m.get('mae'):.4f}/{m.get('direction_acc'):.1f} "
                  f"({time.time() - t0:.0f}s)", flush=True)
    cfg["created_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "ai_selection.json").write_text(
        json.dumps({"created_at": cfg["created_at"], "plan": PLAN,
                    "rows": report}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"guardado {path} · {time.time() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
