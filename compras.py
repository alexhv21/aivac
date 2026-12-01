"""Proveedores y compras: cada compra registra sus partidas como entradas de inventario (RF-07, RF-10)."""
from decimal import Decimal

import buscar
import validar


class CompraError(Exception):
    """Error de validación o de regla de negocio de proveedores y compras."""


def listar_proveedores(cur, texto=""):
    def consulta(q):
        cond, params = buscar.condicion(["p.nombre", "p.telefono"], q)
        cur.execute("""SELECT p.id_proveedor, p.nombre, p.telefono,
                              (SELECT COUNT(*) FROM producto x WHERE x.id_proveedor = p.id_proveedor) AS productos,
                              (SELECT COUNT(*) FROM compra c WHERE c.id_proveedor = p.id_proveedor) AS compras
                         FROM proveedor p WHERE """ + cond + " ORDER BY p.nombre", params)
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["nombre", "telefono"])


def obtener_proveedor(cur, id_proveedor):
    cur.execute("SELECT * FROM proveedor WHERE id_proveedor = %s", (id_proveedor,))
    return cur.fetchone()


def guardar_proveedor(conn, datos, id_proveedor=None):
    nombre = validar.texto(datos.get("nombre"), "El nombre del proveedor", CompraError, obligatorio=True, minimo=3, maximo=100)
    tel = validar.telefono(datos.get("telefono"), "El teléfono", CompraError)
    cur = conn.cursor()
    try:
        cur.execute("SELECT id_proveedor FROM proveedor WHERE lower(nombre) = lower(%s)", (nombre,))
        otro = cur.fetchone()
        if otro and otro["id_proveedor"] != id_proveedor:
            raise CompraError("Ya existe un proveedor con ese nombre.")
        if id_proveedor is None:
            cur.execute("INSERT INTO proveedor (nombre, telefono) VALUES (%s,%s) RETURNING id_proveedor", (nombre, tel))
            id_proveedor = cur.fetchone()["id_proveedor"]
        else:
            cur.execute("UPDATE proveedor SET nombre=%s, telefono=%s WHERE id_proveedor=%s", (nombre, tel, id_proveedor))
            if cur.rowcount == 0:
                raise CompraError("El proveedor no existe.")
        conn.commit()
        return id_proveedor
    except Exception:
        conn.rollback()
        raise


def _partidas(partidas):
    if not isinstance(partidas, list) or not partidas:
        raise CompraError("Agregue al menos una refacción a la compra.")
    if len(partidas) > 100:
        raise CompraError("Una compra no puede tener más de 100 partidas.")
    vistas, limpias = set(), []
    for p in partidas:
        if not isinstance(p, dict):
            raise CompraError("Partida no válida.")
        idp = validar.entero(p.get("id_producto"), "La refacción", CompraError, 1, 2147483647)
        if idp in vistas:
            raise CompraError("Una refacción aparece repetida en la compra; sume las cantidades en una sola partida.")
        vistas.add(idp)
        cant = validar.entero(p.get("cantidad"), "La cantidad", CompraError, 1, 100000)
        costo = validar.importe(p.get("costo"), "El costo unitario", CompraError, maximo=Decimal("9999999.99"))
        limpias.append({"id_producto": idp, "cantidad": cant, "costo": costo})
    return limpias


def registrar_compra(conn, id_usuario, id_proveedor, partidas, referencia="", observaciones="", actualizar_costo=True):
    """Registra la compra completa y la entrada de cada refacción; todo o nada."""
    id_proveedor = validar.entero(id_proveedor, "El proveedor", CompraError, 1, 2147483647)
    ref = validar.texto(referencia, "La referencia", CompraError, maximo=40, patron=validar.PAT_REFERENCIA,
                        ayuda=" (use letras, números, punto, guion y /)")
    obs = validar.libre(observaciones, "Las observaciones", CompraError, 300)
    partidas = _partidas(partidas)
    cur = conn.cursor()
    try:
        cur.execute("SELECT 1 FROM proveedor WHERE id_proveedor = %s", (id_proveedor,))
        if cur.fetchone() is None:
            raise CompraError("El proveedor seleccionado no existe.")
        cur.execute("INSERT INTO compra (id_proveedor, id_usuario, referencia, observaciones) VALUES (%s,%s,%s,%s) RETURNING id_compra",
                    (id_proveedor, id_usuario, ref, obs))
        idc = cur.fetchone()["id_compra"]
        for p in partidas:
            cur.execute("SELECT 1 FROM producto WHERE id_producto = %s FOR UPDATE", (p["id_producto"],))
            if cur.fetchone() is None:
                raise CompraError("Una de las refacciones ya no existe en el catálogo.")
            cur.execute("INSERT INTO detalle_compra (id_compra, id_producto, cantidad, costo_unitario) VALUES (%s,%s,%s,%s)",
                        (idc, p["id_producto"], p["cantidad"], p["costo"]))
            cur.execute("""INSERT INTO movimiento_inventario (id_producto, id_usuario, tipo, cantidad, referencia)
                           VALUES (%s,%s,'entrada',%s,%s)""", (p["id_producto"], id_usuario, p["cantidad"], "COMPRA-%d" % idc))
            if actualizar_costo:
                cur.execute("UPDATE producto SET precio_compra = %s WHERE id_producto = %s", (p["costo"], p["id_producto"]))
        conn.commit()
        return idc
    except Exception:
        conn.rollback()
        raise


def listar_compras(cur, texto=""):
    def consulta(q):
        cond, params = buscar.condicion(["pr.nombre", "c.referencia", "'c-' || lpad(c.id_compra::text, 5, '0')"], q)
        cur.execute("""SELECT c.id_compra, c.fecha, c.referencia, pr.nombre AS proveedor, u.nombre_completo AS usuario,
                              'c-' || lpad(c.id_compra::text, 5, '0') AS folio,
                              COALESCE((SELECT SUM(d.cantidad * d.costo_unitario) FROM detalle_compra d WHERE d.id_compra = c.id_compra), 0) AS total
                         FROM compra c JOIN proveedor pr ON pr.id_proveedor = c.id_proveedor JOIN usuario u ON u.id_usuario = c.id_usuario
                        WHERE """ + cond + " ORDER BY c.fecha DESC, c.id_compra DESC", params)
        return cur.fetchall()
    return buscar.con_respaldo(consulta, texto, ["folio", "proveedor", "referencia"])


def obtener_compra(cur, id_compra):
    cur.execute("""SELECT c.*, pr.nombre AS proveedor, u.nombre_completo AS usuario FROM compra c
                     JOIN proveedor pr ON pr.id_proveedor = c.id_proveedor JOIN usuario u ON u.id_usuario = c.id_usuario
                    WHERE c.id_compra = %s""", (id_compra,))
    cab = cur.fetchone()
    if cab is None:
        return None, [], Decimal(0)
    cur.execute("""SELECT p.codigo, p.nombre, d.cantidad, d.costo_unitario, d.cantidad * d.costo_unitario AS subtotal
                     FROM detalle_compra d JOIN producto p ON p.id_producto = d.id_producto WHERE d.id_compra = %s ORDER BY d.id_detalle""", (id_compra,))
    filas = cur.fetchall()
    return cab, filas, sum((f["subtotal"] for f in filas), Decimal(0))
