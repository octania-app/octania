import unittest

from fastapi.testclient import TestClient

from app import server


class EmpresaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(server.app)

    def test_paginas_para_empresas(self):
        for path, marker in (
            ("/static/empresas.html", "Pide el piloto"),
            ("/static/condiciones-empresa.html", "Condiciones para empresas"),
            ("/static/seguridad.html", "Seguridad y datos"),
        ):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn(marker, r.text)
            self.assertIn("OctanIA", r.text)

    def test_index_con_modo_empresa(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        for marker in ("empresa.js", 'id="empresa"', "Modo empresa", "empresas.html",
                       "seguridad.html", "octania-empresa-v1", "empCalcForm", "empAlertList"):
            self.assertIn(marker, r.text)

    def test_empresa_js(self):
        r = self.client.get("/static/empresa.js")
        self.assertEqual(r.status_code, 200)
        for marker in ("OctanIAEmpresa", "octania-empresa-v1", "parseRefuelCsv",
                       "gasoleoReport", "savingCalc", "consumptionSegments"):
            self.assertIn(marker, r.text)

    def test_sw_version_y_empresa(self):
        r = self.client.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("static/empresa.js", r.text)
        self.assertIn('VERSION = "octania-v21"', r.text)

    def test_legales_y_contacto_mencionan_empresa(self):
        for path in ("/static/privacidad.html", "/static/cookies.html",
                     "/static/aviso-legal.html", "/static/contacto.html"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertIn("empresas.html", r.text)
        self.assertIn("octania-empresa-v1",
                      self.client.get("/static/privacidad.html").text)
        self.assertIn("octania-empresa-v1",
                      self.client.get("/static/cookies.html").text)
        self.assertIn("Quiero probar OctanIA Empresa (piloto)",
                      self.client.get("/static/contacto.html").text)


if __name__ == "__main__":
    unittest.main()
