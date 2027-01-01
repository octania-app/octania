/* OctanIA · Modo empresa (transporte y flotas).
 *
 * Libreta local de flota: vehículos, repostajes, consumo real, ahorro frente
 * al mercado, informe de gasóleo profesional y alertas de precio.
 *
 * Los datos de empresa se guardan en el navegador del usuario (localStorage,
 * clave octania-empresa-v1). Si el usuario abre una cuenta opcional, se copian
 * también a su documento privado de Firestore (ver cuenta.js).
 * Para comparar precios usa la misma API que la app (/api/stations).
 */
(function () {
  "use strict";

  const STORE_KEY = "octania-empresa-v1";
  const FUELS = [
    { code: "gasoleo-a", label: "Diésel (gasóleo A)" },
    { code: "gasoleo-premium", label: "Diésel premium" },
    { code: "g95e5", label: "Gasolina 95" },
    { code: "g98e5", label: "Gasolina 98" },
  ];
  const KINDS = [
    { code: "camion", label: "Camión (7,5 t o más)", prof: true },
    { code: "camion_ligero", label: "Camión (menos de 7,5 t)", prof: false },
    { code: "autobus", label: "Autobús", prof: true },
    { code: "taxi", label: "Taxi", prof: true },
    { code: "furgoneta", label: "Furgoneta", prof: false },
    { code: "turismo", label: "Turismo", prof: false },
    { code: "sin_definir", label: "Sin definir", prof: false },
  ];
  const GASOLEO_EUR_PER_1000L = 49;
  const FLOTA_MAX = 50; // el plan Flota llega hasta 50 vehículos; no se bloquea, solo se avisa

  /* Tipo de devolución del gasóleo profesional (€ por 1.000 L) según la fecha del
     repostaje: 49 € con carácter general; 0 € del 22-03-2026 al 31-01-2027
     (RDL 7/2026, 18/2026, 25/2026 y 49/2026; en enero de 2027 hay además una
     ayuda directa de 0,05 €/L). Si cambia la ley, se actualiza esta tabla. */
  function gasoleoRate(dateIso) {
    const d = String(dateIso || "").slice(0, 10);
    if (d >= "2026-03-22" && d <= "2027-01-31") return 0;
    return GASOLEO_EUR_PER_1000L;
  }
  /* Tope de litros con derecho a devolución por vehículo y año. */
  function gasoleoCap(kind) { return kind === "taxi" ? 5000 : 50000; }

  /* ------------------------------------------------------ utilidades puras */
  function pad2(n) { return String(n).padStart(2, "0"); }

  function todayIso() {
    const d = new Date();
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
  }

  function validIsoDate(s) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(s || ""))) return false;
    const d = new Date(s + "T00:00:00Z");
    return !isNaN(d) && d.toISOString().slice(0, 10) === s;
  }

  function parseAnyDate(s) {
    const t = String(s == null ? "" : s).trim();
    let m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t);
    if (m) {
      const iso = m[1] + "-" + m[2] + "-" + m[3];
      return validIsoDate(iso) ? iso : null;
    }
    m = /^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/.exec(t);
    if (m) {
      const iso = m[3] + "-" + pad2(m[2]) + "-" + pad2(m[1]);
      return validIsoDate(iso) ? iso : null;
    }
    return null;
  }

  function dateEs(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
    return m ? m[3] + "/" + m[2] + "/" + m[1] : String(iso || "");
  }

  function toNumber(v) {
    if (typeof v === "number") return isFinite(v) ? v : NaN;
    if (v == null) return NaN;
    let s = String(v).trim().replace(/\s/g, "").replace(/€/g, "");
    if (!s) return NaN;
    if (s.includes(".") && s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
    else if (s.includes(",")) s = s.replace(",", ".");
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* Kilómetros: acepta "452300", "452.300" y "452.300,5". */
  function toKm(v) {
    if (typeof v === "number") return isFinite(v) ? v : NaN;
    let s = String(v == null ? "" : v).trim().replace(/\s/g, "");
    if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    return toNumber(s);
  }

  function round(v, d) {
    const p = Math.pow(10, d);
    return Math.round((Number(v) + Number.EPSILON) * p) / p;
  }

  function clampNum(n, lo, hi) {
    if (!isFinite(n)) return null;
    return Math.max(lo, Math.min(hi, n));
  }

  function nf(v, d) {
    if (v == null || !isFinite(v)) return "—";
    return Number(v).toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  function eur2(v) { return (v == null || !isFinite(v)) ? "—" : nf(v, 2) + " €"; }
  function eur3(v) { return (v == null || !isFinite(v)) ? "—" : nf(v, 3) + " €"; }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function uid(prefix) {
    return (prefix || "x") + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  }

  function normPlate(p) {
    return String(p == null ? "" : p).toUpperCase().replace(/[^A-Z0-9]/g, "");
  }

  function normHeader(s) {
    return String(s == null ? "" : s).normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  }

  function amountOf(r) {
    const a = Number(r && r.amount);
    if (a > 0) return a;
    return (Number(r && r.liters) || 0) * (Number(r && r.price) || 0);
  }

  /* ------------------------------------------------------------ CSV */
  function csvEscape(v) {
    const s = v == null ? "" : String(v);
    return /[";\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function toCsv(rows) {
    return "\uFEFF" + rows.map(function (r) { return r.map(csvEscape).join(";"); }).join("\r\n") + "\r\n";
  }

  /* Número para CSV en formato español, sin separador de miles. */
  function csvNum(v, d) {
    if (v == null || !isFinite(v)) return "";
    return Number(v).toFixed(d).replace(".", ",");
  }

  function parseCsv(text) {
    const clean = String(text == null ? "" : text).replace(/^\uFEFF/, "");
    const firstLine = clean.split(/\r?\n/).find(function (l) { return l.trim() !== ""; }) || "";
    const tabs = (firstLine.match(/\t/g) || []).length;
    const semis = (firstLine.match(/;/g) || []).length;
    const commas = (firstLine.match(/,/g) || []).length;
    const delim = tabs >= 2 ? "\t" : (semis >= commas ? ";" : ",");
    const rows = [];
    let row = [], field = "", inQ = false;
    for (let i = 0; i < clean.length; i++) {
      const ch = clean[i];
      if (inQ) {
        if (ch === '"') {
          if (clean[i + 1] === '"') { field += '"'; i++; } else { inQ = false; }
        } else { field += ch; }
      } else if (ch === '"') { inQ = true; }
      else if (ch === delim) { row.push(field); field = ""; }
      else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && clean[i + 1] === "\n") i++;
        row.push(field); field = "";
        rows.push(row); row = [];
      } else { field += ch; }
    }
    if (field.length || row.length) { row.push(field); rows.push(row); }
    return rows.filter(function (r) { return r.some(function (c) { return String(c).trim() !== ""; }); });
  }

  const CSV_ALIASES = {
    date: ["fecha", "date", "dia"],
    plate: ["matricula", "plate", "vehiculo"],
    liters: ["litros", "liters", "l", "litros_repostados"],
    price: ["precio", "precio_l", "precio_eur_l", "precio_por_litro", "precio_litro", "eur_l", "euros_litro", "precio_euro_litro"],
    amount: ["importe", "amount", "total", "coste"],
    km: ["km", "kilometros", "odometro", "kilometraje"],
    station: ["estacion", "gasolinera", "station"],
    full: ["lleno", "full", "completo", "deposito_lleno"],
    note: ["notas", "nota", "note", "observaciones"],
  };

  /* Devuelve {rows, errors}: filas de repostaje normalizadas y avisos. */
  function parseRefuelCsv(text) {
    const rows = [], errors = [];
    const table = parseCsv(text);
    if (!table.length) return { rows: rows, errors: ["El archivo está vacío."] };
    const header = table[0].map(normHeader);
    const col = {};
    Object.keys(CSV_ALIASES).forEach(function (k) {
      col[k] = header.findIndex(function (h) { return CSV_ALIASES[k].indexOf(h) >= 0; });
    });
    const missing = [];
    ["date", "plate", "liters"].forEach(function (k) { if (col[k] < 0) missing.push(k === "date" ? "fecha" : k === "plate" ? "matricula" : "litros"); });
    if (col.price < 0 && col.amount < 0) missing.push("precio (o importe)");
    if (missing.length) {
      errors.push("Falta en la cabecera: " + missing.join(", ") + ". La primera fila debe llevar los nombres de las columnas.");
      return { rows: rows, errors: errors };
    }
    for (let i = 1; i < table.length; i++) {
      const raw = table[i];
      const cell = function (k) { return (col[k] >= 0 && raw[col[k]] != null) ? String(raw[col[k]]).trim() : ""; };
      const lineNo = i + 1;
      const date = parseAnyDate(cell("date"));
      if (!date) { errors.push("Fila " + lineNo + ": fecha no válida («" + cell("date") + "»; usa dd/mm/aaaa o aaaa-mm-dd)."); continue; }
      const plate = cell("plate").slice(0, 20);
      if (!plate) { errors.push("Fila " + lineNo + ": falta la matrícula."); continue; }
      const liters = toNumber(cell("liters"));
      if (!(liters > 0)) { errors.push("Fila " + lineNo + ": los litros deben ser mayores que 0."); continue; }
      let price = toNumber(cell("price"));
      let amount = toNumber(cell("amount"));
      if (!(price > 0) && amount > 0) price = amount / liters;
      if (!(price > 0)) { errors.push("Fila " + lineNo + ": falta un precio por litro o un importe válido."); continue; }
      if (!(amount > 0)) amount = liters * price;
      let km = null;
      const kmTxt = cell("km");
      if (kmTxt !== "") {
        const k = toKm(kmTxt);
        if (!isFinite(k) || k < 0) { errors.push("Fila " + lineNo + ": los km no son válidos."); continue; }
        km = k;
      }
      const fullTxt = normHeader(cell("full"));
      const full = ["no", "false", "0", "parcial", "n"].indexOf(fullTxt) < 0;
      rows.push({
        date: date, plate: plate, liters: round(liters, 3), price: round(price, 4),
        amount: round(amount, 2), km: km == null ? null : round(km, 1),
        station: cell("station").slice(0, 90), full: full, note: cell("note").slice(0, 200), line: lineNo,
      });
    }
    return { rows: rows, errors: errors };
  }

  /* ------------------------------------------------------ consumo y ahorro */
  /* Consumo entre llenos: los repostajes parciales se acumulan hasta el
     siguiente lleno. Devuelve mapa por id de repostaje y totales. */
  function consumptionSegments(list) {
    const byId = {};
    let totalDist = 0, totalLiters = 0, totalCost = 0;
    const sorted = (list || []).filter(function (r) { return r && r.km != null && isFinite(r.km); })
      .slice().sort(function (a, b) { return (a.km - b.km) || String(a.date).localeCompare(String(b.date)); });
    let lastFull = null, pendLiters = 0, pendCost = 0;
    sorted.forEach(function (r) {
      const liters = Number(r.liters) || 0;
      const amount = amountOf(r);
      if (r.full === false) { pendLiters += liters; pendCost += amount; return; }
      if (lastFull && r.km > lastFull.km) {
        const litersSeg = pendLiters + liters, costSeg = pendCost + amount, dist = r.km - lastFull.km;
        if (litersSeg > 0 && dist > 0) {
          byId[r.id] = { l100: litersSeg * 100 / dist, dist: round(dist, 1), costPerKm: costSeg / dist };
          totalDist += dist; totalLiters += litersSeg; totalCost += costSeg;
        }
      }
      lastFull = r; pendLiters = 0; pendCost = 0;
    });
    return {
      byId: byId,
      l100: totalDist > 0 ? totalLiters * 100 / totalDist : null,
      totalDist: round(totalDist, 1),
      totalLiters: round(totalLiters, 2),
      costPerKm: totalDist > 0 ? totalCost / totalDist : null,
    };
  }

  function fleetConsumption(vehicles, refuels) {
    const ref = {}, veh = {};
    let totalDist = 0, totalLiters = 0, totalCost = 0;
    (vehicles || []).forEach(function (v) {
      const list = (refuels || []).filter(function (r) { return r.vehicle === v.id; });
      const segs = consumptionSegments(list);
      Object.keys(segs.byId).forEach(function (id) { ref[id] = segs.byId[id]; });
      veh[v.id] = {
        l100: segs.l100, totalDist: segs.totalDist, totalLiters: segs.totalLiters,
        costPerKm: segs.costPerKm, refuels: list.length,
      };
      totalDist += segs.totalDist;
      totalLiters += segs.totalLiters;
      if (segs.costPerKm != null && segs.totalDist > 0) totalCost += segs.costPerKm * segs.totalDist;
    });
    return {
      ref: ref, veh: veh,
      l100: totalDist > 0 ? totalLiters * 100 / totalDist : null,
      totalDist: round(totalDist, 1), totalLiters: round(totalLiters, 2),
      costPerKm: totalDist > 0 ? totalCost / totalDist : null,
    };
  }

  function savingCalc(input) {
    const o = input || {};
    const v = Math.max(0, toNumber(o.vehicles) || 0);
    const km = Math.max(0, toNumber(o.kmYear) || 0);
    const c = Math.max(0, toNumber(o.l100) || 0);
    const g = Math.max(0, toNumber(o.gap) || 0);
    const litersYear = v * km * c / 100;
    return {
      litersYear: litersYear,
      saveYear: litersYear * g,
      saveVehicleYear: km * c / 100 * g,
      saveMonth: litersYear * g / 12,
    };
  }

  function summarizeFleet(storeData, marketInfo) {
    const vehicles = (storeData && storeData.vehicles) || [];
    const refuels = (storeData && storeData.refuels) || [];
    const cons = fleetConsumption(vehicles, refuels);
    const fuelOf = {};
    vehicles.forEach(function (v) { fuelOf[v.id] = v.fuel; });
    let liters = 0, amount = 0, vsMin = 0, vsMean = 0, cmpCount = 0, cmpLiters = 0, cmpAmount = 0;
    refuels.forEach(function (r) {
      const l = Number(r.liters) || 0, a = amountOf(r);
      liters += l; amount += a;
      if (marketInfo && marketInfo.min != null && marketInfo.mean != null && fuelOf[r.vehicle] === marketInfo.fuel) {
        cmpCount += 1; cmpLiters += l; cmpAmount += a;
        const p = l > 0 ? a / l : 0;
        if (p > marketInfo.min) vsMin += (p - marketInfo.min) * l;
        if (p > marketInfo.mean) vsMean += (p - marketInfo.mean) * l;
      }
    });
    const targets = vehicles.map(function (v) { return v.target; }).filter(function (t) { return t != null && t > 0; });
    return {
      cons: cons,
      liters: round(liters, 2), amount: round(amount, 2),
      avgPrice: liters > 0 ? amount / liters : null,
      vsMin: cmpCount ? round(vsMin, 2) : null, vsMean: cmpCount ? round(vsMean, 2) : null,
      cmpCount: cmpCount, cmpLiters: round(cmpLiters, 2),
      cmpAvg: cmpLiters > 0 ? cmpAmount / cmpLiters : null,
      targetAvg: targets.length ? targets.reduce(function (a, b) { return a + b; }, 0) / targets.length : null,
      refuelCount: refuels.length, vehicleCount: vehicles.length,
    };
  }

  function gasoleoReport(storeData, year) {
    const vehicles = (storeData && storeData.vehicles) || [];
    const refuels = (storeData && storeData.refuels) || [];
    const y = String(year || "");
    const rows = vehicles.map(function (v) {
      const rs = refuels.filter(function (r) { return r.vehicle === v.id && (!y || String(r.date).slice(0, 4) === y); });
      const liters = rs.reduce(function (s, r) { return s + (Number(r.liters) || 0); }, 0);
      const amount = rs.reduce(function (s, r) { return s + amountOf(r); }, 0);
      const kms = rs.map(function (r) { return r.km; }).filter(function (k) { return k != null && isFinite(k); });
      const km = kms.length >= 2 ? Math.max.apply(null, kms) - Math.min.apply(null, kms) : null;
      const kind = KINDS.find(function (k) { return k.code === v.kind; }) || KINDS[KINDS.length - 1];
      // Devolución: por fecha de cada repostaje y con tope anual por vehículo.
      let devolucion = 0, capLeftByYear = {}, refundLiters = 0;
      if (kind.prof) {
        const cap = gasoleoCap(v.kind);
        rs.slice().sort(function (a, b) { return String(a.date).localeCompare(String(b.date)); }).forEach(function (r) {
          const ry = String(r.date).slice(0, 4);
          if (capLeftByYear[ry] == null) capLeftByYear[ry] = cap;
          const take = Math.max(0, Math.min(Number(r.liters) || 0, capLeftByYear[ry]));
          const rate = gasoleoRate(r.date);
          capLeftByYear[ry] -= take;
          if (rate > 0) refundLiters += take;
          devolucion += take * rate / 1000;
        });
      }
      return {
        id: v.id, name: v.name, plate: v.plate || "", kindLabel: kind.label, eligible: !!kind.prof,
        refuels: rs.length, liters: round(liters, 2), amount: round(amount, 2),
        km: km == null ? null : round(km, 0), kmNote: kms.length < 2 ? "Faltan dos lecturas de km" : "",
        refundLiters: round(refundLiters, 2), devolucion: round(devolucion, 2),
      };
    });
    const totals = rows.reduce(function (t, r) {
      t.liters += r.liters; t.amount += r.amount;
      if (r.eligible) t.eligibleLiters += r.liters;
      t.refundLiters += r.refundLiters; t.devolucion += r.devolucion;
      if (r.km) t.km += r.km;
      return t;
    }, { liters: 0, amount: 0, eligibleLiters: 0, refundLiters: 0, devolucion: 0, km: 0 });
    totals.liters = round(totals.liters, 2);
    totals.amount = round(totals.amount, 2);
    totals.eligibleLiters = round(totals.eligibleLiters, 2);
    totals.refundLiters = round(totals.refundLiters, 2);
    totals.devolucion = round(totals.devolucion, 2);
    totals.km = round(totals.km, 0);
    return {
      rows: rows, totals: totals,
      devolucion: totals.devolucion,
    };
  }

  /* ------------------------------------------------ datos guardados */
  function defaultStore() {
    return {
      version: 1,
      settings: { fuel: "gasoleo-a", province: "", company: "", year: String(new Date().getFullYear()) },
      vehicles: [], refuels: [], alerts: [],
    };
  }

  function str(v, max) { return String(v == null ? "" : v).slice(0, max || 200); }
  function num(v, def) {
    const n = typeof v === "number" ? v : parseFloat(String(v == null ? "" : v).replace(",", "."));
    return isFinite(n) ? n : def;
  }

  function sanitizeStore(raw) {
    const out = defaultStore();
    if (!raw || typeof raw !== "object") return out;
    const s = raw.settings || {};
    if (FUELS.some(function (f) { return f.code === s.fuel; })) out.settings.fuel = s.fuel;
    out.settings.province = str(s.province, 60);
    out.settings.company = str(s.company, 80);
    const sy = (s.year === "" || s.year === "todos") ? "" : String(s.year == null ? "" : s.year);
    if (sy === "" || /^\d{4}$/.test(sy)) out.settings.year = sy;
    const vids = {};
    (Array.isArray(raw.vehicles) ? raw.vehicles : []).forEach(function (v) {
      if (!v || typeof v !== "object") return;
      const id = str(v.id, 40) || uid("v");
      if (vids[id]) return;
      const kind = KINDS.some(function (k) { return k.code === v.kind; }) ? v.kind : "sin_definir";
      const fuel = FUELS.some(function (f) { return f.code === v.fuel; }) ? v.fuel : out.settings.fuel;
      const target = (v.target == null || v.target === "") ? null : clampNum(num(v.target, NaN), 0, 200);
      const tank = (v.tank == null || v.tank === "") ? null : clampNum(num(v.tank, NaN), 0, 5000);
      vids[id] = true;
      out.vehicles.push({
        id: id, name: str(v.name, 80) || "Vehículo", plate: str(v.plate, 20), kind: kind, fuel: fuel,
        target: target == null ? null : round(target, 1), tank: tank == null ? null : round(tank, 1),
      });
    });
    const rids = {};
    (Array.isArray(raw.refuels) ? raw.refuels : []).forEach(function (r) {
      if (!r || typeof r !== "object") return;
      const id = str(r.id, 40) || uid("r");
      if (rids[id]) return;
      const vehicle = vids[r.vehicle] ? r.vehicle : null;
      if (!vehicle) return;
      const date = parseAnyDate(r.date);
      if (!date) return;
      const liters = num(r.liters, NaN);
      if (!(liters > 0)) return;
      let amount = num(r.amount, NaN), price = num(r.price, NaN);
      if (!(price > 0) && amount > 0) price = amount / liters;
      if (!(price > 0)) return;
      if (!(amount > 0)) amount = liters * price;
      let km = (r.km == null || r.km === "") ? null : num(r.km, NaN);
      if (km != null && (!(km >= 0) || !isFinite(km))) km = null;
      rids[id] = true;
      out.refuels.push({
        id: id, vehicle: vehicle, date: date, liters: round(liters, 3), price: round(price, 4),
        amount: round(amount, 2), km: km == null ? null : round(km, 1),
        station: str(r.station, 90), full: r.full !== false, note: str(r.note, 200),
      });
    });
    const aids = {};
    (Array.isArray(raw.alerts) ? raw.alerts : []).forEach(function (a) {
      if (!a || typeof a !== "object") return;
      const id = str(a.id, 40) || uid("a");
      if (aids[id]) return;
      const stationId = str(a.stationId, 40);
      if (!stationId) return;
      const fuel = FUELS.some(function (f) { return f.code === a.fuel; }) ? a.fuel : out.settings.fuel;
      const threshold = num(a.threshold, NaN);
      if (!(threshold > 0)) return;
      aids[id] = true;
      out.alerts.push({
        id: id, stationId: stationId, name: str(a.name, 90), localidad: str(a.localidad, 60),
        fuel: fuel, province: str(a.province, 60), threshold: round(threshold, 4), created: str(a.created, 30),
      });
    });
    return out;
  }

  /* --------------------------------------------------- estado y guardado */
  let store = null;
  let scopes = null;
  let market = null;
  let marketLoading = false;
  let marketError = "";
  let marketSeq = 0;
  const marketCache = new Map();
  let alertState = {};
  let alertCheckedAt = null;
  let checkingAlerts = false;
  let notified = {};
  let showAllRefuels = false;
  let msgTimer = null;
  const saveHooks = [];

  function loadStore() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      return sanitizeStore(raw);
    } catch (e) { return defaultStore(); }
  }

  function saveStore() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(store));
      notifySaved();
      return true;
    } catch (e) {
      setMsg("No se pudo guardar en este navegador (almacenamiento lleno o bloqueado). Exporta una copia y libera espacio.", "err");
      return false;
    }
  }

  /* Avisa a quien escuche (la cuenta en la nube) de cada cambio guardado. */
  function notifySaved() {
    let snap = null;
    try { snap = JSON.parse(JSON.stringify(store || defaultStore())); } catch (e) { snap = null; }
    saveHooks.forEach(function (cb) { try { cb(snap); } catch (e) { /* un aviso roto no bloquea el guardado */ } });
  }

  function getStore() {
    return JSON.parse(JSON.stringify(store || defaultStore()));
  }

  /* Sustituye la libreta por una copia saneada (al cargar la cuenta en la nube). */
  function applyStore(raw) {
    store = sanitizeStore(raw);
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) { /* sin almacenamiento local */ }
    notified = {}; alertState = {}; alertCheckedAt = null;
    fillStaticOptions(); resetVehicleForm(); resetRefuelForm(); renderAll(); setCalcDefaults();
    return getStore();
  }

  /* Deja la libreta vacía en este navegador (al cerrar sesión). No avisa a la nube. */
  function clearStore() {
    store = defaultStore();
    notified = {}; alertState = {}; alertCheckedAt = null; marketCache.clear();
    try { localStorage.removeItem(STORE_KEY); } catch (e) {}
    fillStaticOptions(); resetVehicleForm(); resetRefuelForm(); renderAll(); setCalcDefaults();
  }

  /* Junta dos libretas sin duplicar vehículos, repostajes ni alertas (manda la primera). */
  function mergeStores(a, b) {
    const A = sanitizeStore(a), B = sanitizeStore(b);
    function union(key) {
      const out = [], seen = {};
      (A[key] || []).concat(B[key] || []).forEach(function (x) {
        if (x && x.id && !seen[x.id]) { seen[x.id] = true; out.push(x); }
      });
      return out;
    }
    return sanitizeStore({
      version: 1,
      settings: {
        fuel: A.settings.fuel || B.settings.fuel,
        province: A.settings.province || B.settings.province,
        company: A.settings.company || B.settings.company,
        year: A.settings.year || B.settings.year,
      },
      vehicles: union("vehicles"), refuels: union("refuels"), alerts: union("alerts"),
    });
  }

  function onSave(cb) {
    if (typeof cb === "function") saveHooks.push(cb);
  }

  function download(filename, text, mime) {
    try {
      const blob = new Blob([text], { type: mime || "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = filename;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
      return true;
    } catch (e) { return false; }
  }

  /* ------------------------------------------------- exportaciones CSV */
  function sortedRefuels(dir) {
    const list = (store && store.refuels ? store.refuels : []).slice();
    list.sort(function (a, b) {
      const byDate = String(a.date).localeCompare(String(b.date));
      const byKm = (a.km == null ? -1 : a.km) - (b.km == null ? -1 : b.km);
          let c = String(a.date).localeCompare(String(b.date));
      if (c === 0) c = (a.km == null ? -1 : a.km) - (b.km == null ? -1 : b.km);
      return dir < 0 ? -c : c;
    });
    return list;
  }

  function refuelsCsv(storeData) {
    const rows = [["matricula", "fecha", "litros", "precio", "km", "estacion", "lleno", "notas"]];
    const data = storeData || store;
    const list = (data.refuels || []).slice().sort(function (a, b) { return String(a.date).localeCompare(String(b.date)); });
    list.forEach(function (r) {
      const v = (data.vehicles || []).find(function (x) { return x.id === r.vehicle; });
      rows.push([
        v ? v.plate : "", dateEs(r.date), csvNum(r.liters, 2), csvNum(r.price, 3),
        r.km == null ? "" : String(r.km), r.station || "", r.full ? "sí" : "no", r.note || "",
      ]);
    });
    return toCsv(rows);
  }

  function vehiclesCsv(storeData) {
    const data = storeData || store;
    const rows = [["matricula", "vehiculo", "tipo", "combustible", "objetivo_l_100", "deposito_l"]];
    (data.vehicles || []).forEach(function (v) {
      const kind = KINDS.find(function (k) { return k.code === v.kind; }) || KINDS[KINDS.length - 1];
      const fuel = FUELS.find(function (f) { return f.code === v.fuel; });
      rows.push([v.plate || "", v.name || "", kind.label, fuel ? fuel.label : v.fuel, csvNum(v.target, 1), csvNum(v.tank, 1)]);
    });
    return toCsv(rows);
  }

  function alertsCsv(storeData) {
    const data = storeData || store;
    const rows = [["gasolinera", "municipio", "combustible", "umbral_eur_l", "provincia", "creada"]];
    (data.alerts || []).forEach(function (a) {
      const fuel = FUELS.find(function (f) { return f.code === a.fuel; });
      rows.push([a.name || "", a.localidad || "", fuel ? fuel.label : a.fuel, csvNum(a.threshold, 3), a.province || "", a.created || ""]);
    });
    return toCsv(rows);
  }

  function gasoleoCsv(report) {
    const rows = [["matricula", "vehiculo", "tipo", "puede_solicitarla", "repostajes", "litros", "importe", "km_anio"]];
    (report.rows || []).forEach(function (r) {
      rows.push([
        r.plate, r.name, r.kindLabel, r.eligible ? "sí" : "no", String(r.refuels),
        csvNum(r.liters, 2), csvNum(r.amount, 2), r.km == null ? "" : String(r.km),
      ]);
    });
    rows.push(["", "TOTAL", "", "", "", csvNum(report.totals.liters, 2), csvNum(report.totals.amount, 2), String(report.totals.km)]);
    return toCsv(rows);
  }

  /* ------------------------------------------------------------ interfaz */
  function $(id) { return document.getElementById(id); }
  function val(id) { const el = $(id); return el ? String(el.value || "").trim() : ""; }

  function setMsg(text, cls) {
    const el = $("empMsg");
    if (!el) return;
    el.textContent = text || "";
    el.className = "emp-msg" + (cls ? " " + cls : "");
    if (msgTimer) clearTimeout(msgTimer);
    if (text) msgTimer = setTimeout(function () { if (el.textContent === text) el.textContent = ""; }, 9000);
  }

  function selectTab(name) {
    document.querySelectorAll(".emp-tab").forEach(function (b) {
      b.setAttribute("aria-selected", String(b.getAttribute("data-emp-tab") === name));
    });
    document.querySelectorAll(".emp-panel").forEach(function (p) {
      p.hidden = p.getAttribute("data-emp-panel") !== name;
    });
  }

  function provinceName(slug) {
    const p = (scopes && Array.isArray(scopes.provinces)) ? scopes.provinces.find(function (x) { return x.slug === slug; }) : null;
    return p ? p.name : (slug || "—");
  }

  function fuelLabel(code) {
    const f = FUELS.find(function (x) { return x.code === code; });
    return f ? f.label : code;
  }

  function kindLabel(code) {
    const k = KINDS.find(function (x) { return x.code === code; });
    return k ? k.label : "Sin definir";
  }

  function fillSelect(el, options, value) {
    if (!el) return;
    el.innerHTML = options.map(function (o) { return `<option value="${esc(o.code)}">${esc(o.label)}</option>`; }).join("");
    if (value != null && options.some(function (o) { return o.code === value; })) el.value = value;
  }

  function fillStaticOptions() {
    const fuelOpts = FUELS.map(function (f) { return { code: f.code, label: f.label }; });
    fillSelect($("empFuel"), fuelOpts, store.settings.fuel);
    fillSelect($("empVFuel"), fuelOpts, store.settings.fuel);
    fillSelect($("empVKind"), KINDS.map(function (k) { return { code: k.code, label: k.label }; }), "sin_definir");
    const co = $("empCompany"); if (co) co.value = store.settings.company || "";
    const rd = $("empRDate"); if (rd) rd.value = todayIso();
  }

  function fillProvinces() {
    const sel = $("empProvince");
    if (!sel) return;
    const provs = (scopes && Array.isArray(scopes.provinces)) ? scopes.provinces.slice().sort(function (a, b) { return a.name.localeCompare(b.name, "es"); }) : [];
    sel.innerHTML = '<option value="">Sin comparar</option>' + provs.map(function (p) {
      return `<option value="${esc(p.slug)}">${esc(p.name)}</option>`;
    }).join("");
    let cur = store.settings.province || "";
    if (cur && !provs.some(function (p) { return p.slug === cur; })) {
      if (provs.length) { cur = ""; store.settings.province = ""; saveStore(); }
      else sel.innerHTML += `<option value="${esc(cur)}">${esc(cur)}</option>`;
    }
    sel.value = cur;
  }

  async function marketFor(fuel, province) {
    if (!fuel || !province) return null;
    const key = fuel + "|" + province;
    if (marketCache.has(key)) return marketCache.get(key);
    const q = new URLSearchParams({ fuel: fuel, scope: "provincia", provincia: province, horizon: "1" });
    const r = await fetch("/api/stations?" + q.toString());
    if (!r.ok) throw new Error("sin datos de precios");
    const d = await r.json();
    const stations = (d.stations || []).filter(function (s) { return s.price != null; }).map(function (s) {
      return {
        id: String(s.id), rotulo: s.rotulo || "Sin rótulo", localidad: s.localidad || "", direccion: s.direccion || "",
        price: Number(s.price), lat: s.lat, lng: s.lng,
      };
    });
    stations.sort(function (a, b) { return a.price - b.price; });
    const info = {
      fuel: fuel, province: province,
      mean: d.mean != null ? Number(d.mean) : null,
      min: d.min != null ? Number(d.min) : null,
      count: d.count || stations.length, updated: d.updated || null, stations: stations,
    };
    if (marketCache.size > 12) { const first = marketCache.keys().next().value; marketCache.delete(first); }
    marketCache.set(key, info);
    return info;
  }

  async function refreshMarket() {
    const seq = ++marketSeq;
    const fuel = store.settings.fuel, province = store.settings.province;
    if (!province) {
      market = null; marketError = ""; marketLoading = false;
      renderMarketLine(); fillAlertStations();
      return;
    }
    marketLoading = true; marketError = "";
    renderMarketLine();
    try {
      const m = await marketFor(fuel, province);
      if (seq !== marketSeq) return;
      market = m;
    } catch (e) {
      if (seq !== marketSeq) return;
      market = (market && market.fuel === fuel && market.province === province) ? market : null;
      marketError = "No se pudieron cargar los precios de esta provincia. Revisa la conexión e inténtalo otra vez.";
    }
    marketLoading = false;
    if (seq !== marketSeq) return;
    setCalcDefaults();
    renderMarketLine(); renderKpis(); renderVehSummary(); renderRefuels(); renderAlerts(); renderBanner();
    fillAlertStations();
  }

  function setCalcDefaults() {
    const s = summarizeFleet(store, market);
    const setIf = function (id, value) {
      const el = $(id);
      if (el && !el.dataset.touched && value != null && isFinite(value)) el.value = String(value).replace(".", ",");
    };
    setIf("empCalcVehicles", store.vehicles.length || 1);
    setIf("empCalcKm", 45000);
    setIf("empCalcL100", s.cons.l100 != null ? round(s.cons.l100, 1) : (s.targetAvg != null ? round(s.targetAvg, 1) : 30));
    const gap = (market && market.mean != null && market.min != null) ? Math.max(0, market.mean - market.min) : null;
    setIf("empCalcGap", gap != null ? round(gap, 3) : null);
  }

  function fillAlertStations() {
    const sel = $("empAStation"), add = $("empAAdd");
    if (!sel) return;
    const cur = sel.value;
    if (!market || !market.stations || !market.stations.length) {
      sel.innerHTML = '<option value="">Elige arriba una provincia para cargar gasolineras</option>';
      if (add) add.disabled = true;
      return;
    }
    sel.innerHTML = market.stations.map(function (s) {
      return `<option value="${esc(s.id)}" data-price="${esc(s.price)}">${esc(s.rotulo || "Sin rótulo")} · ${esc(s.localidad || "")} · ${nf(s.price, 3)} €/L</option>`;
    }).join("");
    if (market.stations.some(function (s) { return String(s.id) === String(cur); })) sel.value = cur;
    if (add) add.disabled = false;
  }

  async function loadScopes() {
    try {
      const r = await fetch("/api/scopes");
      if (!r.ok) throw new Error("sin zonas");
      scopes = await r.json();
    } catch (e) { scopes = null; }
    fillProvinces();
    await refreshMarket();
    await checkAlerts(false);
  }

  /* ------------------------------------------------------------ pintado */
  function renderMarketLine() {
    const el = $("empMarket");
    if (!el) return;
    if (!store.settings.province) {
      el.textContent = "Elige una provincia para comparar tus precios con la media y la gasolinera más barata de hoy.";
      return;
    }
    if (marketLoading) { el.textContent = "Cargando precios oficiales de " + provinceName(store.settings.province) + "…"; return; }
    if (marketError) { el.textContent = marketError; return; }
    if (!market) { el.textContent = "Sin precios para comparar."; return; }
    const cheap = market.stations && market.stations[0];
    el.innerHTML = "Precios oficiales de hoy en <b>" + esc(provinceName(market.province)) + "</b>: media <b>" + eur3(market.mean) + "/L</b> · más barata <b>" + eur3(market.min) + "/L</b>" +
      (cheap ? " (" + esc(cheap.rotulo) + " · " + esc(cheap.localidad) + ")" : "") +
      " · " + nf(market.count, 0) + " gasolineras · datos del " + esc(dateEs(String(market.updated || "").slice(0, 10))) + ".";
  }

  function renderKpis() {
    const host = $("empKpis");
    if (!host) return;
    const s = summarizeFleet(store, market);
    const kpi = function (label, value, note) {
      return '<div class="emp-kpi"><span>' + esc(label) + "</span><b>" + value + "</b><em>" + esc(note || "") + "</em></div>";
    };
    host.innerHTML = [
      kpi("Vehículos", nf(s.vehicleCount, 0), "en la libreta"),
      kpi("Repostajes", nf(s.refuelCount, 0), "registrados"),
      kpi("Litros", nf(s.liters, 0), "acumulados"),
      kpi("Gasto", eur2(s.amount), "importe total"),
      kpi("Precio medio", s.avgPrice != null ? eur3(s.avgPrice) + "/L" : "—", "lo que has pagado"),
      kpi("Consumo real", s.cons.l100 != null ? nf(s.cons.l100, 1) + " L/100" : "—", s.targetAvg != null ? "objetivo " + nf(s.targetAvg, 1) : "entre llenos con km"),
    ].join("");
    const hint = $("empSummaryHint");
    if (hint) {
      let txt = "Los cálculos de consumo y de ahorro son estimaciones para ayudarte a decidir; no sustituyen la contabilidad ni los documentos oficiales.";
      if (s.vsMin != null && market) {
        txt += " Con los precios de hoy en " + provinceName(market.province) + ", has pagado " + eur2(s.vsMin) + " de más frente a la gasolinera más barata en " + nf(s.cmpCount, 0) + " repostaje(s) comparado(s) (" + nf(s.cmpLiters, 0) + " L).";
      } else if (store.settings.province && market) {
        txt += " Aún no hay repostajes de este combustible para comparar.";
      } else {
        txt += " Elige una provincia arriba para comparar lo que pagas con el mercado.";
      }
      hint.textContent = txt;
    }
  }

  function renderVehSummary() {
    const tbody = $("empVehSummary");
    if (!tbody) return;
    const s = summarizeFleet(store, market);
    const cons = s.cons.veh || {};
    if (!store.vehicles.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="emp-empty">Añade vehículos en la pestaña «Flota» y sus repostajes para ver el consumo real.</td></tr>';
      return;
    }
    tbody.innerHTML = store.vehicles.map(function (v) {
      const c = cons[v.id] || {};
      const l100 = c.l100 != null ? nf(c.l100, 1) + " L" : "—";
      let obj = v.target != null ? nf(v.target, 1) + " L" : "—";
      if (c.l100 != null && v.target != null) {
        const d = c.l100 - v.target;
        obj += d > 0 ? ' <span class="emp-bad">(+' + nf(d, 1) + ")</span>" : ' <span class="emp-good">(' + nf(d, 1) + ")</span>";
      }
      const ckm = c.costPerKm != null ? eur3(c.costPerKm) : "—";
      return '<tr><td>' + esc(v.name) + (v.plate ? '<span class="addr">' + esc(v.plate) + "</span>" : "") + "</td><td>" + nf(c.refuels || 0, 0) + "</td><td>" + l100 + "</td><td>" + obj + "</td><td>" + ckm + "</td></tr>";
    }).join("");
  }

  function renderVehicles() {
    const tbody = $("empVehicles");
    if (!tbody) return;
    const s = summarizeFleet(store, market);
    if (!store.vehicles.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="emp-empty">Todavía no hay vehículos. Añade el primero con el formulario de arriba.</td></tr>';
      return;
    }
    tbody.innerHTML = store.vehicles.map(function (v) {
      const c = (s.cons.veh && s.cons.veh[v.id]) || {};
      return '<tr><td>' + esc(v.name) + (v.plate ? '<span class="addr">' + esc(v.plate) + "</span>" : "") + "</td>" +
        '<td class="emp-wrap">' + esc(kindLabel(v.kind)) + "</td>" +
        '<td class="emp-wrap">' + esc(fuelLabel(v.fuel)) + "</td>" +
        "<td>" + (v.target != null ? nf(v.target, 1) + " L/100" : "—") + "</td>" +
        "<td>" + nf(c.refuels || 0, 0) + "</td>" +
        '<td><button type="button" class="emp-mini" data-act="edit" data-id="' + esc(v.id) + '">Editar</button>' +
        '<button type="button" class="emp-mini danger" data-act="del" data-id="' + esc(v.id) + '">Borrar</button></td></tr>';
    }).join("");
  }

  function fillRefuelVehicles() {
    const sel = $("empRVehicle");
    if (!sel) return;
    const cur = sel.value;
    if (store.vehicles.length) {
      sel.innerHTML = store.vehicles.map(function (v) {
        return '<option value="' + esc(v.id) + '">' + esc(v.name) + (v.plate ? " · " + esc(v.plate) : "") + "</option>";
      }).join("");
      if (store.vehicles.some(function (v) { return v.id === cur; })) sel.value = cur;
    } else {
      sel.innerHTML = '<option value="">Añade un vehículo primero</option>';
    }
    const disabled = store.vehicles.length === 0;
    const submit = $("empRSubmit");
    if (submit) disabled ? submit.setAttribute("disabled", "disabled") : submit.removeAttribute("disabled");
    const hint = $("empRFormHint");
    if (hint) hint.textContent = disabled ? "Añade primero un vehículo en la pestaña «Flota». Después podrás apuntar sus repostajes." : "";
  }

  function renderRefuels() {
    const tbody = $("empRefuelRows");
    if (!tbody) return;
    const btn = $("empShowAll");
    const s = summarizeFleet(store, market);
    const all = store.refuels.slice().sort(function (a, b) {
      return String(b.date).localeCompare(String(a.date)) || String(b.id).localeCompare(String(a.id));
    });
    if (btn) {
      btn.hidden = all.length <= 100;
      btn.textContent = showAllRefuels ? "Ver solo los últimos 100" : "Ver todos (" + all.length + ")";
    }
    const list = showAllRefuels ? all : all.slice(0, 100);
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="emp-empty">Todavía no hay repostajes. Añade uno arriba o importa un CSV.</td></tr>';
      return;
    }
    const vehById = {};
    store.vehicles.forEach(function (v) { vehById[v.id] = v; });
    tbody.innerHTML = list.map(function (r) {
      const v = vehById[r.vehicle];
      const c = s.cons.ref[r.id];
      const price = r.liters > 0 ? amountOf(r) / r.liters : r.price;
      let cmp = '<span class="hint">—</span>';
      if (market && v && v.fuel === market.fuel && market.min != null) {
        const diff = price - market.min;
        if (Math.abs(diff) < 0.0005) cmp = '<span class="emp-good">En la más barata</span>';
        else if (diff > 0) cmp = '<span class="emp-bad">+' + nf(diff, 3) + " €/L · " + eur2(diff * r.liters) + " de más</span>";
        else cmp = '<span class="emp-good">' + nf(diff, 3) + " €/L · más barata que hoy</span>";
      } else if (market && v && v.fuel !== market.fuel) cmp = '<span class="hint">otro combustible</span>';
      const name = v ? v.name + (v.plate ? " · " + v.plate : "") : "—";
      return "<tr><td>" + dateEs(r.date) + "</td>" +
        '<td class="emp-wrap">' + esc(name) + "</td>" +
        "<td>" + nf(r.liters, 2) + "</td><td>" + nf(price, 3) + "</td><td>" + eur2(amountOf(r)) + "</td>" +
        "<td>" + (r.km != null ? nf(r.km, 0) : "—") + "</td>" +
        "<td>" + (c ? nf(c.l100, 1) : "—") + "</td>" +
        '<td class="emp-wrap">' + cmp + "</td>" +
        '<td class="emp-wrap">' + esc(r.station || "—") + (r.note ? '<span class="addr">' + esc(r.note) + "</span>" : "") + (r.full ? "" : '<span class="addr">parcial</span>') + "</td>" +
        '<td><button type="button" class="emp-mini" data-act="edit" data-id="' + esc(r.id) + '">Editar</button>' +
        '<button type="button" class="emp-mini danger" data-act="del" data-id="' + esc(r.id) + '">Borrar</button></td></tr>';
    }).join("");
  }

  function renderGasoleo() {
    const sel = $("empGasYear"), tbody = $("empGasRows"), note = $("empGasNote");
    if (!sel || !tbody) return;
    const curY = String(new Date().getFullYear());
    const years = new Set([curY]);
    if (/^\d{4}$/.test(store.settings.year || "")) years.add(store.settings.year);
    store.refuels.forEach(function (r) { if (/^\d{4}/.test(r.date)) years.add(r.date.slice(0, 4)); });
    const list = Array.from(years).sort().reverse();
    sel.innerHTML = list.map(function (y) { return '<option value="' + y + '">' + y + "</option>"; }).join("") + '<option value="">Todos los años</option>';
    const want = store.settings.year === "" ? "" : (list.indexOf(store.settings.year) >= 0 ? store.settings.year : curY);
    sel.value = want;
    const rep = gasoleoReport(store, want);
    if (!store.vehicles.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="emp-empty">Añade vehículos y repostajes para preparar el resumen de gasóleo profesional.</td></tr>';
    } else {
      const nRef = rep.rows.reduce(function (a, r) { return a + r.refuels; }, 0);
      tbody.innerHTML = rep.rows.map(function (r) {
        return "<tr><td>" + esc(r.name) + "</td><td>" + esc(r.plate || "—") + "</td>" +
          '<td class="emp-wrap">' + esc(r.kindLabel) + "</td>" +
          "<td>" + (r.eligible ? '<span class="emp-good">Sí</span>' : "No") + "</td>" +
          "<td>" + nf(r.refuels, 0) + "</td><td>" + nf(r.liters, 2) + "</td><td>" + eur2(r.amount) + "</td>" +
          "<td>" + (r.km != null ? nf(r.km, 0) : "—") + "</td></tr>";
      }).join("") +
        '<tr><td><b>Total</b></td><td></td><td></td><td></td><td><b>' + nf(nRef, 0) + "</b></td><td><b>" + nf(rep.totals.liters, 2) + "</b></td><td><b>" + eur2(rep.totals.amount) + "</b></td><td><b>" + nf(rep.totals.km, 0) + "</b></td></tr>";
    }
    if (note) {
      note.innerHTML = "<p><b>Devolución estimada del gasóleo profesional: " + eur2(rep.devolucion) + "</b> (tipo general de 49 € por cada 1.000 L, con tope de 50.000 L por vehículo y año y 5.000 L en taxis; " + nf(rep.totals.eligibleLiters, 0) + " L de vehículos que pueden solicitarla).</p>" +
        (rep.totals.eligibleLiters > rep.totals.refundLiters
          ? '<p class="emp-notes">Una parte de esos litros no genera devolución con el tipo vigente: del 22-03-2026 al 31-01-2027 la devolución es de 0 € por ley (en enero de 2027 hay una ayuda directa de 0,05 €/L). Se aplica el tipo según la fecha de cada repostaje.</p>'
          : '') +
        '<p class="emp-notes">Pueden solicitarla los camiones de 7,5 t o más, los autobuses y los taxis con autorización de transporte. La empresa debe estar inscrita en el censo de la AEAT y presentar la declaración anual de kilómetros. Este resumen es un apoyo para tu gestoría: no es una declaración oficial ni asesoramiento fiscal. ' +
        '<a href="https://sede.agenciatributaria.gob.es/Sede/impuestos-especiales-medioambientales/devoluciones-gasoleo-profesional/procedimiento-devolucion.html" target="_blank" rel="noopener">Procedimiento oficial (AEAT) ↗</a></p>';
    }
  }

  function renderAlerts() {
    const host = $("empAlertList");
    if (!host) return;
    const status = $("empAlertStatus");
    if (status) {
      status.textContent = alertCheckedAt
        ? "Comprobado a las " + alertCheckedAt.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }) + " con los precios oficiales de hoy."
        : "Las alertas se comprueban con los precios oficiales de hoy al abrirlos o al pulsar «Comprobar ahora».";
    }
    if (!store.alerts.length) {
      host.innerHTML = '<li class="emp-empty">No tienes alertas. Elige una gasolinera arriba, escribe tu umbral y pulsa «Añadir alerta».</li>';
      return;
    }
    host.innerHTML = store.alerts.map(function (a) {
      const st = alertState[a.id];
      let badge = '<span class="emp-badge">Sin comprobar</span>';
      let priceTxt = "";
      if (st) {
        if (st.missing) badge = '<span class="emp-badge">Sin dato</span>';
        else {
          priceTxt = " · precio de hoy " + eur3(st.price) + "/L";
          badge = st.triggered ? '<span class="emp-badge on">Por debajo del umbral</span>' : '<span class="emp-badge off">Por encima</span>';
        }
      }
      return "<li><span><b>" + esc(a.name || "Gasolinera") + "</b>" + (a.localidad ? " · " + esc(a.localidad) : "") +
        " · " + esc(fuelLabel(a.fuel)) + " · aviso por debajo de " + eur3(a.threshold) + "/L" + priceTxt + " " + badge + "</span>" +
        '<button type="button" class="emp-mini danger" data-act="del-alert" data-id="' + esc(a.id) + '">Quitar</button></li>';
    }).join("");
  }

  function renderBanner() {
    const box = $("empAlert"), txt = $("empAlertText");
    if (!box || !txt) return;
    const hits = [];
    store.alerts.forEach(function (a) {
      const st = alertState[a.id];
      if (st && !st.missing && st.triggered) hits.push({ a: a, price: st.price });
    });
    if (!hits.length) { box.hidden = true; txt.innerHTML = ""; return; }
    txt.innerHTML = "Precio por debajo de tu umbral: " + hits.map(function (h) {
      return "<b>" + esc(h.a.name || "Gasolinera") + "</b>" + (h.a.localidad ? " (" + esc(h.a.localidad) + ")" : "") + " a " + eur3(h.price) + " €/L";
    }).join(" · ");
    box.hidden = false;
  }

  function renderNotify() {
    const btn = $("empNotifyBtn"), hint = $("empNotifyHint");
    if (!btn || !hint) return;
    if (typeof Notification === "undefined") {
      btn.hidden = true;
      hint.textContent = "Este navegador no permite avisos del sistema. Las alertas se ven al abrir la app.";
      return;
    }
    if (Notification.permission === "granted") {
      btn.hidden = true;
      hint.textContent = "Avisos del navegador activados: te avisamos al comprobar una alerta por debajo del umbral.";
    } else if (Notification.permission === "denied") {
      btn.hidden = true;
      hint.textContent = "Has bloqueado los avisos del navegador. Puedes volver a permitirlos en los ajustes del sitio.";
    } else {
      btn.hidden = false;
      hint.textContent = "Puedes activar un aviso del navegador cuando una gasolinera vigilada baje de tu umbral.";
    }
  }

  function renderAll() {
    renderKpis(); renderVehSummary(); renderVehicles(); fillRefuelVehicles(); renderRefuels();
    renderGasoleo(); renderAlerts(); renderBanner(); renderNotify(); renderMarketLine();
  }

  /* ------------------------------------------------------------ alertas */
  async function checkAlerts(notify) {
    if (checkingAlerts) return;
    checkingAlerts = true;
    const st = {};
    try {
      if (!store.alerts.length) {
        alertState = {}; alertCheckedAt = new Date();
      } else {
        const groups = new Map();
        store.alerts.forEach(function (a) {
          const k = a.fuel + "|" + a.province;
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(a);
        });
        for (const list of groups.values()) {
          let m = null;
          try { m = await marketFor(list[0].fuel, list[0].province); } catch (e) { m = null; }
          list.forEach(function (a) {
            if (!m) { st[a.id] = { missing: true, price: null, triggered: false }; return; }
            const s = (m.stations || []).find(function (x) { return x.id === String(a.stationId); });
            if (!s) { st[a.id] = { missing: true, price: null, triggered: false }; return; }
            const price = s.price;
            const triggered = price <= a.threshold + 1e-9;
            st[a.id] = { missing: false, price: price, triggered: triggered, name: s.rotulo, localidad: s.localidad };
            if (triggered && !notified[a.id]) {
              if (notify) { notified[a.id] = true; notifyAlert(a, price); }
            } else if (!triggered && notified[a.id]) {
              delete notified[a.id];
            }
          });
        }
        alertState = st; alertCheckedAt = new Date();
      }
    } finally { checkingAlerts = false; }
    renderAlerts(); renderBanner();
  }

  function notifyAlert(a, price) {
    try {
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        new Notification("OctanIA · precio por debajo de tu umbral", {
          body: (a.name || "Gasolinera") + ": " + nf(price, 3) + " €/L (umbral " + nf(a.threshold, 3) + " €/L)",
          tag: "octania-" + a.id,
        });
      }
    } catch (e) { /* sin permiso o navegador sin avisos */ }
  }

  /* ---------------------------------------------------- formularios */
  function resetVehicleForm() {
    const f = $("empVehicleForm");
    if (f) f.reset();
    const setv = function (id, value) { const el = $(id); if (el) el.value = value; };
    setv("empVId", "");
    setv("empVKind", "sin_definir");
    setv("empVFuel", store.settings.fuel);
    const sub = $("empVSubmit"); if (sub) sub.textContent = "Añadir vehículo";
    const can = $("empVCancel"); if (can) can.hidden = true;
  }

  function onVehicleSubmit(ev) {
    ev.preventDefault();
    const id = val("empVId");
    const name = val("empVName");
    const plate = val("empVPlate").slice(0, 20);
    const kind = val("empVKind"), fuel = val("empVFuel");
    if (!name) return setMsg("Escribe un nombre para el vehículo.", "err");
    if (!KINDS.some(function (k) { return k.code === kind; })) return setMsg("Elige un tipo de vehículo.", "err");
    if (!FUELS.some(function (f) { return f.code === fuel; })) return setMsg("Elige un combustible válido.", "err");
    const tRaw = val("empVTarget"), target = tRaw === "" ? null : toNumber(tRaw);
    if (tRaw !== "" && (!(target > 0) || target > 200)) return setMsg("El consumo objetivo debe estar entre 0 y 200 L/100 km.", "err");
    const kRaw = val("empVTank"), tank = kRaw === "" ? null : toNumber(kRaw);
    if (kRaw !== "" && (!(tank > 0) || tank > 5000)) return setMsg("El depósito debe estar entre 0 y 5.000 litros.", "err");
    if (plate) {
      const dup = store.vehicles.find(function (v) { return v.id !== id && v.plate && normPlate(v.plate) === normPlate(plate); });
      if (dup) return setMsg("Ya hay un vehículo con la matrícula " + plate + " (" + dup.name + ").", "err");
    }
    const data = {
      name: name, plate: plate, kind: kind, fuel: fuel,
      target: target == null ? null : round(target, 1), tank: tank == null ? null : round(tank, 1),
    };
    if (id) {
      const v = store.vehicles.find(function (x) { return x.id === id; });
      if (!v) return setMsg("Ese vehículo ya no existe.", "err");
      Object.assign(v, data);
      setMsg("Vehículo actualizado.", "ok");
    } else {
      data.id = uid("v");
      store.vehicles.push(data);
      setMsg(store.vehicles.length > FLOTA_MAX
        ? "Vehículo añadido. Ya tienes más de " + FLOTA_MAX + " vehículos: el plan Flota llega hasta " + FLOTA_MAX + ". Para más, pide el plan A medida."
        : "Vehículo añadido.", "ok");
    }
    saveStore(); resetVehicleForm(); renderAll();
  }

  function editVehicle(id) {
    const v = store.vehicles.find(function (x) { return x.id === id; });
    if (!v) return;
    const set = function (eid, value) { const el = $(eid); if (el) el.value = value == null ? "" : String(value); };
    set("empVId", v.id); set("empVName", v.name); set("empVPlate", v.plate);
    set("empVKind", v.kind); set("empVFuel", v.fuel);
    set("empVTarget", v.target != null ? String(v.target).replace(".", ",") : "");
    set("empVTank", v.tank != null ? String(v.tank).replace(".", ",") : "");
    const sub = $("empVSubmit"); if (sub) sub.textContent = "Guardar cambios";
    const can = $("empVCancel"); if (can) can.hidden = false;
    const form = $("empVehicleForm");
    if (form && form.scrollIntoView) form.scrollIntoView({ behavior: "smooth", block: "center" });
    const nameEl = $("empVName"); if (nameEl) nameEl.focus();
  }

  function deleteVehicle(id) {
    const v = store.vehicles.find(function (x) { return x.id === id; });
    if (!v) return;
    const n = store.refuels.filter(function (r) { return r.vehicle === id; }).length;
    if (!window.confirm("¿Borrar el vehículo «" + v.name + "» y sus " + n + " repostaje(s)? Esta acción no se puede deshacer.")) return;
    if (val("empRId")) resetRefuelForm();
    if (val("empVId") === id) resetVehicleForm();
    store.vehicles = store.vehicles.filter(function (x) { return x.id !== id; });
    store.refuels = store.refuels.filter(function (r) { return r.vehicle !== id; });
    saveStore(); renderAll(); setMsg("Vehículo borrado.", "ok");
  }

  function resetRefuelForm(keepVehicle) {
    const f = $("empRefuelForm");
    if (f) f.reset();
    const setv = function (id, value) { const el = $(id); if (el) el.value = value; };
    setv("empRId", "");
    setv("empRDate", todayIso());
    const full = $("empRFull"); if (full) full.checked = true;
    const amt = $("empRAmount"); if (amt) amt.textContent = "—";
    const sub = $("empRSubmit"); if (sub) sub.textContent = "Añadir repostaje";
    const can = $("empRCancel"); if (can) can.hidden = true;
    if (keepVehicle && store.vehicles.some(function (v) { return v.id === keepVehicle; })) setv("empRVehicle", keepVehicle);
  }

  function updateAmountPreview() {
    const out = $("empRAmount");
    if (!out) return;
    const l = toNumber(val("empRLiters")), p = toNumber(val("empRPrice"));
    out.textContent = (l > 0 && p > 0) ? eur2(l * p) : "—";
  }

  function onRefuelSubmit(ev) {
    ev.preventDefault();
    const id = val("empRId");
    const vehicle = val("empRVehicle");
    if (!store.vehicles.some(function (v) { return v.id === vehicle; })) {
      return setMsg("Elige un vehículo. Si no hay ninguno, añádelo primero en la pestaña «Flota».", "err");
    }
    const date = parseAnyDate(val("empRDate"));
    if (!date) return setMsg("Escribe una fecha válida.", "err");
    const liters = toNumber(val("empRLiters"));
    if (!(liters > 0) || liters > 100000) return setMsg("Los litros deben ser un número mayor que 0.", "err");
    const price = toNumber(val("empRPrice"));
    if (!(price > 0) || price > 10) return setMsg("El precio debe estar entre 0 y 10 €/L (por ejemplo 1,499).", "err");
    const kmTxt = val("empRKm");
    let km = null;
    if (kmTxt !== "") {
      km = toKm(kmTxt);
      if (!isFinite(km) || km < 0 || km > 5e7) return setMsg("Los kilómetros no son válidos.", "err");
    }
    const data = {
      vehicle: vehicle, date: date, liters: round(liters, 3), price: round(price, 4),
      amount: round(liters * price, 2), km: km == null ? null : round(km, 1),
      station: val("empRStation").slice(0, 90), full: !!($("empRFull") && $("empRFull").checked),
      note: val("empRNote").slice(0, 200),
    };
    if (id) {
      const r = store.refuels.find(function (x) { return x.id === id; });
      if (!r) return setMsg("Ese repostaje ya no existe.", "err");
      Object.assign(r, data);
      setMsg("Repostaje actualizado.", "ok");
    } else {
      data.id = uid("r");
      const prevKms = store.refuels.filter(function (r) { return r.vehicle === vehicle && r.km != null; }).map(function (r) { return r.km; });
      store.refuels.push(data);
      let warn = "";
      if (km != null && prevKms.length && km < Math.max.apply(null, prevKms)) {
        warn = " Aviso: los km son menores que los de un repostaje anterior de este vehículo.";
      }
      setMsg("Repostaje añadido." + warn, "ok");
    }
    saveStore(); resetRefuelForm(vehicle); renderAll();
  }

  function editRefuel(id) {
    const r = store.refuels.find(function (x) { return x.id === id; });
    if (!r) return;
    const set = function (eid, value) { const el = $(eid); if (el) el.value = value == null ? "" : String(value); };
    set("empRId", r.id); set("empRVehicle", r.vehicle); set("empRDate", r.date);
    set("empRKm", r.km != null ? String(r.km).replace(".", ",") : "");
    set("empRLiters", String(r.liters).replace(".", ","));
    set("empRPrice", String(r.price).replace(".", ","));
    set("empRStation", r.station || ""); set("empRNote", r.note || "");
    const full = $("empRFull"); if (full) full.checked = r.full !== false;
    const sub = $("empRSubmit"); if (sub) sub.textContent = "Guardar cambios";
    const can = $("empRCancel"); if (can) can.hidden = false;
    updateAmountPreview();
    selectTab("repostajes");
    const form = $("empRefuelForm");
    if (form && form.scrollIntoView) form.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function deleteRefuel(id) {
    const r = store.refuels.find(function (x) { return x.id === id; });
    if (!r) return;
    if (!window.confirm("¿Borrar este repostaje del " + dateEs(r.date) + " (" + nf(r.liters, 2) + " L)? Esta acción no se puede deshacer.")) return;
    if (val("empRId") === id) resetRefuelForm();
    store.refuels = store.refuels.filter(function (x) { return x.id !== id; });
    saveStore(); renderAll(); setMsg("Repostaje borrado.", "ok");
  }

  /* ------------------------------------------- alertas: formulario */
  function onAlertSubmit(ev) {
    ev.preventDefault();
    const sid = val("empAStation");
    if (!sid || !market) return setMsg("Elige una provincia arriba y una gasolinera para vigilar.", "err");
    const st = market.stations.find(function (s) { return s.id === String(sid); });
    if (!st) return setMsg("Esa gasolinera no está en los datos de hoy.", "err");
    const th = toNumber(val("empAThreshold"));
    if (!(th > 0.2 && th < 5)) return setMsg("Escribe un umbral válido en €/L (por ejemplo 1,450).", "err");
    const existing = store.alerts.find(function (a) {
      return a.stationId === st.id && a.fuel === market.fuel && a.province === market.province;
    });
    if (existing) {
      existing.threshold = round(th, 4);
      setMsg("Alerta actualizada.", "ok");
    } else {
      store.alerts.push({
        id: uid("a"), stationId: st.id, name: st.rotulo, localidad: st.localidad,
        fuel: market.fuel, province: market.province, threshold: round(th, 4),
        created: new Date().toISOString().slice(0, 10),
      });
      setMsg("Alerta añadida. Se comprueba con los precios de hoy.", "ok");
    }
    const input = $("empAThreshold");
    if (input) input.value = "";
    saveStore(); renderAll();
    checkAlerts(true);
  }

  async function onCheckAlertsClick() {
    const btn = $("empCheckAlerts");
    if (btn) { btn.disabled = true; btn.textContent = "Comprobando…"; }
    try {
      await checkAlerts(true);
      if (!store.alerts.length) setMsg("No hay alertas que comprobar.", "ok");
    } catch (e) {
      setMsg("No se pudieron comprobar las alertas. Revisa la conexión.", "err");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Comprobar ahora"; }
    }
  }

  function onAlertListClick(ev) {
    const btn = (ev.target && ev.target.closest) ? ev.target.closest("button[data-act='del-alert']") : null;
    if (!btn) return;
    const id = btn.getAttribute("data-id");
    store.alerts = store.alerts.filter(function (a) { return a.id !== id; });
    delete alertState[id]; delete notified[id];
    saveStore(); renderAll(); checkAlerts(false);
  }

  function onStationChange() {
    const sel = $("empAStation");
    if (!sel) return;
    const opt = sel.options[sel.selectedIndex];
    const th = $("empAThreshold");
    if (opt && th && !String(th.value || "").trim()) {
      const p = opt.getAttribute("data-price");
      if (p && isFinite(Number(p))) th.value = Number(p).toFixed(3).replace(".", ",");
    }
  }

  /* --------------------------------------------- importar y exportar */
  function showImportErrors(errors, max) {
    const list = (errors || []).slice(0, max || 10);
    if (!list.length) return "";
    return "Filas no importadas:<ul>" + list.map(function (e) { return "<li>" + esc(e) + "</li>"; }).join("") + "</ul>" +
      ((errors.length > list.length) ? "<p>Y " + (errors.length - list.length) + " más.</p>" : "");
  }

  function onImportCsvFile(ev) {
    const input = ev.target;
    const out = $("empImportOut");
    const file = input && input.files && input.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      if (out) out.textContent = "El archivo es demasiado grande (máximo 2 MB).";
      input.value = "";
      return;
    }
    file.text().then(function (text) {
      const parsed = parseRefuelCsv(text);
      const errors = parsed.errors.slice();
      let added = 0, dup = 0;
      parsed.rows.forEach(function (row) {
        const np = normPlate(row.plate);
        let v = store.vehicles.find(function (x) { return x.plate && normPlate(x.plate) === np; });
        if (!v) {
          v = { id: uid("v"), name: row.plate, plate: row.plate.slice(0, 20), kind: "sin_definir", fuel: store.settings.fuel, target: null, tank: null };
          store.vehicles.push(v);
        }
        const isDup = store.refuels.some(function (r) {
          return r.vehicle === v.id && r.date === row.date && Math.abs(r.liters - row.liters) < 0.002 &&
            Math.abs(r.price - row.price) < 0.0002 && r.km === row.km;
        });
        if (isDup) { dup += 1; return; }
        store.refuels.push({
          id: uid("r"), vehicle: v.id, date: row.date, liters: row.liters, price: row.price,
          amount: row.amount, km: row.km, station: row.station, full: row.full, note: row.note,
        });
        added += 1;
      });
      if (added) saveStore();
      renderAll();
      setMsg(added + " repostaje(s) importado(s)" + (dup ? ", " + dup + " duplicado(s) omitido(s)" : "") +
        (errors.length ? ", " + errors.length + " fila(s) con error." : ".") +
        (store.vehicles.length > FLOTA_MAX
          ? " Ya tienes más de " + FLOTA_MAX + " vehículos: el plan Flota llega hasta " + FLOTA_MAX + ". Para más, pide el plan A medida."
          : ""), (added || dup) ? "ok" : "err");
      if (out) out.innerHTML = (added || dup) ? showImportErrors(errors, 10) : (showImportErrors(errors, 10) || "No se importó ninguna fila.");
      input.value = "";
    }).catch(function () {
      if (out) out.textContent = "No se pudo leer el archivo.";
      input.value = "";
    });
  }

  function exportFile(kind) {
    const day = todayIso();
    let ok = false;
    if (kind === "json") ok = download("octania-empresa-copia-" + day + ".json", JSON.stringify(store, null, 2), "application/json");
    else if (kind === "refuels") ok = download("octania-empresa-repostajes-" + day + ".csv", refuelsCsv(store));
    else if (kind === "vehicles") ok = download("octania-empresa-vehiculos-" + day + ".csv", vehiclesCsv(store));
    else if (kind === "alerts") ok = download("octania-empresa-alertas-" + day + ".csv", alertsCsv(store));
    if (ok) setMsg("Archivo descargado.", "ok");
    else setMsg("No se pudo descargar el archivo.", "err");
  }

  function onImportJsonFile(ev) {
    const input = ev.target;
    const file = input && input.files && input.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setMsg("El archivo es demasiado grande (máximo 2 MB).", "err");
      input.value = "";
      return;
    }
    file.text().then(function (text) {
      let raw = null;
      try { raw = JSON.parse(text); } catch (e) { raw = null; }
      if (!raw || typeof raw !== "object" || !Array.isArray(raw.vehicles) || !Array.isArray(raw.refuels)) {
        setMsg("Esa copia no es válida: falta el formato de OctanIA Empresa.", "err");
        input.value = "";
        return;
      }
      const clean = sanitizeStore(raw);
      const msg = "La copia tiene " + clean.vehicles.length + " vehículo(s), " + clean.refuels.length +
        " repostaje(s) y " + clean.alerts.length + " alerta(s). Si continúas, se sustituirán los datos guardados en este navegador. ¿Continuar?";
      if (window.confirm(msg)) {
        store = clean;
        notified = {}; alertState = {}; alertCheckedAt = null;
        saveStore(); fillStaticOptions(); resetVehicleForm(); resetRefuelForm(); renderAll(); setCalcDefaults();
        setMsg("Copia restaurada.", "ok");
        refreshMarket().then(function () { return checkAlerts(false); });
      }
      input.value = "";
    }).catch(function () {
      setMsg("No se pudo leer el archivo.", "err");
      input.value = "";
    });
  }

  function onWipe() {
    if (!window.confirm("Se borrarán los vehículos, repostajes y alertas guardados (en este navegador y, si tienes la sesión iniciada, también en tu cuenta). Exporta antes una copia si la necesitas. ¿Continuar?")) return;
    store = defaultStore();
    notified = {}; alertState = {}; alertCheckedAt = null; marketCache.clear();
    try { localStorage.removeItem(STORE_KEY); } catch (e) {}
    fillStaticOptions(); resetVehicleForm(); resetRefuelForm(); renderAll(); setCalcDefaults();
    setMsg("Datos de empresa borrados.", "ok");
    notifySaved();
    refreshMarket().then(function () { return checkAlerts(false); });
  }

  /* ---------------------------------------------------- calculadora */
  function onCalcSubmit(ev) {
    ev.preventDefault();
    const v = toNumber(val("empCalcVehicles")), km = toNumber(val("empCalcKm"));
    const l100 = toNumber(val("empCalcL100")), gap = toNumber(val("empCalcGap"));
    const out = $("empCalcOut");
    if (!(v > 0) || !(km > 0) || !(l100 > 0) || !(gap >= 0) || !isFinite(v) || !isFinite(km) || !isFinite(l100) || !isFinite(gap)) {
      if (out) out.textContent = "Revisa los datos: vehículos, km y consumo deben ser mayores que 0, y la diferencia de precio no puede ser negativa.";
      return;
    }
    const r = savingCalc({ vehicles: v, kmYear: km, l100: l100, gap: gap });
    if (out) {
      out.innerHTML = "Con <b>" + nf(v, 0) + "</b> vehículo(s) y <b>" + nf(km, 0) + "</b> km al año: <b>" + nf(r.litersYear, 0) + " L</b> al año. " +
        "Ahorro potencial: <b>" + eur2(r.saveYear) + " al año</b> (" + eur2(r.saveVehicleYear) + " por vehículo y " + eur2(r.saveMonth) + " al mes) si repostas todo a " + nf(gap, 3) + " €/L menos.";
    }
  }

  /* ------------------------------------------------------- informe */
  function reportTable(headers, rows) {
    return "<table><thead><tr>" + headers.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join("") + "</tr></thead><tbody>" +
      rows.map(function (r) {
        return "<tr>" + r.map(function (c) { return "<td>" + (c == null ? "" : c) + "</td>"; }).join("") + "</tr>";
      }).join("") + "</tbody></table>";
  }

  function buildReportHtml() {
    const s = summarizeFleet(store, market);
    const yearSel = $("empGasYear");
    const year = yearSel ? yearSel.value : store.settings.year;
    const rep = gasoleoReport(store, year);
    const company = store.settings.company || "";
    const now = new Date().toLocaleString("es-ES", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
    const cons = s.cons.veh || {};
    const vehRows = store.vehicles.map(function (v) {
      const c = cons[v.id] || {};
      return [
        esc(v.name) + (v.plate ? " · " + esc(v.plate) : ""), esc(kindLabel(v.kind)), esc(fuelLabel(v.fuel)),
        c.l100 != null ? nf(c.l100, 1) + " L/100" : "—", v.target != null ? nf(v.target, 1) + " L/100" : "—",
        c.costPerKm != null ? eur3(c.costPerKm) + "/km" : "—", nf(c.refuels || 0, 0),
      ];
    });
    const vehById = {};
    store.vehicles.forEach(function (v) { vehById[v.id] = v; });
    const refRows = sortedRefuels(1).map(function (r) {
      const v = vehById[r.vehicle];
      const c = s.cons.ref[r.id];
      return [
        dateEs(r.date), esc(v ? v.name + (v.plate ? " · " + v.plate : "") : "—"), nf(r.liters, 2), nf(r.price, 3),
        eur2(amountOf(r)), r.km != null ? nf(r.km, 0) : "—", c ? nf(c.l100, 1) : "—", esc(r.station || "—"),
      ];
    });
    const gasRows = rep.rows.map(function (r) {
      return [esc(r.name), esc(r.plate || "—"), esc(r.kindLabel), r.eligible ? "Sí" : "No", nf(r.liters, 2), eur2(r.amount), r.km != null ? nf(r.km, 0) : "—"];
    });
    let html = "<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\" /><title>Informe de combustible · OctanIA</title><style>" +
      "body{font-family:'Segoe UI',system-ui,Arial,sans-serif;color:#19211c;margin:28px;font-size:12.5px;line-height:1.5}" +
      "h1{font-size:24px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 8px;border-bottom:1px solid #ccc;padding-bottom:4px}" +
      "p{margin:0 0 8px}.muted{color:#5f6a63;font-size:11px}.kpis{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 4px}" +
      ".kpi{border:1px solid #ccc;border-radius:6px;padding:7px 10px;min-width:120px}.kpi b{display:block;font-size:17px}" +
      "table{width:100%;border-collapse:collapse;margin:6px 0}th,td{border:1px solid #ccc;padding:4px 6px;text-align:left;vertical-align:top}" +
      "th{background:#f0ede4;font-size:10px;text-transform:uppercase;letter-spacing:.04em}" +
      "@media print{body{margin:12mm}h2{page-break-after:avoid}table{page-break-inside:auto}tr{page-break-inside:avoid}}" +
      "</style></head><body>" +
      "<h1>Informe de combustible</h1>" +
      "<p class=\"muted\">" + (company ? esc(company) + " · " : "") + "Generado con OctanIA Empresa el " + esc(now) + "</p>" +
      "<h2>Resumen</h2><div class=\"kpis\">" +
      "<div class=\"kpi\"><span>Vehículos</span><b>" + nf(s.vehicleCount, 0) + "</b></div>" +
      "<div class=\"kpi\"><span>Repostajes</span><b>" + nf(s.refuelCount, 0) + "</b></div>" +
      "<div class=\"kpi\"><span>Litros</span><b>" + nf(s.liters, 0) + "</b></div>" +
      "<div class=\"kpi\"><span>Gasto</span><b>" + eur2(s.amount) + "</b></div>" +
      "<div class=\"kpi\"><span>Precio medio</span><b>" + (s.avgPrice != null ? eur3(s.avgPrice) + "/L" : "—") + "</b></div>" +
      "<div class=\"kpi\"><span>Consumo real</span><b>" + (s.cons.l100 != null ? nf(s.cons.l100, 1) + " L/100" : "—") + "</b></div>" +
      "</div>";
    if (market) {
      html += "<p>Precios oficiales de hoy en " + esc(provinceName(market.province)) + ": media " + eur3(market.mean) + "/L · más barata " + eur3(market.min) + "/L.</p>";
      if (s.vsMin != null) html += "<p>Pagado de más frente a la gasolinera más barata: <b>" + eur2(s.vsMin) + "</b> en " + nf(s.cmpCount, 0) + " repostaje(s) comparado(s).</p>";
    }
    html += "<h2>Vehículos y consumo</h2>" + (vehRows.length
      ? reportTable(["Vehículo", "Tipo", "Combustible", "Consumo real", "Objetivo", "Coste/km", "Repostajes"], vehRows)
      : "<p>Sin vehículos.</p>");
    html += "<h2>Repostajes</h2>" + (refRows.length
      ? reportTable(["Fecha", "Vehículo", "Litros", "€/L", "Importe", "Km", "L/100", "Estación"], refRows)
      : "<p>Sin repostajes.</p>");
    html += "<h2>Gasóleo profesional (" + (year ? esc(year) : "todos los años") + ")</h2>" +
      (gasRows.length ? reportTable(["Vehículo", "Matrícula", "Tipo", "¿Puede pedirla?", "Litros", "Importe", "Km del año"], gasRows) : "<p>Sin datos.</p>") +
      "<p>Devolución estimada: <b>" + eur2(rep.devolucion) + "</b> (tipo según la fecha de cada repostaje: 49 € por cada 1.000 L con carácter general y 0 € del 22-03-2026 al 31-01-2027; tope de 50.000 L por vehículo y año y 5.000 L en taxis; " + nf(rep.totals.eligibleLiters, 0) + " L de vehículos que pueden solicitarla).</p>" +
      "<p class=\"muted\">Resumen de apoyo. La devolución se solicita en la sede de la AEAT (censo, suministros y declaración anual de kilómetros). No es una declaración oficial ni asesoramiento fiscal.</p>";
    html += "<p class=\"muted\">Los cálculos de consumo y ahorro son estimaciones y dependen de que los repostajes y los kilómetros estén bien anotados. La comparación con el mercado usa los precios oficiales de hoy en la provincia elegida y no incluye desvíos, peajes ni descuentos de tarjeta. No es asesoramiento financiero.</p>";
    html += "<script>window.addEventListener('load',function(){setTimeout(function(){window.print();},250);});<\/script></body></html>";
    return html;
  }

  function onPrint() {
    const w = window.open("", "_blank");
    if (!w) {
      setMsg("El navegador ha bloqueado la ventana del informe. Permite las ventanas emergentes para este sitio e inténtalo otra vez.", "err");
      return;
    }
    try {
      w.document.open(); w.document.write(buildReportHtml()); w.document.close(); w.focus();
    } catch (e) { setMsg("No se pudo preparar el informe.", "err"); }
  }

  function onTemplateDownload() {
    const csv = toCsv([
      ["matricula", "fecha", "litros", "precio", "km", "estacion", "lleno", "notas"],
      ["1234ABC", "28/12/2026", "350,50", "1,499", "452300", "Ballenoil Sevilla", "sí", "Ejemplo: borra esta fila"],
    ]);
    download("octania-plantilla-repostajes.csv", csv);
    setMsg("Plantilla CSV descargada. Rellena una fila por repostaje y borra la fila de ejemplo.", "ok");
  }

  /* ---------------------------------------------------- eventos e inicio */
  function bind() {
    const on = function (id, ev, fn) { const el = $(id); if (el) el.addEventListener(ev, fn); };
    document.querySelectorAll(".emp-tab").forEach(function (b) {
      b.addEventListener("click", function () { selectTab(b.getAttribute("data-emp-tab")); });
    });
    on("empAlertBtn", "click", function () { selectTab("alertas"); });
    on("empCompany", "change", function () { store.settings.company = val("empCompany").slice(0, 80); saveStore(); });
    on("empFuel", "change", function () {
      store.settings.fuel = val("empFuel"); saveStore(); afterSettingsChange();
    });
    on("empProvince", "change", function () {
      store.settings.province = val("empProvince"); saveStore(); afterSettingsChange();
    });
    on("empVehicleForm", "submit", onVehicleSubmit);
    on("empVCancel", "click", resetVehicleForm);
    on("empVehicles", "click", onVehicleTableClick);
    on("empRefuelForm", "submit", onRefuelSubmit);
    on("empRCancel", "click", function () { resetRefuelForm(); });
    ["empRLiters", "empRPrice"].forEach(function (id) { on(id, "input", updateAmountPreview); });
    on("empRefuelRows", "click", onRefuelTableClick);
    on("empShowAll", "click", function () { showAllRefuels = !showAllRefuels; renderRefuels(); });
    on("empImportCsv", "change", onImportCsvFile);
    on("empTemplateCsv", "click", onTemplateDownload);
    on("empGasYear", "change", function () {
      store.settings.year = val("empGasYear"); saveStore(); renderGasoleo();
    });
    on("empGasCsv", "click", function () {
      const year = val("empGasYear");
      download("octania-gasoleo-profesional-" + (year || "todos") + ".csv", gasoleoCsv(gasoleoReport(store, year)));
      setMsg("CSV de gasóleo descargado.", "ok");
    });
    on("empGasPrint", "click", onPrint);
    on("empPrint", "click", onPrint);
    on("empAForm", "submit", onAlertSubmit);
    on("empAStation", "change", onStationChange);
    on("empAlertList", "click", onAlertListClick);
    on("empCheckAlerts", "click", onCheckAlertsClick);
    on("empNotifyBtn", "click", onAskNotify);
    on("empCalcForm", "submit", onCalcSubmit);
    ["empCalcVehicles", "empCalcKm", "empCalcL100", "empCalcGap"].forEach(function (id) {
      on(id, "input", function () { const el = $(id); if (el) el.dataset.touched = "1"; });
    });
    on("empExportJson", "click", function () { exportFile("json"); });
    on("empExportVehicles", "click", function () { exportFile("vehicles"); });
    on("empExportRefuels", "click", function () { exportFile("refuels"); });
    on("empExportAlerts", "click", function () { exportFile("alerts"); });
    on("empImportJson", "change", onImportJsonFile);
    on("empWipe", "click", onWipe);
  }

  async function afterSettingsChange() {
    fillAlertStations();
    renderAll();
    setCalcDefaults();
    await refreshMarket();
    await checkAlerts(false);
  }

  function onVehicleTableClick(ev) {
    const btn = (ev.target && ev.target.closest) ? ev.target.closest("button[data-act]") : null;
    if (!btn) return;
    const id = btn.getAttribute("data-id");
    if (btn.getAttribute("data-act") === "edit") editVehicle(id); else deleteVehicle(id);
  }

  function onRefuelTableClick(ev) {
    const btn = (ev.target && ev.target.closest) ? ev.target.closest("button[data-act]") : null;
    if (!btn) return;
    const id = btn.getAttribute("data-id");
    if (btn.getAttribute("data-act") === "edit") editRefuel(id); else deleteRefuel(id);
  }

  function onAskNotify() {
    if (typeof Notification === "undefined") return;
    try {
      Notification.requestPermission().then(function (perm) {
        renderNotify();
        setMsg(perm === "granted" ? "Avisos del navegador activados." : "No se activaron los avisos del navegador.", perm === "granted" ? "ok" : "err");
      }).catch(function () { setMsg("No se pudieron activar los avisos del navegador.", "err"); });
    } catch (e) { setMsg("No se pudieron activar los avisos del navegador.", "err"); }
  }

  async function init() {
    if (!document.getElementById("empresa")) return;
    store = loadStore();
    bind();
    fillStaticOptions();
    resetVehicleForm();
    resetRefuelForm();
    renderAll();
    setCalcDefaults();
    renderNotify();
    await loadScopes();
  }

  const API = {
    STORE_KEY: STORE_KEY, FUELS: FUELS, KINDS: KINDS, FLOTA_MAX: FLOTA_MAX,
    toNumber: toNumber, toKm: toKm, parseAnyDate: parseAnyDate, validIsoDate: validIsoDate, dateEs: dateEs,
    parseCsv: parseCsv, parseRefuelCsv: parseRefuelCsv, toCsv: toCsv, csvNum: csvNum,
    consumptionSegments: consumptionSegments, fleetConsumption: fleetConsumption,
    savingCalc: savingCalc, summarizeFleet: summarizeFleet, gasoleoReport: gasoleoReport, gasoleoRate: gasoleoRate,
    refuelsCsv: refuelsCsv, vehiclesCsv: vehiclesCsv, alertsCsv: alertsCsv, gasoleoCsv: gasoleoCsv,
    sanitizeStore: sanitizeStore, defaultStore: defaultStore,
    getStore: getStore, applyStore: applyStore, clearStore: clearStore,
    mergeStores: mergeStores, onSave: onSave,
  };
  if (typeof window !== "undefined") window.OctanIAEmpresa = API;
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  }
})();
