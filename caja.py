"""Tablero de control (RF-26) y corte de caja diario (RF-06)."""
from datetime import date, datetime
from decimal import Decimal

import validar
from ventas import FORMAS_PAGO


class CajaError(Exception):
    """Error de validación o de regla de negocio del corte de caja."""


def tablero(cur):
    """Indicadores del día: ventas, órdenes abiertas, tiempo promedio de entrega y alertas."""
    r = {}
    cur.execute("""SELECT COUNT(*) AS n, COALESCE(SUM(total), 0) AS total FROM v_venta_total WHERE fecha::date = CURRENT_DATE""")
    r["ventas_hoy"] = cur.fetchone()
    cur.execute("""SELECT forma_pago, COALESCE(SUM(total), 0) AS total FROM v_venta_total
                    WHERE fecha::date = CURRENT_DATE GROUP BY forma_pago ORDER BY forma_pago""")
    r["por_pago"] = cur.fetchall()
    cur.execute("""SELECT estatus, COUNT(*) AS n FROM orden_trabajo WHERE estatus IN ('abierta','en_proceso','terminada')
                    GROUP BY estatus""")
    r["ordenes"] = {f["estatus"]: f["n"] for f in cur.fetchall()}
    cur.execute("""SELECT EXTRACT(EPOCH FROM AVG(fecha_entrega - fecha_ingreso)) / 3600.0 AS horas, COUNT(*) AS n FROM orden_trabajo
                    WHERE estatus = 'entregada' AND fecha_entrega IS NOT NULL""")
    t = cur.fetchone()
    r["entrega_horas"] = float(t["horas"]) if t["horas"] is not None else None
    r["entregadas"] = t["n"]
    cur.execute("SELECT COUNT(*) AS n FROM v_alerta_reabasto")
    r["reabasto_n"] = cur.fetchone()["n"]
    cur.execute("SELECT codigo, nombre, stock_actual, stock_minimo FROM v_alerta_reabasto ORDER BY stock_actual - stock_minimo, nombre LIMIT 6")
    r["reabasto"] = cur.fetchall()
    # Alerta de existencias: agotados primero y después los que están en el stock mínimo
    cur.execute("""SELECT COUNT(*) FILTER (WHERE stock_actual = 0) AS agotados,
                          COUNT(*) FILTER (WHERE stock_actual > 0) AS minimo FROM v_alerta_reabasto""")
    n = cur.fetchone()
    r["agotados_n"], r["minimo_n"] = n["agotados"], n["minimo"]
    cur.execute("""SELECT codigo, nombre, stock_actual, stock_minimo, (stock_actual = 0) AS agotado FROM v_alerta_reabasto
                    ORDER BY (stock_actual = 0) DESC, stock_actual - stock_minimo, nombre LIMIT 8""")
    r["alertas"] = cur.fetchall()

    cur.execute("SELECT estado, COUNT(*) AS n FROM v_semaforo_desgaste GROUP BY estado")
    r["semaforo"] = {f["estado"]: f["n"] for f in cur.fetchall()}
    cur.execute("SELECT COUNT(*) AS n FROM entrega WHERE estatus = 'pendiente'")
    r["entregas_pendientes"] = cur.fetchone()["n"]
    cur.execute("""SELECT d::date AS dia, COALESCE(SUM(t.total), 0) AS total
                     FROM generate_series(CURRENT_DATE - 6, CURRENT_DATE, interval '1 day') d
                     LEFT JOIN v_venta_total t ON t.fecha::date = d::date GROUP BY d ORDER BY d""")
    r["semana"] = cur.fetchall()
    return r


def fecha_valida(texto):
    """Interpreta la fecha del corte (aaaa-mm-dd). Vacío = hoy. No acepta fechas futuras."""
    if not (texto or "").strip():
        return date.today()
    try:
        f = datetime.strptime(texto.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise CajaError("La fecha debe tener el formato aaaa-mm-dd.")
    if f > date.today():
        raise CajaError("No se puede hacer el corte de una fecha futura.")
    if f.year < 2020:
        raise CajaError("La fecha es demasiado antigua.")
    return f


def corte(cur, fecha):
    """Totales de un día por forma de pago, número de ventas y cambio entregado."""
    cur.execute("""SELECT forma_pago, COUNT(*) AS ventas, COALESCE(SUM(total), 0) AS total
                     FROM v_venta_total WHERE fecha::date = %s GROUP BY forma_pago""", (fecha,))
    por = {f["forma_pago"]: f for f in cur.fetchall()}
    filas = [{"forma_pago": fp, "ventas": por[fp]["ventas"] if fp in por else 0,
              "total": por[fp]["total"] if fp in por else Decimal("0.00")} for fp in FORMAS_PAGO]
    total = sum((f["total"] for f in filas), Decimal("0.00"))
    cur.execute("""SELECT COALESCE(SUM(cambio), 0) AS cambio, COALESCE(SUM(monto_recibido), 0) AS recibido
                     FROM venta WHERE fecha::date = %s AND forma_pago = 'efectivo'""", (fecha,))
    ef = cur.fetchone()
    efectivo = next(f["total"] for f in filas if f["forma_pago"] == "efectivo")
    cur.execute("SELECT * FROM corte_caja WHERE fecha = %s ORDER BY id_corte DESC", (fecha,))
    return {"fecha": fecha, "filas": filas, "total": total, "ventas": sum(f["ventas"] for f in filas),
            "efectivo": efectivo, "recibido": ef["recibido"], "cambio": ef["cambio"], "cortes": cur.fetchall()}


def registrar_corte(conn, id_usuario, fecha, efectivo_contado, observaciones=""):
    """Guarda el cierre del día comparando el efectivo contado contra el que indica el sistema."""
    contado = validar.importe(efectivo_contado, "El efectivo contado", CajaError, maximo=Decimal("9999999.99"))
    obs = validar.libre(observaciones, "Las observaciones", CajaError, 300)
    cur = conn.cursor()
    try:
        c = corte(cur, fecha)
        if not c["ventas"]:
            raise CajaError("No hay ventas registradas el %s: no hay nada que cortar." % fecha.strftime("%d/%m/%Y"))
        dif = contado - c["efectivo"]
        cur.execute("""INSERT INTO corte_caja (fecha, id_usuario, total_sistema, efectivo_sistema, efectivo_contado, diferencia, observaciones)
                       VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id_corte""",
                    (fecha, id_usuario, c["total"], c["efectivo"], contado, dif, obs))
        idc = cur.fetchone()["id_corte"]
        conn.commit()
        return idc
    except Exception:
        conn.rollback()
        raise


def historial(cur, limite=60):
    cur.execute("""SELECT c.*, u.nombre_completo AS cajero FROM corte_caja c JOIN usuario u ON u.id_usuario = c.id_usuario
                    ORDER BY c.fecha DESC, c.id_corte DESC LIMIT %s""", (limite,))
    return cur.fetchall()
