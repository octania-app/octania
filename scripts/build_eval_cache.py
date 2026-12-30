"""Rellena la caché de validación caminante de todas las zonas y carburantes.

Uso:
    python -m scripts.build_eval_cache [--jobs 4] [--fuels g95e5,gasoleo-a]
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_var, "1")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import CCAA, FUELS, PROVINCES  # noqa: E402


def one(task) -> tuple:
    fuel, scope, ccaa, provincia = task
    from app import service, sources
    # Los hijos no descargan prensa: leen la copia precargada por el padre.
    sources.NEWS_MAX_AGE_H = 10 ** 9
    try:
        res = service.analyse(fuel, scope, provincia, ccaa=ccaa, force=False)
        return fuel, scope, ccaa or provincia or "nacional", True, None, len(res.get("points") or [])
    except Exception as exc:
        return fuel, scope, ccaa or provincia or "nacional", False, str(exc)[:160], 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fuels", default=",".join(FUELS))
    args = ap.parse_args()
    fuels = [f.strip() for f in args.fuels.split(",") if f.strip() in FUELS]
    zones: list[tuple[str, str | None, str | None]] = [("nacional", None, None)]
    zones += [("ccaa", slug, None) for slug in CCAA]
    zones += [("provincia", None, slug) for slug in PROVINCES]
    tasks = [(f, s, c, p) for f in fuels for (s, c, p) in zones]
    t0 = time.time()
    # Precarga en el proceso principal: los hijos leen los ficheros ya escritos
    # y no compiten por descargar o sobrescribir la misma caché.
    try:
        from app import sources
        sources.load_series("nacional", None)
        sources.load_current()
        sources.load_fred("DCOILBRENTEU")
        sources.load_fred("DEXUSEU")
        sources.load_news()
    except Exception as exc:
        print(f"  aviso precarga: {exc}", flush=True)
    print(f"· Validando {len(tasks)} combinaciones con {args.jobs} procesos...", flush=True)
    if args.jobs <= 1:
        it = map(one, tasks)
        pool = None
    else:
        pool = mp.Pool(processes=args.jobs)
        it = pool.imap_unordered(one, tasks)
    ok = bad = 0
    try:
        for i, (fuel, scope, zone, good, err, n) in enumerate(it, 1):
            if good:
                ok += 1
            else:
                bad += 1
                print(f"  fallo {fuel} {scope} {zone}: {err}", flush=True)
            if i % 24 == 0 or i == len(tasks):
                print(f"  {i}/{len(tasks)} · {time.time() - t0:.0f} s", flush=True)
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    from app import eval_cache
    print(f"· Listo: {ok} correctas, {bad} con fallo · caché {eval_cache.info()} · "
          f"{time.time() - t0:.0f} s", flush=True)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
