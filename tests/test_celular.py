import os
import sys
import tempfile
import unittest
from unittest import mock

_TMP = tempfile.mkdtemp(prefix="parqueo_test_")
os.environ.setdefault("PARQUEO_DB_PATH", os.path.join(_TMP, "test_celular.db"))
os.environ["ADMIN_PASSWORD"] = "clave-de-prueba"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
from app import app, normalizar_celular, domingos_disponibles  # noqa: E402
import whatsapp  # noqa: E402


class NormalizarCelularTest(unittest.TestCase):
    def test_formatos_validos(self):
        for v in ("3055550123", "(305) 555-0123", "+1 305 555 0123", "(305)-555-0123"):
            self.assertEqual(normalizar_celular(v), "(305)-555-0123", v)

    def test_invalidos(self):
        self.assertIsNone(normalizar_celular("1305555012"))
        self.assertIsNone(normalizar_celular("305555012"))
        self.assertIsNone(normalizar_celular(""))
        self.assertIsNone(normalizar_celular(None))

    def test_whatsapp_acepta_formato_nuevo(self):
        self.assertEqual(whatsapp.normalizar_telefono("(305)-555-0123"), "13055550123")


class MigracionCelularTest(unittest.TestCase):
    def test_migracion_idempotente(self):
        ruta = os.path.join(tempfile.mkdtemp(prefix="parqueo_mig_"), "mig.db")
        with mock.patch.object(db, "DB_PATH", ruta):
            db.init_db()
            conn = db.get_conn()
            for c in ("(305) 555-0123", "3055550124", "123"):
                conn.execute("INSERT INTO registros (nombre, apellido, celular, fecha, misa) "
                             "VALUES ('a','b',?, '2026-12-06','1030')", (c,))
            conn.commit()
            conn.close()
            db.init_db()
            db.init_db()
            conn = db.get_conn()
            cels = [r["celular"] for r in conn.execute("SELECT celular FROM registros ORDER BY id")]
            conn.close()
        self.assertEqual(cels, ["(305)-555-0123", "(305)-555-0124", "123"])


class RegistroPublicoTest(unittest.TestCase):
    def test_celular_con_1_se_rechaza(self):
        db.init_db()
        client = app.test_client()
        fecha = domingos_disponibles()[0].isoformat()
        r = client.post("/registrar", data={
            "nombre": "Ana", "apellido": "Ruiz", "celular": "1305555012",
            "misa": "1030", "fechas": [fecha]})
        self.assertEqual(r.status_code, 200)
        self.assertIn("no puede empezar con 1", r.get_data(as_text=True))
        conn = db.get_conn()
        n = conn.execute("SELECT COUNT(*) FROM registros WHERE nombre='Ana' AND apellido='Ruiz'").fetchone()[0]
        conn.close()
        self.assertEqual(n, 0)


if __name__ == "__main__":
    unittest.main()
