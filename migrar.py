"""Actualiza una base de datos creada con una versión anterior del esquema. Es seguro ejecutarlo varias veces.

Agrega: ficha de refacciones (marca, características, compatibilidad, ubicación) y, en ventas, el efectivo
recibido y el cambio entregado. Se ejecuta automáticamente desde iniciar.bat y cargar_datos.bat.
"""
import os

import db
import fichas

SPRINT45 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db", "sprint4_5.sql")

CAMBIOS = [
    "ALTER TABLE producto ADD COLUMN IF NOT EXISTS marca VARCHAR(50)",
    "ALTER TABLE producto ADD COLUMN IF NOT EXISTS descripcion VARCHAR(300)",
    "ALTER TABLE producto ADD COLUMN IF NOT EXISTS compatibilidad VARCHAR(200)",
    "ALTER TABLE producto ADD COLUMN IF NOT EXISTS ubicacion VARCHAR(30)",
    "ALTER TABLE producto ALTER COLUMN compatibilidad TYPE VARCHAR(1000)",
    "ALTER TABLE venta ADD COLUMN IF NOT EXISTS monto_recibido NUMERIC(12,2) CHECK (monto_recibido >= 0)",
    "ALTER TABLE venta ADD COLUMN IF NOT EXISTS cambio NUMERIC(12,2) CHECK (cambio >= 0)",
]


def aplicar(conn):
    cur = conn.cursor()
    for sql in CAMBIOS:
        cur.execute(sql)
    with open(SPRINT45, encoding="utf-8") as f:
        cur.execute(f.read())   # tablas de los Sprints 4 y 5 (idempotente)
    conn.commit()
    fichas.completar(conn)


if __name__ == "__main__":
    c = db.conectar()
    aplicar(c)
    c.close()
    print("Base de datos al día.")
