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
                       "seguridad.html", "octania-empresa-v1", "empCalcForm", "empAlertList",
                       "cuenta.js", "firebase_config.js", 'id="empCuenta"',
                       "empCuentaCorreo", "empCuentaClave", "45 días"):
            self.assertIn(marker, r.text)

    def test_empresa_js(self):
        r = self.client.get("/static/empresa.js")
        self.assertEqual(r.status_code, 200)
        for marker in ("OctanIAEmpresa", "octania-empresa-v1", "parseRefuelCsv",
                       "gasoleoReport", "savingCalc", "consumptionSegments",
                       "mergeStores", "applyStore", "clearStore", "onSave"):
            self.assertIn(marker, r.text)

    def test_cuenta_js(self):
        r = self.client.get("/static/cuenta.js")
        self.assertEqual(r.status_code, 200)
        for marker in ("OctanIAEmpresa", "TTL_DAYS = 45", "signInWithEmailAndPassword",
                       "createUserWithEmailAndPassword", "sendPasswordResetEmail",
                       "expireAt", "empresas", "firebase-auth", "firebase-firestore",
                       "octania-empresa-owner-v1"):
            self.assertIn(marker, r.text)

    def test_config_firebase_desde_entorno(self):
        from scripts import build_static
        self.assertIsNone(build_static.firebase_config_js({}))
        cfg = ('{"apiKey":"k","authDomain":"p.firebaseapp.com","projectId":"p",'
               '"appId":"1:2:web:3","messagingSenderId":"2","storageBucket":"p.appspot.com"}')
        js = build_static.firebase_config_js({"OCTANIA_FIREBASE_CONFIG": cfg})
        self.assertIn("window.OCTANIA_FIREBASE =", js)
        self.assertIn('"projectId": "p"', js)
        js2 = build_static.firebase_config_js({
            "OCTANIA_FIREBASE_API_KEY": "k", "OCTANIA_FIREBASE_AUTH_DOMAIN": "p.firebaseapp.com",
            "OCTANIA_FIREBASE_PROJECT_ID": "p", "OCTANIA_FIREBASE_APP_ID": "1:2:web:3"})
        self.assertIn('"appId": "1:2:web:3"', js2)

    def test_sw_version_y_empresa(self):
        r = self.client.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("static/empresa.js", r.text)
        self.assertIn("static/cuenta.js", r.text)
        self.assertIn("static/firebase_config.js", r.text)
        self.assertIn('VERSION = "octania-v25"', r.text)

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
