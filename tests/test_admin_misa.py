import os
import sys
import tempfile
import unittest

_TMP = tempfile.mkdtemp(prefix="parqueo_test_")
os.environ.setdefault("PARQUEO_DB_PATH", os.path.join(_TMP, "test_misa.db"))
os.environ["ADMIN_PASSWORD"] = "clave-de-prueba"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402
from db import get_conn, init_db  # noqa: E402

F1, F2 = "2026-12-06", "2026-12-13"
REGISTROS = [
    ("Ana", "Uno", "(305)-555-0001", F1, "1030"),
    ("Beto", "Dos", "(305)-555-0002", F1, "1330"),
    ("Carla", "Tres", "(305)-555-0003", F2, "1030"),
    ("Ana", "Cuatro", "(305)-555-0004", F2, "1900"),
]


class AdminMisaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        conn = get_conn()
        conn.execute("DELETE FROM registros")
        for n, a, c, f, m in REGISTROS:
            conn.execute("INSERT INTO registros (nombre, apellido, celular, fecha, misa) VALUES (?,?,?,?,?)",
                         (n, a, c, f, m))
        conn.commit()
        conn.close()

    def setUp(self):
        self.client = app.test_client()
        self.client.post("/admin/login", data={"password": "clave-de-prueba"})

    def pagina(self, **params):
        r = self.client.get("/admin", query_string=params)
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_filtro_misa(self):
        html = self.pagina(misa="1030")
        self.assertIn("555-0001", html)
        self.assertIn("555-0003", html)
        self.assertNotIn("555-0002", html)
        self.assertNotIn("555-0004", html)

    def test_misa_con_fecha_y_q(self):
        html = self.pagina(misa="1030", fecha=F2)
        self.assertIn("555-0003", html)
        self.assertNotIn("555-0001", html)
        html = self.pagina(misa="1900", q="ana")
        self.assertIn("555-0004", html)
        self.assertNotIn("555-0001", html)
        html = self.pagina(misa="1030", q="ana", fecha=F2)
        self.assertIn("No se encontraron", html)

    def test_misa_invalida_se_ignora(self):
        for v in ("9999", "E999", "Eabc", "<x>"):
            html = self.pagina(misa=v)
            for n in ("0001", "0002", "0003", "0004"):
                self.assertIn("555-" + n, html, v)

    def test_asistencia_conserva_misa(self):
        self.pagina()
        with self.client.session_transaction() as s:
            csrf = s["csrf"]
        conn = get_conn()
        rid = conn.execute("SELECT id FROM registros WHERE celular='(305)-555-0001'").fetchone()["id"]
        conn.close()
        r = self.client.post(f"/admin/asistencia/{rid}",
                             data={"csrf": csrf, "fecha": "", "q": "", "misa": "1030", "asistio": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("misa=1030", r.headers["Location"])


if __name__ == "__main__":
    unittest.main()
