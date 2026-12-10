"""Utilidades comunes de las pruebas: conexión a la BD de pruebas y restauración del estado inicial."""
import os
import sys

os.environ.setdefault("AIVAC_AUTO_RECORDATORIOS", "0")   # las pruebas no arrancan el hilo automático

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402

_STOCK_INICIAL = {}
_MINIMO_INICIAL = {}
_KM_INICIAL = {}


def conn():
    return db.conectar()


def guardar_stock_inicial():
    if _STOCK_INICIAL:
        return  # solo se toma la foto una vez por ejecución (después de cargar los datos demo)
    c = conn(); cur = c.cursor()
    cur.execute("SELECT id_producto, stock_actual, stock_minimo FROM producto")
    for r in cur.fetchall():
        _STOCK_INICIAL[r["id_producto"]] = r["stock_actual"]
        _MINIMO_INICIAL[r["id_producto"]] = r["stock_minimo"]
    cur.execute("SELECT id_vehiculo, kilometraje_actual FROM vehiculo")
    _KM_INICIAL.update({r["id_vehiculo"]: r["kilometraje_actual"] for r in cur.fetchall()})
    c.close()


def restaurar():
    """Deja la BD como después de cargar los datos demo (borra ventas y movimientos, restaura existencias)."""
    c = conn(); cur = c.cursor()
    cur.execute("TRUNCATE detalle_venta, venta, movimiento_inventario, solicitud_refaccion, detalle_orden_servicio, orden_trabajo, compra, detalle_compra, cotizacion, detalle_cotizacion, entrega, medicion_desgaste, corte_caja, recordatorio RESTART IDENTITY CASCADE")
    cur.execute("DELETE FROM seguimiento_componente WHERE id_componente IN (SELECT id_componente FROM componente WHERE nombre LIKE 'TEST %')")
    cur.execute("DELETE FROM componente WHERE nombre LIKE 'TEST %'")
    cur.execute("DELETE FROM usuario WHERE nombre_usuario LIKE 'test.%'")
    cur.execute("DELETE FROM producto WHERE codigo LIKE 'TST-%'")
    cur.execute("DELETE FROM proveedor WHERE nombre LIKE 'TEST %' AND NOT EXISTS (SELECT 1 FROM producto p WHERE p.id_proveedor = proveedor.id_proveedor)")
    cur.execute("DELETE FROM vehiculo WHERE placas LIKE 'TST-%'")
    cur.execute("DELETE FROM cliente WHERE nombre LIKE 'TEST %' AND NOT EXISTS (SELECT 1 FROM vehiculo v WHERE v.id_cliente = cliente.id_cliente)")
    for idp, st in _STOCK_INICIAL.items():
        cur.execute("UPDATE producto SET stock_actual = %s, stock_minimo = %s WHERE id_producto = %s", (st, _MINIMO_INICIAL[idp], idp))
    cur.execute("DELETE FROM notificacion")
    for idv, km in _KM_INICIAL.items():
        cur.execute("UPDATE vehiculo SET kilometraje_actual = %s WHERE id_vehiculo = %s", (km, idv))
    cur.execute("UPDATE usuario SET activo = TRUE")
    c.commit(); c.close()


def stock(cur, codigo):
    cur.execute("SELECT stock_actual FROM producto WHERE codigo = %s", (codigo,))
    return cur.fetchone()["stock_actual"]
