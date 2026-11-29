import os
import re
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("PARQUEO_DB_PATH", Path(__file__).parent / "parqueo.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

CUPO_MAXIMO = 12
MESES_ADELANTE = 3

# Misas dominicales fijas. Las misas especiales usan la clave "E<id>".
MISAS = {
    "1030": "10:00 AM",  # la clave "1030" se conserva para no tocar los registros ya guardados
    "1330": "1:30 PM",
    "1900": "7:00 PM",
}


def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrar_registros(conn):
    """Las bases creadas antes de las misas especiales tienen un CHECK que solo
    admite los 3 horarios dominicales. Se reconstruye la tabla sin ese CHECK."""
    fila = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='registros'"
    ).fetchone()
    if fila is None or "CHECK" not in (fila["sql"] or "").upper():
        return
    viejas = {c["name"] for c in conn.execute("PRAGMA table_info(registros)")}
    copiar = ["id", "nombre", "apellido", "celular", "fecha", "misa", "creado"]
    copiar += [c for c in ("asistio", "acepta_whatsapp") if c in viejas]
    lista = ", ".join(copiar)
    conn.executescript(
        f"""
        BEGIN;
        CREATE TABLE registros_nueva (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            apellido TEXT NOT NULL,
            celular TEXT NOT NULL,
            fecha TEXT NOT NULL,
            misa TEXT NOT NULL,
            creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            asistio INTEGER,
            acepta_whatsapp INTEGER NOT NULL DEFAULT 1,
            UNIQUE(fecha, misa, celular)
        );
        INSERT INTO registros_nueva ({lista})
            SELECT {lista} FROM registros;
        DROP TABLE registros;
        ALTER TABLE registros_nueva RENAME TO registros;
        COMMIT;
        """
    )


def _asegurar_columna_asistio(conn):
    """asistio: NULL = sin marcar, 1 = asistio, 0 = no asistio."""
    columnas = [c["name"] for c in conn.execute("PRAGMA table_info(registros)")]
    if "asistio" not in columnas:
        conn.execute("ALTER TABLE registros ADD COLUMN asistio INTEGER")


def _migrar_formato_celular(conn):
    """Reescribe registros.celular al formato (305)-555-0123. Idempotente; omite numeros
    invalidos y filas cuya actualizacion chocaria con UNIQUE(fecha, misa, celular)."""
    for r in conn.execute("SELECT id, celular FROM registros").fetchall():
        d = re.sub(r"\D", "", r["celular"] or "")
        if len(d) == 11 and d.startswith("1"):
            d = d[1:]
        if len(d) != 10 or d.startswith("1"):
            continue
        nuevo = f"({d[:3]})-{d[3:6]}-{d[6:]}"
        if nuevo == r["celular"]:
            continue
        try:
            conn.execute("UPDATE registros SET celular=? WHERE id=?", (nuevo, r["id"]))
        except sqlite3.IntegrityError:
            pass


def init_db():
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            apellido TEXT NOT NULL,
            celular TEXT NOT NULL,
            fecha TEXT NOT NULL,
            misa TEXT NOT NULL,
            creado TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            asistio INTEGER,
            UNIQUE(fecha, misa, celular)
        );
        CREATE TABLE IF NOT EXISTS config (
            clave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS misas_especiales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            hora TEXT NOT NULL,
            descripcion TEXT NOT NULL DEFAULT '',
            cupo INTEGER NOT NULL DEFAULT 12 CHECK(cupo BETWEEN 1 AND 50)
        );
        CREATE TABLE IF NOT EXISTS recordatorios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registro_id INTEGER NOT NULL,
            tipo TEXT NOT NULL DEFAULT 'misa',
            fecha TEXT,
            misa TEXT,
            telefono TEXT,
            estado TEXT NOT NULL,
            wa_message_id TEXT,
            error TEXT,
            enviado_en TEXT,
            UNIQUE(registro_id, tipo)
        );
        CREATE TABLE IF NOT EXISTS whatsapp_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recibido TEXT NOT NULL DEFAULT (datetime('now')),
            tipo TEXT NOT NULL,
            wamid TEXT,
            status TEXT,
            timestamp TEXT,
            recipient_id TEXT,
            error_code INTEGER,
            error_title TEXT,
            error_details TEXT,
            from_number TEXT,
            msg_type TEXT,
            text_body TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_whatsapp_events_wamid ON whatsapp_events(wamid);
        """
    )
    _migrar_registros(conn)
    columnas = [c["name"] for c in conn.execute("PRAGMA table_info(registros)")]
    if "acepta_whatsapp" not in columnas:
        conn.execute("ALTER TABLE registros ADD COLUMN acepta_whatsapp INTEGER NOT NULL DEFAULT 1")
    _asegurar_columna_asistio(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_registros_turno ON registros(fecha, misa)")
    _migrar_formato_celular(conn)
    conn.commit()
    conn.close()
