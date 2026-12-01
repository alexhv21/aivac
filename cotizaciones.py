"""Cotizaciones sin timbrado fiscal (RF-05, HU-05). Congelan los precios del momento y se pueden convertir en venta."""
from datetime import timedelta
from decimal import Decimal

import buscar
import validar
import ventas


class CotizacionError(Exception):
    """Error de validación o de regla de negocio de cotizaciones."""


def crear(conn, id_usuario, id_cliente, partidas, vigencia_dias=15, observaciones=""):
    E = CotizacionError
    try:
        partidas = ventas._validar_partidas(partidas)
    except ventas.VentaError as e:
        raise E(str(e).replace("venta", "cotización"))
    vig = validar.entero(vigencia_dias, "La vigencia", E, 1, 90, obligatorio=False, defecto=15)
    obs = validar.libre(observaciones, "Las observaciones", E, 300)
    idc = validar.entero(id_cliente, "El cliente", E, 1, 2147483647, obligatorio=False)
    cur = conn.cursor()
    try:
        if idc:
            cur.execute("SELECT 1 FROM cliente WHERE id_cliente = %s", (idc,))
            if cur.fetchone() is None:
                raise E("El cliente seleccionado no existe.")
        cur.execute("INSERT INTO cotizacion (id_cliente, id_usuario, vigencia_dias, observaciones) VALUES (%s,%s,%s,%s) RETURNING id_cotizacion",
                    (idc, id_usuario, vig, obs))
        idq = cur.fetchone()["id_cotizacion"]
        for p in partidas:
            if p["tipo"] == "producto":
                cur.execute("SELECT precio_venta FROM producto WHERE id_producto = %s", (p["id"],))
                f = cur.fetchone()
                if f is None:
                    raise E("Una de las refacciones ya no existe en el catálogo.")
                cur.execute("INSERT INTO detalle_cotizacion (id_cotizacion, id_producto, cantidad, precio_unitario) VALUES (%s,%s,%s,%s)",
                            (idq, p["id"], p["cantidad"], f["precio_venta"]))
            else:
                cur.execute("SELECT precio_base FROM servicio WHERE id_servicio = %s", (p["id"],))
                f = cur.fetchone()
                if f is None:
                    raise E("Uno de los servicios ya no existe en el catálogo.")
                cur.execute("INSERT INTO detalle_cotizacion (id_cotizacion, id_servicio, cantidad, precio_unitario) VALUES (%s,%s,%s,%s)",
                            (idq, p["id"], p["cantidad"], f["precio_base"]))
        conn.commit()
        return idq
    except Exception:
        conn.rollback()
        raise


def listar(cur, texto=""):
    def consulta(q):
        cond, params = buscar.condicion(["COALESCE(c.nombre, 'público en general')", "'q-' || lpad(q.id_cotizacion::text, 5, '0')", "q.estatus"], q)
        cur.execute("""SELECT q.id_cotizacion, q.fecha, q.estatus, q.vigencia_dias, COALESCE(c.nombre, 'Público en general') AS cliente,
                              'q-' || lpad(q.id_cotizacion::text, 5, '0') AS folio,
                              (q.fecha + q.vigencia_dias * interval '1 day') < now() AS vencida,
                              COALESCE((SELECT SUM(d.cantidad * d.precio_unitario) FROM detalle_cotizacion d WHERE d.id_cotizacion = q.id_cotizacion), 0) AS total
                         FROM cotizacion q LEFT JOIN cliente c ON c.id_cliente = q.id_cliente
                        WHERE """ + cond + " ORDER BY q.fecha DESC, q.id_cotizacion DESC", params)
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["folio", "cliente", "estatus"])


def obtener(cur, id_cotizacion):
    cur.execute("""SELECT q.*, COALESCE(c.nombre, 'Público en general') AS cliente, u.nombre_completo AS atendio,
                          (q.fecha + q.vigencia_dias * interval '1 day') AS vence,
                          (q.fecha + q.vigencia_dias * interval '1 day') < now() AS vencida
                     FROM cotizacion q JOIN usuario u ON u.id_usuario = q.id_usuario LEFT JOIN cliente c ON c.id_cliente = q.id_cliente
                    WHERE q.id_cotizacion = %s""", (id_cotizacion,))
    cab = cur.fetchone()
    if cab is None:
        return None, [], Decimal(0)
    cur.execute("""SELECT d.id_producto, d.id_servicio, COALESCE(p.nombre, s.nombre) AS concepto, d.cantidad, d.precio_unitario,
                          d.cantidad * d.precio_unitario AS subtotal
                     FROM detalle_cotizacion d LEFT JOIN producto p ON p.id_producto = d.id_producto
                     LEFT JOIN servicio s ON s.id_servicio = d.id_servicio WHERE d.id_cotizacion = %s ORDER BY d.id_detalle""", (id_cotizacion,))
    filas = cur.fetchall()
    return cab, filas, sum((f["subtotal"] for f in filas), Decimal(0))


def cancelar(conn, id_cotizacion):
    cur = conn.cursor()
    try:
        cur.execute("SELECT estatus FROM cotizacion WHERE id_cotizacion = %s FOR UPDATE", (id_cotizacion,))
        c = cur.fetchone()
        if c is None:
            raise CotizacionError("La cotización no existe.")
        if c["estatus"] != "vigente":
            raise CotizacionError("Solo se pueden cancelar cotizaciones vigentes.")
        cur.execute("UPDATE cotizacion SET estatus = 'cancelada' WHERE id_cotizacion = %s", (id_cotizacion,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def convertir_en_venta(conn, id_usuario, id_cotizacion, forma_pago, monto_recibido=None):
    """Cobra la cotización como venta (a precios vigentes y verificando existencias) y la marca como convertida."""
    cab, filas, _ = obtener(conn.cursor(), id_cotizacion)
    if cab is None:
        raise CotizacionError("La cotización no existe.")
    if cab["estatus"] != "vigente":
        raise CotizacionError("La cotización ya no está vigente (%s)." % cab["estatus"])
    if cab["vencida"]:
        raise CotizacionError("La cotización venció el %s. Genere una nueva." % cab["vence"].strftime("%d/%m/%Y"))
    partidas = [{"tipo": "producto" if f["id_producto"] else "servicio", "id": f["id_producto"] or f["id_servicio"], "cantidad": f["cantidad"]}
                for f in filas]
    if forma_pago == "efectivo" and monto_recibido in (None, ""):
        raise CotizacionError("Indique cuánto efectivo recibió del cliente para calcular el cambio.")
    try:
        return ventas.registrar_venta(conn, id_usuario, cab["id_cliente"], forma_pago, partidas, monto_recibido, id_cotizacion=id_cotizacion)
    except ventas.VentaError as e:
        raise CotizacionError(str(e))
