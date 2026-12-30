"""Compara el modelo actual con el conjunto nuevo S7 y con árboles (LightGBM).

Validación caminante sobre 730 días en la serie nacional de los cuatro
carburantes y los cinco plazos. El modelo de cada día solo usa días anteriores.
Guarda el resultado en data/ai_eval.json.

Uso:
    python -m experiments.ai_eval
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import breadth, features, model, sources  # noqa: E402
from app.config import DATA, DEAD_ZONE, FUELS, HORIZONS  # noqa: E402

OUT = DATA / "ai_eval.json"


def stack_specs(stack: list[dict], lam: float, with_gbm: bool = False) -> tuple[dict, dict]:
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
    if with_gbm:
        specs["gbm0"] = {"family": "gbm", "lam": 1.0, "halflife": 0.0}
        names["gbm0"] = {"family": "gbm", "halflife": 0.0}
    return specs, names


def eval_case(X, y, idx, base, cols, spec, drift, dead, with_gbm=False):
    specs, names = stack_specs(spec["stack"], float(spec.get("lam", 1.0)), with_gbm)
    extra = {n: drift for n, s in specs.items() if s["family"] == "deriva"}
    m, w, weights = model.evaluate_stack(
        specs, X[:, cols], y, idx, base, refit=int(spec.get("refit", 28)),
        extra=extra, dead=dead)
    if not m:
        return {}, w, []
    stack = []
    for name, wt in weights.items():
        if wt <= 0 or name not in names:
            continue
        row = dict(names[name])
        row["lam"] = float(spec.get("lam", 1.0))
        row["weight"] = float(wt)
        stack.append(row)
    if not stack:
        stack = [{"family": "delta", "lam": float(spec.get("lam", 1.0)),
                  "weight": 1.0, "halflife": 0.0}]
    return m, w, stack


def main():
    t0 = time.time()
    cfg = json.loads((DATA / "model_config.json").read_text(encoding="utf-8"))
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
        br = breadth.align(al["dates"], "nacional", None, fuel)
        built, x_now = features.build_many(p, al["brent"], al["eurusd"],
                                           al["dates"], HORIZONS, names, bread=br)
        for h in HORIZONS:
            old = best.get(fuel, {}).get(str(h))
            if not old:
                continue
            X, y, idx, base = built[h]
            if len(X) < 400:
                continue
            drift = (p[idx] - p[idx - 28]) * (h / 28.0)
            dead = DEAD_ZONE.get(h, 5e-4)
            old_set = old.get("set", "S6")
            old_spec = {"stack": old.get("stack") or [
                {"family": "delta", "lam": old.get("lam", 1.0),
                 "weight": 1.0, "halflife": 0.0}],
                "lam": float(old.get("lam", 1.0)),
                "refit": int(old.get("refit", 28))}
            old_cols = [names.index(n) for n in features.SETS[old_set]]
            s7_cols = [names.index(n) for n in features.SETS["S7"]]
            m_old, w_old, st_old = eval_case(X, y, idx, base, old_cols,
                                             old_spec, drift, dead)
            m_s7, w_s7, st_s7 = eval_case(X, y, idx, base, s7_cols,
                                          old_spec, drift, dead)
            m_gbm, w_gbm, st_gbm = eval_case(X, y, idx, base, s7_cols,
                                             old_spec, drift, dead, with_gbm=True)
            row = {
                "fuel": fuel, "horizon": h, "old_set": old_set,
                "old_mae": old.get("mae"), "old_dir": old.get("direction"),
                "s7": {"mae": m_s7.get("mae"), "dir": m_s7.get("direction_acc"),
                       "cov": m_s7.get("coverage90"), "blend": w_s7,
                       "stack": st_s7, "skill": m_s7.get("skill_vs_naive")},
                "gbm": {"mae": m_gbm.get("mae"), "dir": m_gbm.get("direction_acc"),
                        "cov": m_gbm.get("coverage90"), "blend": w_gbm,
                        "stack": st_gbm, "skill": m_gbm.get("skill_vs_naive")},
                "recheck_mae": m_old.get("mae"), "recheck_dir": m_old.get("direction_acc"),
            }
            rows.append(row)
            print(f"{fuel:16s} h={h:2d} actual {old.get('mae'):.4f}/{old.get('direction'):.1f} | "
                  f"S7 {row['s7']['mae']:.4f}/{row['s7']['dir']:.1f} | "
                  f"GBM {row['gbm']['mae']:.4f}/{row['gbm']['dir']:.1f} "
                  f"({time.time() - t0:.0f}s)", flush=True)
    out = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "data_until": al["dates"][-1].isoformat(),
           "seconds": round(time.time() - t0, 1), "rows": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", OUT, out["seconds"], "s")


if __name__ == "__main__":
    main()
