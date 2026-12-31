"""Descarga y cachea las fuentes de datos gratuitas.

- Precios oficiales (MITECO) agregados: puntomuerto.es/api (sin clave)
- Brent y EUR/USD: FRED (sin clave)
- Noticias: más de 35 medios con RSS abierto + 90 búsquedas de Google News (sin clave)
"""
from __future__ import annotations

import gzip
import json
import re
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .config import CACHE_HOURS, CCAA, DATA, FUELS, NEWS_MAX_AGE_H, PROVINCES

UA = {"User-Agent": "OctanIA/1.0 (proyecto personal, datos publicos MITECO)"}
# Algunos medios bloquean un agente de programa; para leer su RSS público usamos uno de navegador.
NEWS_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SERIE_URL = "https://puntomuerto.es/api/gasolineras/serie"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"

NEWS_QUERIES = [
    "precio gasolina España",
    "precio diésel España",
    "precio gasóleo España",
    "precio carburantes España",
    "carburantes precio hoy",
    "gasolineras precio carburante España",
    "gasolina 95 precio",
    "gasóleo A precio",
    "precio combustible España",
    "bajada gasolina",
    "subida gasolina",
    "bajada diésel",
    "subida diésel",
    "gasóleo profesional",
    "bonificación gasóleo profesional",
    "devolución gasóleo profesional",
    "impuesto hidrocarburos",
    "IVA gasolina",
    "impuesto carburantes España",
    "petróleo Brent precio",
    "precio barril Brent",
    "Brent petróleo hoy",
    "crudo Brent",
    "OPEP producción petróleo",
    "OPEP recortes producción",
    "petróleo demanda",
    "petróleo oferta",
    "precio petróleo España",
    "refinería petróleo España",
    "refino España",
    "huelga transporte",
    "huelga transporte carburantes",
    "huelga transportistas",
    "Repsol precios combustible",
    "Cepsa precios combustible",
    "Shell gasolinas España",
    "Ballenoil Plenoil precios",
    "gasolineras low cost",
    "gasóleo calefacción precio",
    "fuel oil precio",
    "Ormuz petróleo",
    "Rusia petróleo sanciones",
    "Ucrania petróleo",
    "Irán petróleo",
    "Israel petróleo",
    "Guerra Oriente Medio petróleo",
    "reservas petróleo EEUU",
    "inventarios petróleo",
    "margen refino",
    "precio gasolina Europa",
    "transportistas diésel",
    "camiones gasóleo precio",
    "gasolineras España subida",
    "gasolineras España bajada",
    "precio gasolina semana",
    "precio diésel semana",
    "gasolina encadena bajadas",
    "gasóleo baja céntimos",
    "petróleo sube barril",
    "petróleo baja barril",
    "Brent mínimo",
    "Brent máximo",
    "petróleo precio 2027",
    "gasolina 2027 precio",
    "diésel 2027 precio",
    "ayudas carburantes",
    "subvención carburantes",
    "BOE carburantes",
    "gasolina España sube",
    "gasolina España baja",
    "diésel España sube",
    "diésel España baja",
    "precio gasolina hoy España",
    "precio diésel hoy España",
    "gasóleo A España precio",
    "IVA carburantes 2027",
    "impuesto diésel España",
    "huelga gasolineras",
    "huelga transporte carretera España",
    "cierre refinería España",
    "Petronor",
    "Repsol refinería",
    "Cepsa refinería",
    "tensión estrecho Ormuz",
    "ataque buque Ormuz",
    "OPEP+ recortes",
    "gasóleo agrícola precio",
    "precio carburantes Cataluña",
    "precio carburantes Andalucía",
    "precio carburantes Galicia",
    "precio carburantes Comunidad Valenciana",
    "precio carburantes Madrid",
    "precio gasolina Canarias",
    "precio gasolina Baleares",
]

# Medios que publican RSS abierto (sin clave ni registro).
NEWS_FEEDS = [
    ("Expansión", "https://e00-expansion.uecdn.es/rss/economia.xml"),
    ("Expansión mercados", "https://e00-expansion.uecdn.es/rss/mercados.xml"),
    ("Expansión empresas", "https://e00-expansion.uecdn.es/rss/empresas.xml"),
    ("Cinco Días", "https://feeds.elpais.com/mrss-s/pages/ep/site/cincodias.elpais.com/portada"),
    ("El País", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/economia/portada"),
    ("Europa Press", "https://www.europapress.es/rss/rss.aspx?ch=0005"),
    ("Europa Press España", "https://www.europapress.es/rss/rss.aspx?ch=0016"),
    ("ABC", "https://www.abc.es/rss/feeds/abc_Economia.xml"),
    ("La Vanguardia", "https://www.lavanguardia.com/rss/economia.xml"),
    ("20minutos", "https://www.20minutos.es/rss/economia/"),
    ("El Confidencial", "https://www.elconfidencial.com/rss/economia.xml"),
    ("El Confidencial mercados", "https://www.elconfidencial.com/rss/mercados.xml"),
    ("elDiario.es", "https://www.eldiario.es/rss/economia/"),
    ("El Mundo", "https://www.elmundo.es/rss/economia.xml"),
    ("El Periódico", "https://www.elperiodico.com/es/rss/economia/rss.xml"),
    ("El Periódico de la Energía", "https://elperiodicodelaenergia.com/feed/"),
    ("Libre Mercado", "https://www.libremercado.com/rss/economia.xml"),
    ("BolsaMania", "https://www.bolsamania.com/rss/noticias.xml"),
    ("Investing", "https://es.investing.com/rss/news_11.rss"),
    ("Investing materias primas", "https://es.investing.com/rss/news_14.rss"),
    ("Investing economía", "https://es.investing.com/rss/news_25.rss"),
    ("Investing divisas", "https://es.investing.com/rss/news_1.rss"),
    ("Investing mercados", "https://es.investing.com/rss/news.rss"),
    ("OilPrice", "https://oilprice.com/rss/main"),
    ("Transporte3", "https://www.transporte3.com/feed"),
    ("Autobuses y autocares", "https://www.autobusesyautocares.com/feed"),
    ("Economía Digital", "https://www.economiadigital.es/feed/"),
    ("EsDiario", "https://www.esdiario.com/rss/economia.xml"),
    ("Forbes España", "https://forbes.es/feed/"),
    ("Mercado Motor", "https://www.motor.es/feed"),
    ("El Economista", "https://www.eleconomista.es/rss/rss-economia.php"),
    ("elEconomista mercados", "https://www.eleconomista.es/rss/rss-mercados.php"),
    ("La Razón", "https://www.larazon.es/rss/economia.xml"),
    ("Vozpópuli", "https://www.vozpopuli.com/feed"),
    ("Público", "https://www.publico.es/rss/economia"),
]

# Peso de cada medio en la señal: la prensa económica y de energía manda.
SOURCE_WEIGHT = {
    "Expansión": 1.25, "Expansión mercados": 1.25, "Expansión empresas": 1.15,
    "Cinco Días": 1.25, "El Periódico de la Energía": 1.3,
    "Investing": 1.15, "Investing materias primas": 1.2,
    "Investing economía": 1.1, "Investing divisas": 1.05,
    "Investing mercados": 1.1, "OilPrice": 1.2, "BolsaMania": 1.15,
    "El Confidencial mercados": 1.2, "Libre Mercado": 1.1,
    "Europa Press": 1.1, "Europa Press España": 1.05,
    "Transporte3": 1.15, "Autobuses y autocares": 1.1,
    "Economía Digital": 1.05, "Forbes España": 1.05, "EsDiario": 1.0,
}

# Titulares de otros países que no afectan al precio en España.
# (Ojo: "OilPrice" es en inglés y habla de crudo, no de países concretos.)
NEWS_BLOCK = (
    "perú", "peru", "méxico", "mexico", "lima", "bogotá", "colombia", "argentina",
    "chile", "brasil", "venezuela", "ecuador", "bolivia", "cuba", "california",
    "estados unidos hoy", "india", "filipinas", "nigeria", "sudáfrica",
    "vietnam", "viet nam", "petrolimex", "vnd", "puebla", "jalisco", "nuevo león",
    "nuevo leon", "panamá", "tacna", "magna", "e10ron95", "habana",
    "indonesia", "berita", "turquía", "turquia", "malasia", "tailandia",
    "pakistán", "pakistan", "bangladesh", "sri lanka", "kenia", "ghana",
    "marruecos", "argelia", "túnez", "tunez", "libia", "egipto",
    "caracas", "quito", "buenos aires", "montevideo", "asunción", "asunción",
    "santiago de chile", "ciudad de méxico", "guadalajara", "monterrey",
    "galón", "galon", "estados mexicanos", "18 estados", "32 estados",
)
# Medios extranjeros que publican en español pero hablan de su país, no de España.
NEWS_BLOCK_SOURCES = {
    "Vietnam.vn", "BeritaJejaring.co.id", "Dosya Haber", "WATmag",
    "El Financiero", "Bloomberg Línea", "Milenio", "El Universal",
    "Infobae", "La Nación", "Clarín", "El Tiempo",
    "La Tercera", "El Deber", "Primicias", "CriptoTendencia",
    "LaRepublica.co", "Invezz", "Banca y Negocios", "bntonline.com.br",
    "globaloilshock.com", "Bloomberglinea",
}


def _relevant(title: str) -> bool:
    low = title.lower()
    plain = _plain(title)
    return not any(b in low or b in plain for b in NEWS_BLOCK)


# ---------------------------------------------------------------- utilidades
def _get(url: str, timeout: int = 40, ua: str | None = None) -> bytes:
    """Descarga una URL. Usa curl con IPv4 si existe y, si no, urllib.

    Algunos servidores (FRED, por ejemplo) tardan o fallan por IPv6 desde
    según qué red. curl -4 resuelve el problema y además permite un límite de
    tiempo limpio. Si curl no está instalado (por ejemplo, en un contenedor
    mínimo), se usa urllib como siempre.
    """
    agent = ua or UA["User-Agent"]
    try:
        proc = subprocess.run(
            ["curl", "-4", "-fsSL", "--max-time", str(max(1, int(timeout))),
             "-A", agent, url],
            capture_output=True, timeout=timeout + 8,
        )
    except FileNotFoundError:
        proc = None
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Tiempo de espera agotado al descargar {url}") from exc
    if proc is not None:
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
        raise RuntimeError(f"curl devolvió el código {proc.returncode} para {url}")
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _fresh(path: Path, hours: float) -> bool:
    if not path.exists():
        return False
    return (time.time() - path.stat().st_mtime) < hours * 3600


# ------------------------------------------------------- serie de precios
def series_path(ambito: str, ambito_id: str | None) -> Path:
    name = "serie_nacional.json" if ambito == "nacional" else f"serie_{ambito}_{ambito_id}.json"
    return DATA / name


def load_series(ambito: str = "nacional", ambito_id: str | None = None, force: bool = False) -> dict:
    path = series_path(ambito, ambito_id)
    if force or not _fresh(path, CACHE_HOURS):
        params = {"ambito": ambito, "dias": 8000}
        if ambito in ("ccaa", "provincia"):
            params["ambitoId"] = ambito_id or ""
        url = f"{SERIE_URL}?{urllib.parse.urlencode(params)}"
        try:
            raw = _get(url)
            json.loads(raw)  # valida
            path.write_bytes(raw)
        except Exception:
            if not path.exists():
                raise RuntimeError("No se pudo descargar la serie de precios y no hay copia local.")
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------- FRED
def _fred_fresh(path: Path) -> bool:
    """¿La copia de FRED es reciente de verdad? (no basta con la fecha del archivo)."""
    if not _fresh(path, CACHE_HOURS):
        return False
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        return False
    for line in reversed(lines[1:]):
        parts = line.split(",")
        if len(parts) >= 2 and parts[1].strip() not in ("", ".", "NA"):
            try:
                last = date.fromisoformat(parts[0].strip())
            except ValueError:
                return False
            return (date.today() - last).days <= 7
    return False


def load_fred(series_id: str, force: bool = False) -> list[tuple[str, float]]:
    path = DATA / f"{series_id}.csv"
    if force or not _fred_fresh(path):
        try:
            path.write_bytes(_get(FRED_URL.format(series_id)))
        except Exception:
            if not path.exists():
                raise RuntimeError(f"No se pudo descargar {series_id}.")
    rows: list[tuple[str, float]] = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 2:
            continue
        d, v = parts[0].strip(), parts[1].strip()
        if not v or v in (".", "NA"):
            continue
        try:
            rows.append((d, float(v)))
        except ValueError:
            continue
    return rows


# --------------------------------------------------------- precio de hoy (MITECO)
MINISTRY_URL = "https://energia.serviciosmin.gob.es/ServiciosRESTCarburantes/PreciosCarburantes/EstacionesTerrestres/"
MINISTRY_KEYS = {
    "g95e5": "Precio Gasolina 95 E5",
    "g98e5": "Precio Gasolina 98 E5",
    "gasoleo-a": "Precio Gasoleo A",
    "gasoleo-premium": "Precio Gasoleo Premium",
}


def _num(txt: str) -> float | None:
    if not txt:
        return None
    try:
        return float(txt.replace(".", "").replace(",", "."))
    except ValueError:
        return None


_DUMP_LOCK = threading.Lock()
_NEWS_LOCK = threading.Lock()


def _dump_ok(raw) -> bool:
    """¿El volcado trae estaciones de verdad?"""
    return isinstance(raw, dict) and len(raw.get("ListaEESSPrecio") or []) > 100


def _dump_from_hist() -> dict | None:
    """Último histórico guardado, con el mismo formato que el volcado oficial."""
    from .station_model import HIST_DIR

    def num(v) -> str | None:
        return None if v is None else f"{float(v):.5f}".replace(".", ",")

    try:
        files = sorted(HIST_DIR.glob("*.json.gz"))
    except Exception:
        return None
    # Días antiguos del histórico no guardaban dirección ni municipio. Si al
    # día elegido le faltan, se completan con el histórico más reciente que
    # sí los tenga (así nunca se pierden en la web).
    addr: dict[str, dict] = {}
    newer = list(reversed(files))[:10]
    for path in newer:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                day = json.load(fh)
        except Exception:
            continue
        if not isinstance(day, dict) or len(day) < 100:
            continue
        for sid, d in day.items():
            if sid not in addr and any(d.get(k) for k in
                                       ("localidad", "direccion", "cp", "horario")):
                addr[sid] = d
    for path in reversed(files):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                day = json.load(fh)
        except Exception:
            continue
        if not isinstance(day, dict) or len(day) < 100:
            continue
        items = []
        for sid, d in day.items():
            extra = addr.get(sid) or {}
            def field(key: str) -> str:
                return (d.get(key) or extra.get(key) or "").strip()
            item = {
                "IDEESS": sid,
                "Rótulo": d.get("rotulo", ""),
                "Dirección": field("direccion"),
                "Municipio": field("localidad"),
                "C.P.": field("cp"),
                "IDProvincia": d.get("prov", ""),
                "IDCCAA": d.get("ccaa", ""),
                "Horario": field("horario"),
                "Latitud": num(d.get("lat")),
                "Longitud (WGS84)": num(d.get("lng")),
            }
            for code, label in MINISTRY_KEYS.items():
                v = (d.get("p") or {}).get(code)
                if v is not None:
                    item[label] = f"{float(v):.3f}".replace(".", ",")
            items.append(item)
        try:
            fecha = date.fromisoformat(path.name[:10]).strftime("%d/%m/%Y") + " 23:59:59"
        except Exception:
            fecha = path.name[:10]
        return {"Fecha": fecha, "ListaEESSPrecio": items, "ResultadoConsulta": "OK"}
    return None


def load_dump(force: bool = False) -> dict:
    """Volcado oficial completo: todas las estaciones con sus precios de hoy.

    Si el Ministerio devuelve una lista vacía o falla la red, se usa el último
    volcado bueno y, si no hay, el último histórico guardado. Así la web sigue
    funcionando con los precios conocidos.
    """
    path = DATA / "dump.json"
    if not force and _fresh(path, 2.0):
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if _dump_ok(cached):
                return cached
        except Exception:
            pass
    with _DUMP_LOCK:
        if not force and _fresh(path, 2.0):
            try:
                cached = json.loads(path.read_text(encoding="utf-8"))
                if _dump_ok(cached):
                    return cached
            except Exception:
                pass
        raw = None
        try:
            data = _get(MINISTRY_URL, timeout=30)
            parsed = json.loads(data)
            if _dump_ok(parsed):
                path.write_bytes(data)
                raw = parsed
        except Exception:
            raw = None
        if raw is None:
            # El REST del Ministerio no siempre es accesible desde fuera de
            # España (GitHub Actions, por ejemplo). El Geoportal publica la
            # misma hoja oficial horaria y sí responde.
            try:
                from . import geoportal
                parsed = geoportal.fetch_dump()
                if _dump_ok(parsed):
                    path.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                    raw = parsed
            except Exception:
                raw = None
        if raw is None:
            try:
                if path.exists():
                    old = json.loads(path.read_text(encoding="utf-8"))
                    if _dump_ok(old):
                        return old
            except Exception:
                pass
            raw = _dump_from_hist()
            if raw is None:
                raise RuntimeError("No se pudo descargar el listado de estaciones del Ministerio "
                                   "ni hay copia local.")
            try:
                path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
    return raw


def _dump_date(raw: dict) -> str:
    fecha_txt = raw.get("Fecha", "")
    try:
        return datetime.strptime(fecha_txt.split(" ")[0], "%d/%m/%Y").date().isoformat()
    except Exception:
        return date.today().isoformat()


def _current_ok(cur) -> bool:
    return bool(isinstance(cur, dict) and cur.get("disponible")
                and cur.get("estaciones", 0) > 0 and cur.get("national"))


def load_current(force: bool = False) -> dict:
    """Media de hoy por ámbito: España, cada comunidad y cada provincia."""
    path = DATA / "current.json"
    if not force and _fresh(path, 2.0):
        try:
            cur = json.loads(path.read_text(encoding="utf-8"))
            if _current_ok(cur):
                return cur
        except Exception:
            pass
    try:
        raw = load_dump(force=force)
    except Exception:
        if path.exists():
            try:
                cur = json.loads(path.read_text(encoding="utf-8"))
                if _current_ok(cur):
                    return cur
            except Exception:
                pass
        return {"disponible": False}

    sums: dict[str, float] = {k: 0.0 for k in MINISTRY_KEYS}
    counts: dict[str, int] = {k: 0 for k in MINISTRY_KEYS}
    zones: dict[str, dict[str, tuple[dict[str, float], dict[str, int]]]] = {
        "provinces": {}, "ccaa": {}}
    stations = 0
    for st in raw.get("ListaEESSPrecio", []):
        stations += 1
        ids = (("ccaa", (st.get("IDCCAA") or "").strip()),
               ("provinces", (st.get("IDProvincia") or "").strip()))
        for code, key in MINISTRY_KEYS.items():
            v = _num(st.get(key, ""))
            if not v or not (0.3 < v < 4.0):
                continue
            sums[code] += v
            counts[code] += 1
            for zone, zid in ids:
                if not zid:
                    continue
                acc_s, acc_c = zones[zone].setdefault(
                    zid, ({k: 0.0 for k in MINISTRY_KEYS}, {k: 0 for k in MINISTRY_KEYS}))
                acc_s[code] += v
                acc_c[code] += 1

    def means(zone: str, minimum: int) -> dict[str, dict[str, float]]:
        out = {}
        for zid, (acc_s, acc_c) in zones[zone].items():
            got = {k: round(acc_s[k] / acc_c[k], 4) for k in MINISTRY_KEYS if acc_c[k] >= minimum}
            if got:
                out[zid] = got
        return out

    out = {
        "disponible": True,
        "fecha": _dump_date(raw),
        "estaciones": stations,
        "national": {k: round(sums[k] / counts[k], 4) for k in sums if counts[k] > 50},
        "provinces": means("provinces", 5),
        "ccaa": means("ccaa", 5),
    }
    if _current_ok(out):
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


_STATIONS: dict = {"key": None, "rows": []}


def load_stations(force: bool = False) -> list[dict]:
    """Todas las gasolineras de España con sus precios de hoy (MITECO).

    Es dato público: nombre, dirección, municipio, coordenadas y precio de cada
    carburante. Se devuelve ya limpio, con números en vez de comas.
    """
    raw = load_dump(force=force)
    key = (raw.get("Fecha"), len(raw.get("ListaEESSPrecio", [])))
    if _STATIONS["key"] == key and _STATIONS["rows"] and not force:
        return _STATIONS["rows"]
    rows: list[dict] = []
    for st in raw.get("ListaEESSPrecio", []):
        prices = {}
        for code, label in MINISTRY_KEYS.items():
            v = _num(st.get(label, ""))
            if v and 0.3 < v < 4.0:
                prices[code] = round(v, 3)
        if not prices:
            continue
        lat = _num(st.get("Latitud", ""))
        lng = _num(st.get("Longitud (WGS84)", ""))
        # Algunas estaciones vienen con (0, 0) o sin coordenadas: no sirven
        # para el mapa ni para buscar gasolineras cercanas.
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            lat = lng = None
        rows.append({
            "id": (st.get("IDEESS") or "").strip(),
            "rotulo": (st.get("Rótulo") or "").strip(),
            "direccion": (st.get("Dirección") or "").strip(),
            "localidad": (st.get("Municipio") or "").strip(),
            "cp": (st.get("C.P.") or "").strip(),
            "provincia": (st.get("IDProvincia") or "").strip(),
            "ccaa": (st.get("IDCCAA") or "").strip(),
            "horario": (st.get("Horario") or "").strip(),
            "lat": lat,
            "lng": lng,
            "prices": prices,
        })
    _STATIONS["key"] = key
    _STATIONS["rows"] = rows
    return rows


EXT_PATH = DATA / "series_ext.json"


def _series_last_date() -> date | None:
    """Último día de la serie base descargada (nacional)."""
    try:
        payload = json.loads((DATA / "serie_nacional.json").read_text(encoding="utf-8"))
        puntos = payload["series"][0]["puntos"]
        return date.fromisoformat(puntos[-1]["dia"])
    except Exception:
        return None


def build_series_extension() -> dict | None:
    """Calcula la media diaria real por ámbito desde los volcados guardados.

    La serie histórica de puntomuerto.es puede quedarse atrasada unos días.
    Los volcados diarios del Ministerio (data/hist) sí se actualizan cada día.
    Aquí se calculan sus medias oficiales por España, comunidad y provincia
    para alargar la serie con datos reales, sin inventar una recta.
    """
    from .station_model import HIST_DIR  # import local: evita un ciclo

    last = _series_last_date()
    if last is None:
        return None
    files = []
    for p in sorted(HIST_DIR.glob("*.json.gz")):
        try:
            d = date.fromisoformat(p.name[:10])
        except ValueError:
            continue
        if d >= last:
            files.append((d, p))
    if not files:
        return None
    codes = list(MINISTRY_KEYS)
    dates: list[str] = []
    nat: dict[str, list] = {c: [] for c in codes}
    ccaa_out: dict[str, dict[str, list]] = {}
    prov_out: dict[str, dict[str, list]] = {}
    for d, path in files:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                day = json.load(fh)
        except Exception:
            continue
        sums_nat = {c: 0.0 for c in codes}
        cnt_nat = {c: 0 for c in codes}
        sums_z: dict[tuple[str, str], dict[str, float]] = {}
        cnt_z: dict[tuple[str, str], dict[str, int]] = {}
        for st in day.values():
            prov = str(st.get("prov") or "")
            cc = str(st.get("ccaa") or "")
            pr = st.get("p") or {}
            for c in codes:
                v = pr.get(c)
                if v is None:
                    continue
                sums_nat[c] += float(v)
                cnt_nat[c] += 1
                for kind, zid in (("ccaa", cc), ("prov", prov)):
                    if not zid:
                        continue
                    acc = sums_z.setdefault((kind, zid), {k: 0.0 for k in codes})
                    cnt = cnt_z.setdefault((kind, zid), {k: 0 for k in codes})
                    acc[c] += float(v)
                    cnt[c] += 1
        if not any(cnt_nat[c] > 0 for c in codes):
            continue
        dates.append(d.isoformat())
        for c in codes:
            nat[c].append(round(sums_nat[c] / cnt_nat[c], 4) if cnt_nat[c] > 0 else None)
        for (kind, zid), acc in sums_z.items():
            cnt = cnt_z[(kind, zid)]
            dest = (ccaa_out.setdefault(zid, {c: [] for c in codes}) if kind == "ccaa"
                    else prov_out.setdefault(zid, {c: [] for c in codes}))
            for _ in range(len(dest[codes[0]]), len(dates) - 1):
                for c in codes:
                    dest[c].append(None)
            for c in codes:
                minimum = 5 if kind == "ccaa" else 3
                dest[c].append(round(acc[c] / cnt[c], 4) if cnt[c] >= minimum else None)
        for dest in list(ccaa_out.values()) + list(prov_out.values()):
            if len(dest[codes[0]]) < len(dates):
                for c in codes:
                    dest[c].append(None)
    ext = {"dates": dates, "national": nat, "ccaa": ccaa_out, "provinces": prov_out}
    try:
        EXT_PATH.write_text(json.dumps(ext, ensure_ascii=False, separators=(",", ":")),
                            encoding="utf-8")
    except Exception:
        pass
    return ext


def extend_with_hist(al: dict, scope: str = "nacional", zona: str | None = None) -> dict:
    """Alarga la serie con las medias diarias reales guardadas en data/hist."""
    import numpy as np

    try:
        ext = json.loads(EXT_PATH.read_text(encoding="utf-8"))
        ext_dates = ext.get("dates") or []
    except Exception:
        return al
    if not ext_dates or not al.get("dates"):
        return al
    last = al["dates"][-1]
    take = [i for i, d in enumerate(ext_dates) if date.fromisoformat(d) > last]
    if not take:
        return al
    code_zone = None
    if scope == "ccaa" and zona in CCAA:
        code_zone = CCAA[zona][1]
    elif scope == "provincia" and zona in PROVINCES:
        code_zone = PROVINCES[zona][1]
    prices: dict[str, object] = {}
    for code, arr in al["prices"].items():
        series = None
        if scope == "nacional":
            series = (ext.get("national") or {}).get(code)
        elif scope == "ccaa":
            series = ((ext.get("ccaa") or {}).get(code_zone) or {}).get(code)
        elif scope == "provincia":
            series = ((ext.get("provinces") or {}).get(code_zone) or {}).get(code)
        new = list(arr)
        for i in take:
            v = series[i] if (series is not None and i < len(series)) else None
            if v is None:
                v = new[-1] if new else arr[-1]
            new.append(float(v))
        prices[code] = np.asarray(new, dtype=float)
    gap = len(take)
    b = np.concatenate([al["brent"], np.repeat(al["brent"][-1], gap)])
    e = np.concatenate([al["eurusd"], np.repeat(al["eurusd"][-1], gap)])
    return {
        "dates": al["dates"] + [date.fromisoformat(ext_dates[i]) for i in take],
        "prices": prices, "brent": b, "eurusd": e,
        "live_date": ext_dates[take[-1]],
    }


def augment(al: dict, current: dict, ine: str | None = None,
            ccaa: str | None = None) -> dict:
    """Extiende la serie hasta hoy usando la media oficial del día.

    Los días que faltan entre el último dato de la serie y hoy se rellenan con
    interpolación lineal entre ambos extremos conocidos.
    """
    import numpy as np

    if not current.get("disponible"):
        return al
    try:
        last = date.fromisoformat(current["fecha"])
    except Exception:
        return al
    if not al["dates"] or last <= al["dates"][-1]:
        return al

    gap = (last - al["dates"][-1]).days
    if gap > 45:  # demasiado hueco: no inventamos una recta
        return al
    new_dates = [al["dates"][-1] + timedelta(days=i) for i in range(1, gap + 1)]
    ratio = {}
    nat: dict = {}
    if ccaa:
        nat = (current.get("ccaa", {}) or {}).get(ccaa, {})
    if not nat and ine:
        nat = (current.get("provinces", {}) or {}).get(ine, {})
    if not nat:
        nat = current.get("national", {})
    for code, arr in al["prices"].items():
        if code in nat and arr[-1] > 0:
            ratio[code] = nat[code] / float(arr[-1])
        else:
            ratio[code] = 1.0

    prices = {}
    for code, arr in al["prices"].items():
        end = float(arr[-1]) * ratio[code]
        steps = np.linspace(float(arr[-1]), end, gap + 1)[1:]
        prices[code] = np.concatenate([arr, steps])
    b = np.concatenate([al["brent"], np.repeat(al["brent"][-1], gap)])
    e = np.concatenate([al["eurusd"], np.repeat(al["eurusd"][-1], gap)])
    return {"dates": al["dates"] + new_dates, "prices": prices, "brent": b, "eurusd": e,
            "live_date": current["fecha"]}


# ---------------------------------------------------------------- noticias
# Palabras en minúsculas y sin tildes: el texto se normaliza antes de mirar.
UP_WORDS = {
    "sube": 1.0, "suben": 1.0, "subio": 1.0, "subira": 1.0, "subiran": 1.0,
    "subida": 1.0, "subidas": 1.0, "subiendo": 1.0,
    "repunta": 1.0, "repuntan": 1.0, "repunte": 1.0, "alza": 1.0,
    "encarece": 1.2, "encarecen": 1.2, "encarecimiento": 1.2,
    "dispara": 1.2, "disparan": 1.2, "disparo": 1.2, "se dispara": 1.2,
    "rebota": 1.0, "rebotan": 1.0, "rebote": 1.0,
    "maximo": 0.7, "maximos": 0.7, "maxima": 0.7, "record": 0.7,
    "tension": 1.0, "tensiones": 1.0, "conflicto": 1.0, "conflictos": 1.0,
    "guerra": 1.2, "ataque": 1.2, "ataques": 1.2, "sanciones": 1.0,
    "embargo": 1.2, "huelga": 2.0, "huelgas": 2.0, "arancel": 0.8,
    "aranceles": 0.8, "escasez": 1.0, "supera": 0.8, "superan": 0.8,
    "superar": 0.8, "mas caro": 1.0, "mas cara": 1.0, "mas caros": 1.0,
    "mas caras": 1.0, "al alza": 1.0,
}
DOWN_WORDS = {
    "baja": 1.0, "bajan": 1.0, "bajara": 1.0, "bajada": 1.0,
    "bajadas": 1.0, "bajando": 1.0, "caida": 1.0, "caidas": 1.0,
    "cae": 1.0, "caen": 1.0, "cayo": 1.0, "caiga": 1.0, "caigan": 1.0,
    "desploma": 1.2, "desploman": 1.2, "desplome": 1.2, "desciende": 0.9,
    "descenso": 1.0, "abarata": 1.0, "abaratamiento": 1.0,
    "minimo": 0.7, "minimos": 0.7, "minima": 0.7,
    "pierde": 0.9, "pierden": 0.9, "perdidas": 0.9,
    "rebaja": 0.9, "rebajas": 0.9, "descuento": 0.9, "descuentos": 0.9,
    "tregua": 1.0, "alto el fuego": 1.2, "exceso de oferta": 1.2,
    "alivio": 0.8, "a la baja": 1.0, "mas barato": 1.0, "mas barata": 1.0,
    "mas baratos": 1.0, "mas baratas": 1.0,
    "aumenta la produccion": 1.0, "aumento de la produccion": 1.0,
}
EXTRA_TAGS = ["OPEP", "Brent", "Ucrania", "Irán", "Israel", "impuestos", "IVA"]

# Palabras que cambian el sentido de la siguiente palabra clave: "no subirá".
_NEGATORS = {
    "no", "ni", "sin", "tampoco", "nunca", "jamas", "evita", "evitar",
    "evitaria", "evitan", "frena", "frenara", "frenan", "impide", "impiden",
    "descarta", "descartan", "desmiente", "desmienten", "aleja", "lejos",
}
_CENTS_RE_MAG = re.compile(r"\b(\d{1,2}(?:[.,]\d)?)\s*centimos?\b")
_PCT_RE_MAG = re.compile(r"\b(\d{1,2}(?:[.,]\d)?)\s*%")


def _plain(text: str) -> str:
    """Texto en minúsculas, sin tildes, sin signos y con un solo espacio."""
    low = unicodedata.normalize("NFKD", (text or "").lower())
    low = "".join(ch for ch in low if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", low).strip()


def _plain_keep(text: str) -> str:
    """Como _plain pero conserva comas, puntos y cifras («6,05 céntimos»)."""
    low = unicodedata.normalize("NFKD", (text or "").lower())
    low = "".join(ch for ch in low if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", low).strip()


# Números escritos con letra que suelen salir en los titulares de carburantes.
_NUM_WORDS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "quince": 15, "veinte": 20,
}
_NUM_RE = "|".join(_NUM_WORDS)
_CENTS_ANY_RE = re.compile(
    r"\b(?:(\d{1,2}(?:[.,]\d{1,2})?)|(" + _NUM_RE + r"))\s*c[eé]ntimos?\b")


def _amounts_cents(text: str) -> list[float]:
    """Céntimos que cita un titular, con decimales y con números en letra.

    «subirá 6,05 céntimos» -> [6.05]; «pierde cinco céntimos» -> [5.0].
    Se lee sobre el texto con puntuación: _plain convierte «6,05» en «6 05»
    y se perdería el decimal.
    """
    low = _plain_keep(text)
    out: list[float] = []
    for m in _CENTS_ANY_RE.finditer(low):
        try:
            value = (float(m.group(1).replace(",", "."))
                     if m.group(1) else float(_NUM_WORDS[m.group(2)]))
        except (TypeError, ValueError, KeyError):
            continue
        if 0.0 < value <= 99.0:
            out.append(value)
    return out


# Palabras de cada carburante (ya sin tildes) y verbos de «se mantiene».
_GAS_WORDS = {"gasolina", "gasolinas"}
_DIE_WORDS = {"diesel", "gasoleo", "gasoleos", "gasoil"}
_KEEP_RE = re.compile(
    r"\b(mantiene|mantienen|mantendra|mantendran|mantener|conserva|conservan|"
    r"conservara|conservaran|prorroga|prorrogan|prorrogado|prorrogada|"
    r"prorrogadas|prorrogados|permanece|permanecera|permaneceran|sigue|siguen|"
    r"seguira|seguiran|extiende|se libra|libra|libran)\b")

# Países y monedas que no marcan el precio del surtidor español.
_FOREIGN = (
    "andorra", "rusia", "mexico", "argentina", "colombia", "chile", "peru",
    "brasil", "venezuela", "ecuador", "bolivia", "uruguay", "paraguay",
    "panama", "costa rica", "guatemala", "honduras", "el salvador",
    "nicaragua", "cuba", "republica dominicana", "estados unidos", "ee uu",
    "eeuu", "alemania", "francia", "italia", "portugal", "reino unido",
    "belgica", "paises bajos", "irlanda", "marruecos", "argelia", "tunez",
    "libia", "egipto", "nigeria", "india", "china", "japon", "australia",
    "canada", "turquia", "ucrania", "israel", "iran", "irak", "arabia",
    "grecia", "austria", "suiza", "polonia", "suecia", "noruega",
    "dinamarca", "finlandia", "chipre", "malta", "kenia", "sudafrica",
    "angola", "mozambique", "senegal", "taiwan", "corea", "filipinas",
    "vietnam", "indonesia", "malasia", "tailandia", "pakistan", "bangladesh",
)
_FOREIGN_RE = re.compile(r"\b(" + "|".join(_FOREIGN) + r")\b")
_SPAIN_RE = re.compile(
    r"\b(espana|espanol|espanola|espanoles|espanolas|madrid|barcelona|sevilla|"
    r"valencia|galicia|cataluna|andalucia|canarias|baleares|zaragoza|malaga|"
    r"bilbao|murcia|valladolid|alicante|granada|ceuta|melilla)\b")


def _is_foreign_fuel_news(title: str) -> bool:
    """¿El titular habla del precio de otro país y no de España?"""
    low = _plain(title)
    if _SPAIN_RE.search(low):
        return False
    return bool(_FOREIGN_RE.search(low))


def _split_clauses(text: str) -> list[str]:
    # Protege la coma decimal («6,05 céntimos») antes de partir por comas.
    safe = re.sub(r"(?<=\d),(?=\d)", "\u0001", text or "")
    return [c.replace("\u0001", ",").strip() for c in re.split(
        r"[.;,:]|\bpero\b|\by\b|\bmientras\b", safe) if c.strip()]


def _fuel_scope(title: str) -> tuple[list[str], set[str], str]:
    """Carburantes a los que se refiere un titular y cuáles no cambian.

    «La gasolina pierde cinco céntimos y el diésel conserva los 20» -> solo
    gasolina. «Gasolina y diésel: cuánto suben» -> los dos. Si el titular no
    nombra ninguno («los carburantes»), se aplica a los dos.
    """
    low = _plain(title)
    toks = set(low.split())
    has_g = bool(toks & _GAS_WORDS)
    has_d = bool(toks & _DIE_WORDS)
    if has_g and not has_d:
        groups = ["gasolina"]
    elif has_d and not has_g:
        groups = ["diesel"]
    else:
        groups = ["gasolina", "diesel"]
    kept: set[str] = set()
    for clause in _split_clauses(low):
        if not _KEEP_RE.search(clause):
            continue
        ct = set(clause.split())
        if ct & _GAS_WORDS:
            kept.add("gasolina")
        if ct & _DIE_WORDS:
            kept.add("diesel")
    return [g for g in groups if g not in kept], kept, low


def _cents_for(title: str, groups: list[str]) -> dict[str, float]:
    """Céntimos que el titular asigna a cada carburante."""
    out: dict[str, float] = {}
    for clause in _split_clauses(_plain_keep(title)):
        amts = _amounts_cents(clause)
        if not amts:
            continue
        ct = set(re.sub(r"[^a-z0-9 ]", " ", clause).split())
        val = min(amts)
        if ct & _GAS_WORDS:
            out.setdefault("gasolina", val)
        if ct & _DIE_WORDS:
            out.setdefault("diesel", val)
    allc = _amounts_cents(title)
    if allc:
        for g in groups:
            out.setdefault(g, min(allc))
    return out

ENERGY_WORDS = (
    "gasolina", "gasolinas", "diesel", "diésel", "gasoleo", "gasóleo",
    "carburante", "carburantes", "combustible", "combustibles", "gasolinera",
    "gasolineras", "petroleo", "petróleo", "crudo", "brent", "barril", "opep",
    "refineria", "refinería", "refino", "gasoil", "surtidor", "repostar",
    "fuel", "oil", "diesel", "gasoline", "crude", "barrel", "refinery",
)


def _focus(title: str) -> int:
    low = " " + title.lower() + " "
    return sum(1 for w in set(ENERGY_WORDS) if w in low)


UP_EN = {"rise": 1.0, "rises": 1.0, "surge": 1.2, "jump": 1.0, "climb": 0.8,
         "cut": 1.0, "sanctions": 1.0, "war": 1.2, "shortage": 1.0, "record": 0.6}
DOWN_EN = {"fall": 1.0, "falls": 1.0, "plunge": 1.2, "drop": 1.0, "slump": 1.0,
           "slide": 0.9, "glut": 1.2, "ceasefire": 1.2, "output increase": 1.0}


def _negated_before(low: str, start: int, window: int = 4) -> bool:
    """¿La palabra clave está negada por las palabras anteriores?"""
    before = low[max(0, start - 40):start].split()[-window:]
    return any(w in _NEGATORS for w in before)


def _score_side(low: str, words: dict[str, float], other: float) -> tuple[float, float]:
    """Suma un lado (alza o baja) y pasa a negativo lo que va negado."""
    total = 0.0
    negated = 0.0
    for key, weight in words.items():
        for m in re.finditer(r"(?<!\w)" + re.escape(key) + r"(?!\w)", low):
            if _negated_before(low, m.start()):
                negated += weight
            else:
                total += weight
    return total, negated


def _magnitude(text: str) -> float:
    """Cuánto pesa la cifra del titular: céntimos o por ciento."""
    bonus = 0.0
    for cents in _amounts_cents(text):
        bonus += min(0.8, cents / 20.0)
    for m in _PCT_RE_MAG.finditer(_plain_keep(text)):
        try:
            pct = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        bonus += min(0.5, pct / 10.0)
    return min(1.0, bonus)


def _score_text(text: str) -> tuple[float, list[str]]:
    """Dirección y fuerza de un titular: positivo empuja el precio, negativo lo baja.

    Tiene en cuenta las negaciones ("no subirá" resta al alza), las cifras
    ("baja 16 céntimos" pesa más que "baja") y las noticias condicionales.
    """
    low = " " + _plain(text) + " "
    up, up_neg = _score_side(low, UP_WORDS, 0.0)
    up_en, up_en_neg = _score_side(low, UP_EN, 0.0)
    down, down_neg = _score_side(low, DOWN_WORDS, 0.0)
    down_en, down_en_neg = _score_side(low, DOWN_EN, 0.0)
    up += up_en
    down += down_en
    # Lo negado resta a su lado y suma al contrario: "no subirá" pesa a la baja.
    up -= 0.7 * (up_neg + up_en_neg)
    down -= 0.7 * (down_neg + down_en_neg)
    up += 0.7 * (down_neg + down_en_neg)
    down += 0.7 * (up_neg + up_en_neg)
    # Una noticia condicional o en forma de pregunta mueve menos.
    if re.search(r"\b(podria|podrian|puede|pueden|posible|posiblemente|"
                 r"quizas|si los|si se|en caso de|es improbable|"
                 r"dificil que|se espera|se esperan|se preve|se pronostica|"
                 r"pronostica|anticipa|prevision|perspectivas)\b", low):
        up, down = up * 0.45, down * 0.45
    if "?" in (text or ""):
        up, down = up * 0.35, down * 0.35
    score = up - down
    if score != 0.0:
        score *= 1.0 + _magnitude(text)
        score = max(-2.5, min(2.5, score))
    # Casos con signo propio: menos reservas o más márgenes empujan al alza.
    if re.search(r"\breservas\b.*\b(bajan|caen|minimo|minimos)\b", low):
        score = max(score, 0.8)
    if re.search(r"\bmargenes\b.*\b(maximo|maximos|maxima)\b", low):
        score = max(score, 0.4)
    tags = [t for t in EXTRA_TAGS if t.lower() in low]
    return round(score, 3), tags


# Titulares que de verdad hablan de carburante en España (precio en surtidor).
_FUEL_WORDS = {
    "gasolina", "gasolinas", "diesel", "gasoleo", "gasoleos", "gasoil",
    "carburante", "carburantes", "combustible", "combustibles",
    "gasolinera", "gasolineras", "surtidor", "surtidores", "repostar",
    "repostaje", "gasoline", "fuel",
}
# Crudo y mercado internacional: importan, pero menos que el surtidor.
_OIL_WORDS = {
    "petroleo", "crudo", "crudos", "brent", "barril", "barriles", "opep",
    "wti", "refineria", "refinerias", "refino", "petrolero", "petroleros",
    "hidrocarburos", "crude", "oil", "barrel", "refinery", "opec",
}
_DEPOT_WORDS = {"deposito", "depositos", "llenar", "llena", "llenen"}


def _relevance(title: str) -> float:
    """Cuánto puede mover este titular al precio de España: 1, 0.6 o 0."""
    words = set(_plain(title).split())
    if words & _FUEL_WORDS:
        return 1.0
    if (words & _DEPOT_WORDS) and ({"llenar", "llena", "llenen"} & words):
        return 1.0
    if words & _OIL_WORDS:
        return 0.6
    return 0.0


_STOP = {
    "de", "del", "la", "el", "los", "las", "y", "o", "u", "en", "a",
    "al", "por", "para", "con", "sin", "un", "una", "unos", "unas",
    "que", "se", "su", "sus", "lo", "como", "mas", "pero", "es", "son",
    "hoy", "precio", "precios", "euros", "este", "esta", "entre", "desde",
    "hasta", "sobre", "tras", "segun", "cuando", "donde", "porque", "sus",
}


def _tokens(title: str) -> set[str]:
    """Palabras con sentido del titular, sin el medio que va al final."""
    clean = re.sub(r"\s+-\s+[^-]+$", "", title or "")
    return {w for w in _plain(clean).split() if len(w) > 2 and w not in _STOP}


def _similar(a: set[str], b: set[str]) -> bool:
    """¿Dos titulares cuentan la misma historia?"""
    if not a or not b:
        return False
    inter = len(a & b)
    return (inter / len(a | b) >= 0.45) or (inter / min(len(a), len(b)) >= 0.65)


def _norm_title(title: str) -> str:
    """Clave para no repetir el mismo titular en dos medios (sin tildes)."""
    import unicodedata

    low = unicodedata.normalize("NFKD", title.lower())
    low = "".join(ch for ch in low if not unicodedata.combining(ch))
    low = re.sub(r"[^a-z0-9ñ ]+", " ", low)
    return re.sub(r"\s+", " ", low).strip()[:90]


ATOM = "{http://www.w3.org/2005/Atom}"


def _when(text: str, now: datetime) -> datetime:
    text = (text or "").strip()
    if not text:
        return now
    try:
        when = parsedate_to_datetime(text)
    except Exception:
        try:
            when = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except Exception:
            return now
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def parse_feed(raw: bytes, name: str, now: datetime) -> list[dict]:
    """Titulares de un RSS o un Atom. Sirve para cualquier medio."""
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []
    out = []
    for it in list(root.iter("item")) + list(root.iter(f"{ATOM}entry")):
        title = (it.findtext("title") or it.findtext(f"{ATOM}title") or "").strip()
        title = re.sub(r"<[^>]+>", " ", title)
        title = re.sub(r"\s+", " ", title).strip()
        if not title:
            continue
        link = (it.findtext("link") or "").strip()
        if not link:
            el = it.find(f"{ATOM}link")
            link = (el.get("href") if el is not None else "") or ""
        pub = (it.findtext("pubDate") or it.findtext(f"{ATOM}published")
               or it.findtext(f"{ATOM}updated") or "")
        source = name
        if name == "Google News" and " - " in title:
            source = title.rsplit(" - ", 1)[-1][:60]
        out.append({"title": title[:220], "link": link.strip(),
                    "published_at": _when(pub, now).isoformat(), "source": source})
    return out


def _feed_urls() -> list[tuple[str, str]]:
    """RSS de cada medio más una búsqueda de Google News por cada tema."""
    urls = list(NEWS_FEEDS)
    for q in NEWS_QUERIES:
        urls.append(("Google News", "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": q + " when:7d", "hl": "es", "gl": "ES", "ceid": "ES:es"})))
    return urls


def news_fetched_at() -> str | None:
    """Hora real en que se descargaron los titulares guardados."""
    path = DATA / "news.json"
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(
        timespec="seconds")


def _fetch_news_items() -> list[dict]:
    """Descarga y limpia los titulares de todos los medios abiertos."""
    from concurrent.futures import ThreadPoolExecutor

    now = datetime.now(timezone.utc)
    urls = _feed_urls()

    def fetch(pair: tuple[str, str]) -> tuple[str, list[dict]]:
        name, url = pair
        try:
            return name, parse_feed(_get(url, timeout=15, ua=NEWS_UA), name, now)
        except Exception:
            return name, []

    raw: list[dict] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for _name, got in pool.map(fetch, urls):
            raw.extend(got)

    items: list[dict] = []
    seen: set[str] = set()
    for it in raw:
        title = it["title"]
        if it.get("source") in NEWS_BLOCK_SOURCES or not _relevant(title):
            continue
        key = _norm_title(title)
        if not key or key in seen:
            continue
        when = _when(it["published_at"], now)
        if now - when > timedelta(days=7):
            continue
        seen.add(key)
        score, tags = _score_text(title)
        it["published_at"] = when.isoformat()
        it["score"] = score
        it["tags"] = tags
        items.append(it)

    items.sort(key=lambda x: x["published_at"], reverse=True)
    return items[:3000]


def load_news(force: bool = False) -> list[dict]:
    """Junta titulares de todos los medios abiertos, sin repetir.

    Si la descarga falla o vuelve vacía, se conservan los titulares anteriores:
    una caída de red nunca deja la prensa en blanco.
    """
    path = DATA / "news.json"
    if not force and _fresh(path, NEWS_MAX_AGE_H):
        return json.loads(path.read_text(encoding="utf-8"))
    with _NEWS_LOCK:
        if not force and _fresh(path, NEWS_MAX_AGE_H):
            return json.loads(path.read_text(encoding="utf-8"))
        items = _fetch_news_items()
        if not items and path.exists():
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
                if old:
                    return old
            except Exception:
                pass
        path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        news_history_update(items)
        return items


# ------------------------------------------------ archivo diario de prensa
NEWS_HISTORY = DATA / "news_history.json"
_HISTORY_LOCK = threading.Lock()


def news_history_update(items: list[dict] | None = None) -> dict:
    """Guarda cada día el tono y el volumen de la prensa de carburante.

    Así el modelo aprende del histórico de noticias, no solo del día de hoy.
    Se queda con los últimos 400 días y no hace nada si no cambia.
    """
    if items is None:
        try:
            items = json.loads((DATA / "news.json").read_text(encoding="utf-8"))
        except Exception:
            items = []
    if not items:
        return {}
    with _HISTORY_LOCK:
        try:
            hist = json.loads(NEWS_HISTORY.read_text(encoding="utf-8"))
            if not isinstance(hist, dict):
                hist = {}
        except Exception:
            hist = {}
        old = json.dumps(hist, ensure_ascii=False, sort_keys=True)
        days: dict[str, list[tuple[float, float, str]]] = {}
        for it in items:
            title = it.get("title", "")
            rel = _relevance(title)
            if rel <= 0:
                continue
            try:
                when = datetime.fromisoformat(it.get("published_at", ""))
            except Exception:
                continue
            s = max(-1.0, min(1.0, float(it.get("score", 0.0)) / 1.5))
            days.setdefault(when.date().isoformat(), []).append(
                (rel, s, it.get("source", "") or ""))
        for day, rows in days.items():
            num = den = 0.0
            for rel, s, src in rows:
                w = rel * SOURCE_WEIGHT.get(src, 1.0)
                num += w * s
                den += w
            hist[day] = {
                "score": round(num / den if den else 0.0, 3),
                "n": len(rows),
                "up": sum(1 for _r, s, _src in rows if s > 0.05),
                "down": sum(1 for _r, s, _src in rows if s < -0.05),
                "sources": len({src for _r, _s, src in rows if src}),
            }
        try:
            cutoff = (datetime.now(timezone.utc).date() - timedelta(days=400)).isoformat()
            hist = {d: v for d, v in sorted(hist.items()) if d >= cutoff}
        except Exception:
            pass
        if json.dumps(hist, ensure_ascii=False, sort_keys=True) != old:
            NEWS_HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
        return hist


def news_history() -> dict:
    try:
        hist = json.loads(NEWS_HISTORY.read_text(encoding="utf-8"))
        return hist if isinstance(hist, dict) else {}
    except Exception:
        return {}


# ------------------------------------------------ agenda con fecha (prensa)
_MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
_MONTH_RE = "|".join(_MONTHS)
_EVENT_DAYS = 60


def _extract_dates(title: str, today: date) -> list[date]:
    """Fechas futuras que cita un titular (entre hoy y los próximos 60 días)."""
    low = _plain(title)
    found: set[date] = set()
    for m in re.finditer(rf"\b(\d{{1,2}}) de ({_MONTH_RE})(?: de (\d{{4}}))?\b", low):
        # "antes del 31 de diciembre" es un plazo, no el día del cambio.
        prefix = low[max(0, m.start() - 14):m.start()]
        if re.search(r"\b(antes del|antes de|hasta el|hasta)\s*$", prefix):
            continue
        day, month = int(m.group(1)), _MONTHS[m.group(2)]
        year = int(m.group(3)) if m.group(3) else today.year
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        if d < today and not m.group(3):
            try:
                d = date(year + 1, month, day)
            except ValueError:
                continue
        found.add(d)
    m = re.search(r"\bfin de ano\b", low)
    if m:
        prefix = low[max(0, m.start() - 14):m.start()]
        if not re.search(r"\b(antes del|antes de|hasta el|hasta)\s*$", prefix):
            d = date(today.year, 12, 31)
            if d < today:
                d = date(today.year + 1, 12, 31)
            found.add(d)
    m = re.search(r"\ben (\d+) (dia|dias|semana|semanas|mes|meses)\b", low)
    if m:
        step = {"dia": 1, "dias": 1, "semana": 7, "semanas": 7,
                "mes": 30, "meses": 30}[m.group(2)]
        found.add(today + timedelta(days=int(m.group(1)) * step))
    for name, number in _MONTHS.items():
        if re.search(rf"\b(?:en|para|este|durante|hasta) {name}\b", low):
            d = date(today.year, number, 1)
            if d < today:
                d = date(today.year + 1, number, 1)
            found.add(d)
    m = re.search(r"\ben (20\d\d)\b", low)
    if m and int(m.group(1)) > today.year:
        found.add(date(int(m.group(1)), 1, 1))
    limit = today + timedelta(days=_EVENT_DAYS)
    return sorted(d for d in found if today < d <= limit)


def _event_from_title(title: str, today: date) -> dict | None:
    """Convierte un titular con fecha en un cambio previsto para ese día.

    Usa la cifra anunciada («subirá 6,05 céntimos» -> 6,05 céntimos, no 1,8),
    separa gasolina y diésel cuando el titular lo hace y descarta noticias de
    otros países (Andorra, Rusia…).
    """
    rel = _relevance(title)
    if rel <= 0 or "?" in title:
        return None  # una pregunta o un titular sin fecha no es un cambio ya decidido
    low = " " + _plain(title) + " "
    fuel = rel >= 1.0
    if fuel and _is_foreign_fuel_news(title):
        return None  # precio de otro país: no mueve el surtidor español
    dates = _extract_dates(title, today)
    if not dates:
        return None
    # La fecha del cambio, no el mes del plazo: "en enero" -> 1 de enero.
    for d in dates:
        if d.day == 1:
            dates = [d] + [x for x in dates if x != d]
            break
    event_day = dates[0]
    conditional = bool(re.search(
        r"\b(podria|podrian|puede|pueden|posible|posiblemente|quizas|"
        r"si los|si se|en caso de|es improbable|dificil que|"
        r"se espera|se esperan|se preve|se pronostica|pronostica|"
        r"anticipa|prevision|perspectivas|previsiones)\b", low))
    cond = 0.5 if conditional else 1.0
    groups, kept, _ = _fuel_scope(title)
    if fuel and not groups:
        return None  # todo lo que dice el titular es que se mantiene la ayuda
    # "bajará la rebaja", "pierde cinco céntimos de ayuda", "recorta la rebaja":
    # la ayuda se reduce y el precio sube. Se cuenta como subida, nunca como rebaja.
    agota = bool(
        re.search(r"\b(termina|terminan|acaba|acaban|finaliza|finalizan|decae|"
                  r"decaen|se acaban|se termina|sin ayudas|sin descuentos|"
                  r"caduca|caducan|caducara|caducaran|expira|expiran|"
                  r"recorte|recorta|recortan|recortar|reduce|reducen|reduccion|"
                  r"pierde|pierden|perdida|suprime|suprimen|elimina|eliminan)\b"
                  r"[^.]{0,45}\b(rebaja|rebajas|ayuda|ayudas|bonificacion|"
                  r"bonificaciones|subvencion|descuento|descuentos)\b", low)
        or re.search(r"\b(rebaja|ayuda|bonificacion|subvencion|descuento)\b"
                     r"[^.]{0,35}\b(se reduce|se recorta|termina|acaba|finaliza|"
                     r"decae|se pierde|desaparece|tiene los dias contados)\b", low)
        or re.search(r"\b(subida|sube|suben|subira|subiran|encarece|encarecera|"
                     r"encareceran)\b[^.]{0,45}\b(rebaja|ayuda|bonificacion|"
                     r"subvencion|descuento)\b", low)
        or re.search(r"\b(baja|bajan|bajara|bajaran)\b[^.]{0,20}\b(rebaja|rebajas|"
                     r"ayuda|ayudas|bonificacion|subvencion|descuento|descuentos)\b", low))
    ayuda = re.search(
        r"\b(rebaja|rebajas|descuento|descuentos|ayuda|ayudas|"
        r"bonificacion|bonificaciones|subvencion|devolucion)\b", low)
    sube_words = re.search(
        r"\b(subida|sube|suben|subira|subiran|encarece|encarecera|"
        r"encareceran|mas cara|mas caro|mas caras|mas caros)\b", low)
    # "Se mantiene la rebaja", "seguirá teniendo una rebaja asegurada", "prórroga
    # de las ayudas": ya está en el precio de hoy; no es un cambio nuevo.
    continuation = re.search(
        r"\b(prorroga|prorrogan|prorrogado|prorrogada|prorrogadas|prorrogados|"
        r"mantiene|mantienen|mantendra|mantendran|mantener|conserva|conservan|"
        r"conservara|conservaran|sigue|siguen|seguira|seguiran|seguir|"
        r"permanece|permanecera|permaneceran|extiende|se libra|libra|libran|"
        r"asegurada|asegurado|aseguradas|asegurados|garantizada|garantizado)\b", low)
    # Un titular puede mezclar dos cosas: «la gasolina subirá 6,05 céntimos
    # y el diésel mantendrá su rebaja». La continuidad de una frase no anula
    # el cambio explícito de otra; solo bloquea si todo el titular es continuar.
    explicit_change = bool(sube_words) or bool(_CENTS_RE.search(low))
    if fuel and continuation and not agota and not explicit_change:
        return None
    cents_by = _cents_for(title, groups) if fuel else {}
    default = 0.005
    if fuel and (agota or ayuda):
        # Un cartel o un trámite de información no cambia el precio.
        if not agota and not sube_words and not cents_by and re.search(
                r"\b(cartel|carteles|rotulacion|etiqueta|etiquetas|informar|"
                r"informaran|informara|obligara|obligaran|revision)\b", low):
            return None
        if agota or (ayuda and sube_words):
            key, label, direction = "subida", "Sube al terminar una rebaja o ayuda", 1
            default = 0.005
        else:
            # Una rebaja nueva se anuncia con un verbo de cambio; un artículo que
            # solo describe "qué cambia" o el nivel de hoy no crea un recorte.
            if not re.search(
                    r"\b(aplicara|aplicaran|aplicar|tendra|tendran|tener|nueva|nuevo|"
                    r"entrara|entraran|entra en vigor|entran en vigor|reducira|"
                    r"reduciran|bajara|bajaran|rebajara|rebajaran|desde el|en vigor|"
                    r"anunciada|anuncia|aprueba|aprueban|aprobara|aprobaran)\b", low):
                return None
            key, label, direction = "rebaja", "Rebaja o ayuda en carburantes", -1
            default = 0.010
    elif fuel and re.search(r"\b(huelga|huelgas)\b", low):
        key, label, direction, default = (
            "huelga", "Huelga en el transporte", 1, 0.008)
    elif fuel and sube_words:
        key, label, direction = "subida", "Subida anunciada en carburantes", 1
        default = 0.005
    elif (not fuel) and " ormuz " in low and re.search(
            r"\b(apertura|reabre|reabierto|reabierta)\b", low):
        key, label, direction, default = (
            "ormuz", "Más suministro por Ormuz", -1, 0.008)
    elif (not fuel) and re.search(
            r"\b(ataque|ataques|guerra|conflicto|conflictos|sanciones|"
            r"embargo|tension|tensiones|ormuz)\b", low):
        key, label, direction, default = (
            "suministro", "Riesgo de suministro de crudo", 1, 0.006)
    elif (not fuel) and re.search(
            r"\b(tregua|alto el fuego|aumenta la produccion|"
            r"aumento de la produccion|exceso de oferta|apertura)\b", low) \
            and not re.search(
                r"\b(pese a|alerta de|sorpresas alcistas|al alza|sube|suben|"
                r"subira|subiran|repunta|tension|tensiones|guerra|conflicto)\b", low):
        # "exceso de oferta" con aviso de subida o de guerras no es bajada.
        key, label, direction, default = (
            "mas_oferta", "Más oferta de crudo", -1, 0.006)
    else:
        return None
    if not groups:
        groups = ["gasolina", "diesel"]
    by_fuel: dict[str, float] = {}
    explicit: dict[str, bool] = {}
    for g in groups:
        c = cents_by.get(g)
        if c:
            size = max(0.005, min(0.08, c / 100.0))
            explicit[g] = True
        else:
            size = default
            explicit[g] = False
        by_fuel[g] = round(direction * size * cond, 4)
    effect = max(by_fuel.values(), key=lambda v: abs(v)) if by_fuel else 0.0
    return {
        "key": key, "label": label, "date": event_day.isoformat(),
        "days": (event_day - today).days, "direction": direction,
        "effect": effect, "fuels": sorted(by_fuel), "by_fuel": by_fuel,
        "explicit_by_fuel": explicit, "kept": sorted(kept), "title": title,
    }

_CENTS_RE = re.compile(
    r"\b(pierde|pierden|baja|bajan|bajara|cae|caen|desploma|desciende|"
    r"sube|suben|subira|gana|ganan|encarece)\b"
    r"[^.]{0,30}?\b(\d{1,2}(?:[.,]\d{1,2})?)\s+centimos\b")
_DOWN_VERBS = {"pierde", "pierden", "baja", "bajan", "bajara", "cae", "caen",
               "desploma", "desciende"}


def _period_days(low: str) -> int:
    if re.search(r"\b(ultimo trimestre|ultimos tres meses)\b", low):
        return 90
    if re.search(r"\b(ultimo ano|ultimos 12 meses|en el ano|este ano)\b", low):
        return 365
    if re.search(r"\b(ultimo mes|ultimos 30 dias|en el mes|este mes|"
                 r"mensual|en un mes)\b", low):
        return 30
    if re.search(r"\b(ultima semana|esta semana|en una semana|"
                 r"ultimos 7 dias)\b", low):
        return 7
    return 30


def _news_rate(items: list[dict], now: datetime) -> float:
    """Ritmo diario (€/L por día) que cuenta la prensa: «pierde 16 céntimos al mes»."""
    rates: list[float] = []
    for it in items:
        title = it.get("title", "")
        if _relevance(title) < 1.0:
            continue
        try:
            when = datetime.fromisoformat(it.get("published_at", ""))
        except Exception:
            when = now
        if (now - when).total_seconds() > 168 * 3600:
            continue
        # Una subida o rebaja con fecha ya entra en la agenda: no se cuenta
        # además como ritmo mensual (sería contarla dos veces).
        if _extract_dates(title, now.date()):
            continue
        low = " " + _plain(title) + " "
        days = _period_days(low)
        for m in _CENTS_RE.finditer(" " + _plain_keep(title) + " "):
            verb = m.group(1)
            try:
                cents = float(m.group(2).replace(",", "."))
            except ValueError:
                continue
            sign = -1.0 if verb in _DOWN_VERBS else 1.0
            rate = sign * (cents / 100.0) / float(days)
            if 0.0001 <= abs(rate) <= 0.01:
                rates.append(rate)
    if not rates:
        return 0.0
    rates.sort()
    mid = (rates[len(rates) // 2] if len(rates) % 2
           else 0.5 * (rates[len(rates) // 2 - 1] + rates[len(rates) // 2]))
    return round(max(-0.005, min(0.005, mid)), 6)


_ENGINE_CACHE: dict = {}


def _build_events(items: list[dict], today: date) -> list[dict]:
    """Agenda agrupada por (clave, fecha), con un efecto por carburante."""
    events: dict[tuple[str, str], dict] = {}
    for it in items:
        ev = _event_from_title(it.get("title", ""), today)
        if not ev:
            continue
        k = (ev["key"], ev["date"])
        cur = events.get(k)
        if cur is None:
            cur = {"key": ev["key"], "label": ev["label"], "date": ev["date"],
                   "days": ev["days"], "direction": ev["direction"],
                   "title": ev["title"], "headlines": [],
                   "by_fuel": {}, "explicit_by_fuel": {}, "kept": set()}
            events[k] = cur
        cur["kept"].update(ev.get("kept") or ())
        for g, val in (ev.get("by_fuel") or {}).items():
            old = cur["by_fuel"].get(g)
            if old is None or abs(val) > abs(old):
                # Si otra crónica da una cifra mayor (p. ej. 6,05 céntimos), manda esa.
                cur["by_fuel"][g] = val
            cur["explicit_by_fuel"][g] = bool(
                cur["explicit_by_fuel"].get(g) or (ev.get("explicit_by_fuel") or {}).get(g))
        cur["headlines"].append({
            "title": it.get("title", ""), "link": it.get("link", ""),
            "source": it.get("source", ""),
        })
    out_events = []
    for ev in events.values():
        n = len(ev["headlines"])
        # Los medios económicos y de energía pesan algo más que un blog suelto,
        # pero una cifra anunciada (6,05 céntimos) no se multiplica por ecos.
        weighted = sum(min(1.3, SOURCE_WEIGHT.get(h.get("source", ""), 1.0))
                       for h in ev["headlines"])
        echo = min(1.5, 1 + 0.12 * max(0.0, weighted - 1.0))
        kept = ev.pop("kept")
        by: dict[str, float] = {}
        for g, val in ev["by_fuel"].items():
            if g in kept:
                continue
            mult = 1.0 if ev["explicit_by_fuel"].get(g) else echo
            by[g] = round(max(-0.08, min(0.08, val * mult)), 4)
        if not by:
            continue
        ev["by_fuel"] = by
        ev["fuels"] = sorted(by)
        ev["effect"] = max(by.values(), key=lambda v: abs(v))
        ev.pop("explicit_by_fuel", None)
        ev["n"] = n
        ev["sources"] = sorted({h["source"] for h in ev["headlines"]
                                if h.get("source")})
        out_events.append(ev)
    out_events.sort(key=lambda e: (e["date"], -abs(e["effect"])))
    return out_events


def _engine_events(items: list[dict], today: date) -> list[dict]:
    """Agenda ya calculada (sin la caché del motor para no depender de ella)."""
    return _build_events(items, today)


def _engine(items: list[dict], today: date) -> dict:
    """Señal, agenda y ritmo de la prensa. Se calcula una vez y se reutiliza."""
    if not items:
        return {
            "signal": {"score": 0.0, "n": 0, "up": 0, "down": 0, "energy": 0},
            "events": [], "rate": 0.0,
        }
    first = items[0]
    key = (today.isoformat(), len(items),
           str(first.get("published_at"))[:19], str(first.get("title"))[:32],
           str(items[-1].get("published_at"))[:19])
    hit = _ENGINE_CACHE.get(key)
    if hit is not None:
        return hit
    now = datetime.now(timezone.utc)
    energy = breaking = 0
    latest: datetime | None = None
    stories: list[dict] = []
    for it in items:
        title = it.get("title", "")
        hits_focus = _focus(title)
        if hits_focus > 0:
            energy += 1
        try:
            when = datetime.fromisoformat(it.get("published_at", ""))
        except Exception:
            when = now
        hours = max((now - when).total_seconds() / 3600.0, 0.0)
        if latest is None or when > latest:
            latest = when
        rel = _relevance(title)
        if rel <= 0:
            continue
        raw, _tags = _score_text(title)
        s = max(-1.0, min(1.0, raw / 1.5))
        if hits_focus > 0 and hours <= 2.0 and abs(raw) > 0:
            breaking += 1
        toks = _tokens(title)
        fresh = max(0.06, 0.5 ** (hours / 48.0))
        src = it.get("source", "") or ""
        src_w = SOURCE_WEIGHT.get(src, 1.0)
        story = next((st for st in stories if _similar(toks, st["tokens"])),
                     None)
        if story is None:
            stories.append({"tokens": set(toks),
                            "items": [(fresh, s, rel, src, src_w)]})
        else:
            story["items"].append((fresh, s, rel, src, src_w))
            story["tokens"] |= toks
    score_num = score_den = 0.0
    up = down = relevant = 0
    for st in stories:
        rows = st["items"]
        sw = sum(w * sws for w, _s, _rel, _src, sws in rows)
        if sw <= 0:
            continue
        s = sum(w * sws * s for w, s, _rel, _src, sws in rows) / sw
        rel = max(r for _w, _s, r, _src, _sws in rows)
        # Varios medios distintos que cuentan la misma historia pesan más.
        n_src = len({src for _w, _s, _r, src, _sws in rows if src})
        echo = 1.0 + 0.18 * min(5, max(0, n_src - 1))
        w_story = rel * (sw / len(rows)) * echo
        score_num += w_story * s
        score_den += w_story
        relevant += len(rows)
        if s > 0.05:
            up += len(rows)
        elif s < -0.05:
            down += len(rows)
    raw_score = score_num / score_den if score_den else 0.0

    out_events = _build_events(items, today)
    # Una rebaja que empieza el mismo día que una subida (p. ej. la ayuda que
    # se mantiene en enero mientras la gasolina sube 6 céntimos) no es un
    # cambio nuevo: no se resta a la subida.
    subida_days: dict[str, set[str]] = {}
    for e in out_events:
        if e["key"] == "subida" and e["effect"] > 0:
            subida_days.setdefault(e["date"], set()).update(e.get("fuels") or ())
    cleaned = []
    for e in out_events:
        if e["key"] == "rebaja" and e["date"] in subida_days:
            by = {g: v for g, v in (e.get("by_fuel") or {}).items()
                  if g not in subida_days[e["date"]]}
            if not by:
                continue
            e["by_fuel"] = by
            e["fuels"] = sorted(by)
            e["effect"] = max(by.values(), key=lambda v: abs(v))
        cleaned.append(e)
    out_events = cleaned

    newest_h = (round(max((now - latest).total_seconds() / 3600.0, 0.0), 2)
                if latest else None)
    out = {
        "signal": {
            "score": round(max(-1.0, min(1.0, raw_score)), 3),
            "n": len(items), "up": up, "down": down, "energy": energy,
            "breaking": breaking, "stories": len(stories),
            "relevant": relevant,
            "latest_at": latest.isoformat() if latest else None,
            "newest_hours": newest_h,
        },
        "events": out_events,
        "rate": _news_rate(items, now),
    }
    if len(_ENGINE_CACHE) > 24:
        _ENGINE_CACHE.clear()
    _ENGINE_CACHE[key] = out
    return out


def _fuel_group(fuel: str | None) -> str:
    """Grupo de carburante para la agenda: gasolina (95/98) o diésel."""
    f = (fuel or "").lower()
    if f.startswith("gasoleo") or f in ("diesel", "gasoleo-a", "gasoleo-premium"):
        return "diesel"
    return "gasolina"


def _events_for(events: list[dict], fuel: str | None) -> list[dict]:
    """Agenda vista para un carburante: solo sus cambios y con su efecto."""
    group = _fuel_group(fuel)
    out = []
    for e in events:
        by = e.get("by_fuel") or {}
        if by and group not in by:
            continue
        row = {k: v for k, v in e.items() if k != "by_fuel"}
        if by:
            row["effect"] = by[group]
        row["fuel_group"] = group
        out.append(row)
    return out


def news_outlook(items: list[dict], today: date | None = None,
                 fuel: str | None = None) -> dict:
    """Señal de prensa + agenda con fecha + ritmo que cuentan los medios."""
    day = today or datetime.now(timezone.utc).date()
    out = _engine(items, day)
    return {"signal": out["signal"], "events": _events_for(out["events"], fuel),
            "rate": out["rate"], "today": day.isoformat()}


def news_signal(items: list[dict]) -> dict:
    """Señal de noticias del día, en [-1, 1].

    Solo cuentan los titulares de carburante o crudo. Las noticias repetidas
    se agrupan en una sola historia y las condicionales o en pregunta pesan
    menos. Un periódico que habla de vivienda no mueve la gasolina.
    """
    if not items:
        return {"score": 0.0, "n": 0, "up": 0, "down": 0, "energy": 0}
    return _engine(items, datetime.now(timezone.utc).date())["signal"]


def news_adjustment(items: list[dict], today: date, horizon: int,
                    k_scale: float = 1.0, fuel: str | None = None) -> dict:
    """Cuánto mueve la prensa y la agenda la previsión de un plazo (€/L).

    Tres piezas, todas visibles:
      - tono: dirección de los titulares de carburante (crece con el plazo).
      - impulso: ritmo diario que cuentan los medios (céntimos al mes).
      - agenda: cambios con fecha (rebajas, impuestos, huelgas) que entran
        en vigor antes o el mismo día del objetivo. Se aplica la cifra
        anunciada y solo al carburante que le toca (gasolina o diésel).
    """
    out = _engine(items, today)
    days = int(horizon)
    target = today + timedelta(days=days)
    group = _fuel_group(fuel)
    narrative = (out["signal"]["score"] * 0.030 * (days / 14.0) ** 0.7
                 * float(k_scale))
    momentum = out["rate"] * 0.40 * days
    applied = []
    event_sum = 0.0
    for e in out["events"]:
        if not (today < date.fromisoformat(e["date"]) <= target):
            continue
        by = e.get("by_fuel") or {}
        if by and group not in by:
            continue
        applied.append(e)
        event_sum += float(by.get(group, e["effect"]) if by else e["effect"])
    event_adj = max(-0.08, min(0.08, event_sum))
    # El tono y el impulso son prudentes; un cambio con fecha y cifra publicada
    # (por ejemplo +6,05 céntimos por impuestos) entra con su tamaño real.
    cap = 0.006 + 0.0035 * days
    tone = max(-cap, min(cap, narrative + momentum))
    total = max(-0.08, min(0.08, tone + event_adj))
    return {
        "score": out["signal"]["score"],
        "narrative": round(narrative, 4),
        "momentum": round(momentum, 4),
        "events": round(event_adj, 4),
        "rate": round(out["rate"], 5),
        "total": round(total, 4),
        "applied": applied,
        "fuel_group": group,
    }


# ---------------------------------------------------------- alineación
def _series_map(payload: dict) -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list[tuple[str, float]]] = {}
    for s in payload.get("series", []):
        pts = [(p["dia"], float(p["valor"])) for p in s.get("puntos", []) if p.get("valor")]
        if pts:
            out[s["code"]] = pts
    return out


def _ffill(dates: list[date], pairs: list[tuple[str, float]], fallback: float | None = None):
    import numpy as np

    m = {d: v for d, v in pairs}
    out, last = [], (fallback if fallback is not None else (pairs[0][1] if pairs else 0.0))
    for d in dates:
        key = d.isoformat()
        if key in m:
            last = m[key]
        out.append(last)
    return np.asarray(out, dtype=float)


def align(payload: dict, brent: list[tuple[str, float]], eur: list[tuple[str, float]]) -> dict:
    import numpy as np

    sm = _series_map(payload)
    all_dates = sorted({d for pts in sm.values() for d, _ in pts})
    dates = [date.fromisoformat(d) for d in all_dates]
    prices = {}
    for code in FUELS:
        pairs = sm.get(code)
        if not pairs:
            continue
        arr = _ffill(dates, pairs)
        prices[code] = arr
    brent_arr = _ffill(dates, brent)
    eur_arr = _ffill(dates, eur)
    return {"dates": dates, "prices": prices, "brent": brent_arr, "eurusd": eur_arr}
