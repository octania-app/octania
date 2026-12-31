"""Pruebas de descarga, parseo y alineación de las fuentes."""
import unittest
from datetime import date, timedelta

import numpy as np

from app import sources  # noqa: E402


def payload_falso(n=500, start="2020-01-01"):
    d0 = date.fromisoformat(start)
    series = []
    for code in ("g95e5", "gasoleo-a"):
        series.append({
            "code": code,
            "puntos": [{"dia": (d0 + timedelta(days=i)).isoformat(),
                        "valor": 1.2 + i * 0.0001} for i in range(n)],
        })
    return {"series": series}


class TestNumero(unittest.TestCase):
    def test_coma_decimal(self):
        self.assertAlmostEqual(sources._num("1,649"), 1.649)
        self.assertAlmostEqual(sources._num("1.649"), 1649.0)

    def test_vacio_o_basura(self):
        for v in ("", None, "n/d", "--"):
            self.assertIsNone(sources._num(v))


class TestAlineacion(unittest.TestCase):
    def test_longitudes_iguales(self):
        pay = payload_falso()
        brent = [("2020-01-01", 60.0), ("2020-03-01", 55.0)]
        eur = [("2020-01-01", 1.10), ("2020-04-01", 1.08)]
        al = sources.align(pay, brent, eur)
        n = len(al["dates"])
        self.assertEqual(n, 500)
        for arr in al["prices"].values():
            self.assertEqual(len(arr), n)
        self.assertEqual(len(al["brent"]), n)
        self.assertEqual(len(al["eurusd"]), n)

    def test_sin_nulos(self):
        al = sources.align(payload_falso(), [("2020-01-01", 60.0)], [("2020-01-01", 1.1)])
        for arr in al["prices"].values():
            self.assertTrue(np.all(np.isfinite(arr)))
            self.assertTrue(np.all(arr > 0))

    def test_series_faltantes_se_ignoran(self):
        pay = {"series": [{"code": "desconocido", "puntos": [{"dia": "2020-01-01", "valor": 1.0}]}]}
        al = sources.align(pay, [("2020-01-01", 60.0)], [("2020-01-01", 1.1)])
        self.assertEqual(al["prices"], {})


class TestAugment(unittest.TestCase):
    def test_extiende_hasta_hoy(self):
        al = sources.align(payload_falso(100), [("2020-01-01", 60.0)], [("2020-01-01", 1.1)])
        current = {"disponible": True, "fecha": "2020-04-15",
                   "national": {"g95e5": 1.9, "gasoleo-a": 1.8}}
        out = sources.augment(al, current)
        gap = (date(2020, 4, 15) - al["dates"][-1]).days
        self.assertEqual(len(out["dates"]), len(al["dates"]) + gap)
        self.assertEqual(len(out["prices"]["g95e5"]), len(out["dates"]))
        self.assertAlmostEqual(float(out["prices"]["g95e5"][-1]), 1.9, places=6)
        self.assertEqual(out["dates"][-1], date(2020, 4, 15))
        self.assertAlmostEqual(float(out["brent"][-1]), 60.0)

    def test_hueco_grande_no_se_inventa(self):
        al = sources.align(payload_falso(10), [("2020-01-01", 60.0)], [("2020-01-01", 1.1)])
        current = {"disponible": True, "fecha": "2022-01-01", "national": {"g95e5": 1.9}}
        out = sources.augment(al, current)
        self.assertEqual(len(out["dates"]), len(al["dates"]))

    def test_sin_datos_no_cambia_nada(self):
        al = sources.align(payload_falso(10), [("2020-01-01", 60.0)], [("2020-01-01", 1.1)])
        self.assertIs(sources.augment(al, {"disponible": False}), al)


class TestNoticias(unittest.TestCase):
    def test_palabras_clave(self):
        up, _ = sources._score_text("La gasolina sube y el petróleo se dispara")
        down, _ = sources._score_text("El diésel baja y el precio cae")
        self.assertGreater(up, 0)
        self.assertLess(down, 0)
        self.assertEqual(sources._score_text("El Ayuntamiento abre una oficina")[0], 0.0)

    def test_bloqueo_de_otros_paises(self):
        self.assertFalse(sources._relevant("Precio de la gasolina en Lima hoy"))
        self.assertTrue(sources._relevant("El precio de la gasolina en España baja"))
        self.assertFalse(sources._relevant("Precio de la gasolina hoy en Puebla"))
        self.assertFalse(sources._relevant("Giá xăng dầu Việt Nam hôm nay"))

    def test_negaciones_cambian_el_sentido(self):
        up, _ = sources._score_text("La gasolina no subirá este verano")
        down, _ = sources._score_text("La gasolina no bajará este verano")
        self.assertLess(up, 0)
        self.assertGreater(down, 0)

    def test_cifras_pesan_mas(self):
        sin, _ = sources._score_text("La gasolina baja")
        con, _ = sources._score_text("La gasolina baja 16 céntimos en el último mes")
        self.assertLess(con, sin)

    def test_varios_medios_pesan_mas(self):
        baja = {"published_at": "2026-12-29T10:00:00+00:00",
                "title": "La gasolina encadena doce semanas consecutivas de bajadas"}
        sube = {"published_at": "2026-12-29T10:00:00+00:00",
                "title": "El petróleo Brent se dispara por la tensión en Ormuz"}
        uno = [dict(baja, source="Medio A"), dict(sube, source="Medio B")]
        tres = [dict(baja, source=f"Medio {c}") for c in "ABC"]
        tres.append(dict(sube, source="Medio B"))
        s1 = sources.news_signal(uno)
        s3 = sources.news_signal(tres)
        self.assertEqual(s3["stories"], 2)
        self.assertLess(s3["score"], s1["score"])

    def test_senal_entre_menos_uno_y_uno(self):
        items = [
            {"published_at": "2026-12-09T10:00:00+00:00", "title": "sube", "score": 3.0},
            {"published_at": "2026-12-09T09:00:00+00:00", "title": "baja", "score": -3.0},
        ]
        sig = sources.news_signal(items)
        self.assertGreaterEqual(sig["score"], -1.0)
        self.assertLessEqual(sig["score"], 1.0)
        self.assertEqual(sig["n"], 2)

    def test_senal_vacia(self):
        self.assertEqual(sources.news_signal([]),
                         {"score": 0.0, "n": 0, "up": 0, "down": 0, "energy": 0})

    def test_lee_rss_y_atom(self):
        from datetime import datetime, timezone
        ahora = datetime.now(timezone.utc)
        rss = (b'<?xml version="1.0"?><rss><channel><item><title>La gasolina sube</title>'
               b'<link>https://ejemplo.es/1</link><pubDate>Wed, 09 Dec 2026 10:00:00 +0000'
               b'</pubDate></item></channel></rss>')
        atom = (b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
                b'<entry><title>El di\xc3\xa9sel baja</title>'
                b'<link href="https://ejemplo.es/2"/>'
                b'<updated>2026-12-09T09:00:00Z</updated></entry></feed>')
        a = sources.parse_feed(rss, "Medio A", ahora)
        b = sources.parse_feed(atom, "Medio B", ahora)
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["title"], "La gasolina sube")
        self.assertEqual(a[0]["source"], "Medio A")
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0]["link"], "https://ejemplo.es/2")
        self.assertIn("2026-12-09", b[0]["published_at"])

    def test_titular_repetido_no_se_cuela(self):
        self.assertEqual(sources._norm_title("La gasolina sube: 3% más"),
                         sources._norm_title("la gasolina sube 3% mas"))

    def test_la_prensa_del_carburante_pesa_mas(self):
        items = [
            {"published_at": "2026-12-09T10:00:00+00:00", "title": "El Brent se dispara", "score": 2.0},
            {"published_at": "2026-12-09T10:00:00+00:00", "title": "La vivienda se encarece en Madrid", "score": -2.0},
        ]
        sig = sources.news_signal(items)
        self.assertGreater(sig["score"], 0)
        self.assertEqual(sig["energy"], 1)

    def test_noticias_ajenas_al_carburante_no_cuentan(self):
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00",
             "title": "El rendimiento del bono canadiense a 10 años sube con fuerza"},
            {"published_at": "2026-12-29T10:00:00+00:00",
             "title": "El precio del aceite de oliva se desploma en origen"},
            {"published_at": "2026-12-29T10:00:00+00:00",
             "title": "Bono Social Térmico 2026: mínimo 50 euros por comunidad"},
        ]
        sig = sources.news_signal(items)
        self.assertEqual(sig["score"], 0.0)
        self.assertEqual(sig["stories"], 0)

    def test_noticias_repetidas_cuentan_como_una_historia(self):
        base = {"published_at": "2026-12-29T10:00:00+00:00",
                "title": "La gasolina encadena doce semanas consecutivas de bajadas"}
        many = [dict(base, title=base["title"] + f" - Medio {i}") for i in range(6)]
        one, six = sources.news_signal([base]), sources.news_signal(many)
        self.assertEqual(one["stories"], 1)
        self.assertEqual(six["stories"], 1)
        self.assertAlmostEqual(one["score"], six["score"], delta=0.05)

    def test_agenda_con_fecha(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "link": "https://a.es/1",
             "source": "Medio A",
             "title": "La rebaja de 20 céntimos del gasóleo entra en vigor el 1 de enero"},
        ]
        today = date(2026, 12, 29)
        out = sources.news_outlook(items, today)
        # La rebaja de diésel no mueve la gasolina.
        self.assertEqual(out["events"], [])

    def test_rebaja_de_gasolina_con_fecha(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "link": "https://a.es/1",
             "source": "Medio A",
             "title": "La rebaja de 10 céntimos de la gasolina entra en vigor el 1 de enero"},
            {"published_at": "2026-12-28T10:00:00+00:00", "link": "https://a.es/2",
             "source": "Medio B",
             "title": "La gasolina tendrá una rebaja de 10 céntimos en enero"},
        ]
        today = date(2026, 12, 29)
        out = sources.news_outlook(items, today)
        self.assertEqual(len(out["events"]), 1)
        ev = out["events"][0]
        self.assertEqual(ev["key"], "rebaja")
        self.assertEqual(ev["date"], "2027-01-01")
        self.assertLess(ev["effect"], 0)
        self.assertEqual(ev["n"], 2)
        a1 = sources.news_adjustment(items, today, 1)
        a14 = sources.news_adjustment(items, today, 14)
        self.assertEqual(a1["events"], 0.0)
        self.assertLess(a14["events"], 0.0)

    def test_recortar_la_rebaja_es_subida(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio A",
             "title": "Almería: bajará la rebaja de gasolina en enero"},
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio B",
             "title": "La gasolina será más cara a partir del 1 de enero: así cambia la rebaja del impuesto sobre hidrocarburos"},
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio C",
             "title": "La gasolina pierde cinco céntimos de ayuda y el diésel conserva los 20 en enero"},
        ]
        today = date(2026, 12, 30)
        out = sources.news_outlook(items, today)
        self.assertEqual(len(out["events"]), 1)
        ev = out["events"][0]
        self.assertEqual(ev["key"], "subida")
        self.assertEqual(ev["date"], "2027-01-01")
        self.assertGreater(ev["effect"], 0)

    def test_diesel_no_mueve_la_gasolina(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio A",
             "title": "Precio del diésel hoy: la rebaja de 20 céntimos está asegurada en enero"},
        ]
        out = sources.news_outlook(items, date(2026, 12, 29))
        self.assertEqual(out["events"], [])
        self.assertEqual(out["rate"], 0.0)

    def test_oferta_con_aviso_alcista_no_es_bajada(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio A",
             "title": "Morgan Stanley alerta de sorpresas alcistas en el petróleo pese al exceso de oferta en 2027"},
        ]
        out = sources.news_outlook(items, date(2026, 12, 29))
        self.assertEqual(out["events"], [])

    def test_mantener_ayuda_o_cartel_no_es_rebaja(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio A",
             "title": "España mantiene las ayudas al gasóleo en enero"},
            {"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio B",
             "title": "El cartel con la rebaja de impuestos será obligatorio desde el 1 de enero"},
        ]
        out = sources.news_outlook(items, date(2026, 12, 30))
        self.assertEqual(out["events"], [])

    def test_subida_de_6_centimos_pesa_mas(self):
        from datetime import date
        items = [{"published_at": "2026-12-29T10:00:00+00:00", "source": "Medio A",
                  "title": "La gasolina subirá 6 céntimos el 1 de enero"}]
        out = sources.news_outlook(items, date(2026, 12, 30))
        self.assertEqual(out["events"][0]["key"], "subida")
        self.assertGreaterEqual(out["events"][0]["effect"], 0.009)

    def test_cifra_anunciada_entra_completa_y_solo_en_su_carburante(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-31T10:00:00+00:00", "source": "Medio A",
             "title": "El precio de la gasolina subirá 6,05 céntimos por litro desde el 1 de enero y el diésel mantendrá su rebaja"},
            {"published_at": "2026-12-31T10:00:00+00:00", "source": "Medio B",
             "title": "La gasolina pierde cinco céntimos de ayuda y el diésel conserva los 20 en enero"},
        ]
        today = date(2026, 12, 31)
        gas = sources.news_adjustment(items, today, 1, fuel="g95e5")
        die = sources.news_adjustment(items, today, 1, fuel="gasoleo-a")
        self.assertAlmostEqual(gas["events"], 0.0605, delta=0.0002)
        self.assertEqual(die["events"], 0.0)
        out_g = sources.news_outlook(items, today, fuel="g95e5")
        self.assertEqual(out_g["events"][0]["key"], "subida")
        self.assertEqual(out_g["events"][0]["fuels"], ["gasolina"])
        self.assertAlmostEqual(out_g["events"][0]["effect"], 0.0605, delta=0.0002)

    def test_rebaja_existente_o_de_otro_pais_no_cuenta(self):
        from datetime import date
        items = [
            {"published_at": "2026-12-31T10:00:00+00:00", "source": "Medio A",
             "title": "Andorra aplicará una rebaja de 15 céntimos por litro al gasóleo y la gasolina en enero"},
            {"published_at": "2026-12-31T10:00:00+00:00", "source": "Medio B",
             "title": "Llenar el depósito en enero seguirá teniendo una rebaja fiscal de 15 céntimos en gasolina y 20 en diésel"},
            {"published_at": "2026-12-31T10:00:00+00:00", "source": "Medio C",
             "title": "Precio del diésel hoy, 28 de diciembre: a 1,60 euros y con la rebaja de 20 céntimos asegurada en enero"},
        ]
        today = date(2026, 12, 30)
        for fuel in ("g95e5", "gasoleo-a"):
            self.assertEqual(sources.news_outlook(items, today, fuel=fuel)["events"], [])
            self.assertEqual(sources.news_adjustment(items, today, 14, fuel=fuel)["events"], 0.0)

    def test_impulso_que_cuentan_los_medios(self):
        from datetime import date, datetime, timezone
        items = [{"published_at": datetime.now(timezone.utc).isoformat(),
                  "title": "Los carburantes encadenan bajadas: el gasóleo pierde "
                           "16 céntimos en el último mes y la gasolina, más de 9"}]
        out = sources.news_outlook(items, date.today())
        self.assertLess(out["rate"], 0.0)
        adj = sources.news_adjustment(items, date.today(), 14)
        self.assertLess(adj["momentum"], 0.0)
        self.assertLess(adj["total"], 0.0)
        self.assertGreaterEqual(adj["total"], -0.06)


class TestVolcadoDesdeHistorico(unittest.TestCase):
    def test_recupera_direccion_y_municipio(self):
        import gzip
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        from app import station_model

        def dia(n, con_dir):
            out = {}
            for i in range(150):
                d = {"prov": "28", "ccaa": "13", "rotulo": f"MARCA {i}",
                     "lat": 40.0 + i / 1000, "lng": -3.7, "p": {"g95e5": 1.5}}
                if con_dir:
                    d.update({"direccion": f"CALLE {i}", "localidad": "MADRID",
                              "cp": "28001", "horario": "L-D: 24H"})
                out[str(i)] = d
            return out

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for name, data in (("2026-12-23.json.gz", dia(1, False)),
                               ("2026-12-24.json.gz", dia(2, False))):
                with gzip.open(p / name, "wt", encoding="utf-8") as fh:
                    json.dump(data, fh)
            with mock.patch.object(station_model, "HIST_DIR", p):
                sin = sources._dump_from_hist()
                self.assertEqual(sin["ListaEESSPrecio"][0]["Dirección"], "")
            with gzip.open(p / "2026-12-24.json.gz", "wt", encoding="utf-8") as fh:
                json.dump(dia(2, True), fh)
            with mock.patch.object(station_model, "HIST_DIR", p):
                con = sources._dump_from_hist()
            it = con["ListaEESSPrecio"][0]
            self.assertEqual(it["Dirección"], "CALLE 0")
            self.assertEqual(it["Municipio"], "MADRID")
            self.assertEqual(it["C.P."], "28001")


if __name__ == "__main__":
    unittest.main()
